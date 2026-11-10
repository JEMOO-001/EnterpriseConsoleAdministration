"""DNS and verified TLS observations for explicitly configured gateway hosts and ports.

A failed resolution or connection means this Console check could not establish reachability; it
is Unknown, not Down. Durations start after the shared admission slot is held and stop before
connection cleanup, so they never include queue wait or close time.
"""

import asyncio
import socket
import ssl
from collections.abc import Callable
from urllib.parse import urlsplit

from app.clients.observer import RequestObserver, unobserved
from app.core.clock import Clock
from app.inventory.credentials import InventoryCredential
from app.inventory.gateway_certificate import CERTIFICATE_SOURCE, certificate_evidence, not_observed
from app.inventory.models import InventoryResource, Observation
from app.inventory.projection import text
from app.inventory.registry import InventoryTarget

DNS_SOURCE = "network/configured-gateway/dns"
TLS_SOURCE = "network/configured-gateway/tls"
TRANSPORT_SOURCES = (DNS_SOURCE, TLS_SOURCE)
REQUIRED_SOURCES = (DNS_SOURCE, TLS_SOURCE, CERTIFICATE_SOURCE)


class GatewayInspector:
    def __init__(
        self,
        context: ssl.SSLContext,
        gate: asyncio.Semaphore,
        session: InventoryCredential,
        observer: RequestObserver | None = None,
        clock: Clock | None = None,
    ):
        self._context, self._gate, self._session, self._observer = context, gate, session, observer
        self._clock = clock or Clock()
        if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
            raise ValueError("Gateway inspection requires certificate and hostname verification.")

    def _elapsed(self, began: float) -> int:
        return round((self._clock.monotonic() - began) * 1000)

    async def inspect(
        self,
        target: InventoryTarget,
        *,
        admit: Callable[[], None] | None = None,
        retain: Callable[[InventoryResource], None] | None = None,
    ) -> InventoryResource:
        parsed = urlsplit(target.public_url)
        host, port = parsed.hostname, parsed.port or 443
        resource = InventoryResource(
            key=f"gateway:{target.key}",
            category="gateways",
            name=target.label,
            target=target.key,
            facts={
                "Configured base": target.public_url,
                "Port": str(port),
                "Application/IIS health": "Unknown; DNS and TLS checks do not establish proxy or app-pool configuration",
            },
        )
        observe = self._observer.request if self._observer else unobserved
        self._session.confirm()
        if admit:
            admit()
        if retain:
            retain(resource)
        dns = Observation(
            source=DNS_SOURCE,
            checked_at=self._clock.now(),
            message="DNS resolution was not established.",
        )
        began = None
        async with observe("DNS", dns.source) as span:
            try:
                async with asyncio.timeout(4), self._gate:
                    began, dns.checked_at = self._clock.monotonic(), self._clock.now()
                    self._session.confirm()
                    addresses = await asyncio.get_running_loop().getaddrinfo(
                        host, port, type=socket.SOCK_STREAM
                    )
                    dns.duration_ms = self._elapsed(began)
                    if not addresses:
                        raise OSError()
                    # Addresses themselves are never exported; resolver rows can repeat one address.
                    resource.facts["Distinct resolved addresses"] = str(len({row[4][0] for row in addresses}))
                    dns.health, dns.message = (
                        "healthy",
                        "The configured gateway host resolved from the Console host. The duration excludes "
                        "shared admission wait and includes Console resolver-thread scheduling.",
                    )
            except (OSError, TimeoutError) as error:
                dns.health, dns.availability = "unknown", "unavailable"
                if began is None:
                    span.failure, dns.failure = "PROBE_ADMISSION_TIMEOUT", "DNS_ADMISSION_TIMEOUT"
                    dns.message = (
                        "The shared request slot was not available in time; DNS resolution was not attempted."
                    )
                else:
                    span.failure = "TIMEOUT" if isinstance(error, TimeoutError) else "CONNECTION"
                    dns.failure = "DNS_UNAVAILABLE"
                    dns.message = (
                        "The configured gateway host did not resolve from the Console host within the check. "
                        "This does not establish that the gateway is down."
                    )
                    if dns.duration_ms is None:
                        dns.duration_ms = self._elapsed(began)
        resource.observations.append(dns)
        if dns.failure:
            self._session.confirm()
            return resource
        if admit:
            admit()
        tls = Observation(
            source=TLS_SOURCE,
            checked_at=self._clock.now(),
            message="A verified TLS connection was not established.",
        )
        began = writer = certificate = read_at = None
        async with observe("TLS", tls.source) as span:
            try:
                async with asyncio.timeout(8), self._gate:
                    began, tls.checked_at = self._clock.monotonic(), self._clock.now()
                    self._session.confirm()
                    _, writer = await asyncio.open_connection(
                        host, port, ssl=self._context, server_hostname=host
                    )
                    tls.duration_ms, read_at = self._elapsed(began), self._clock.now()
                    self._session.confirm()
                    connection = writer.get_extra_info("ssl_object")
                    if connection is None:
                        span.failure = "TLS"
                        tls.health, tls.availability, tls.failure = "unknown", "unavailable", "TLS_UNVERIFIED"
                        tls.message = (
                            "The connection exposed no verified TLS session, so TLS was not established."
                        )
                    else:
                        try:
                            certificate = connection.getpeercert()
                        except ValueError:
                            certificate = None
                        resource.facts["TLS protocol"] = text(connection.version())
                        tls.health, tls.message = (
                            "healthy",
                            "TCP connection and certificate-verified TLS handshake succeeded for the configured "
                            "host and port. The duration covers this connection's own name resolution, TCP connect "
                            "and handshake after shared admission; it is not tied to the earlier DNS answer.",
                        )
            except ssl.SSLCertVerificationError:
                span.failure = "TLS"
                tls.health, tls.availability, tls.failure = (
                    "degraded",
                    "unavailable",
                    "TLS_CERTIFICATE_REJECTED",
                )
                tls.message = (
                    "The certificate presented for the configured host and port failed verification."
                )
            except ssl.SSLEOFError:
                span.failure = "TLS"
                tls.health, tls.availability, tls.failure = "unknown", "unavailable", "TLS_UNAVAILABLE"
                tls.message = "The connection closed during the TLS handshake; TLS state is unknown."
            except ssl.SSLError:
                span.failure = "TLS"
                tls.health, tls.availability, tls.failure = "degraded", "unavailable", "TLS_HANDSHAKE_FAILED"
                tls.message = "The TLS handshake with the configured host and port failed."
            except (OSError, TimeoutError) as error:
                tls.health, tls.availability = "unknown", "unavailable"
                if began is None:
                    span.failure, tls.failure = "PROBE_ADMISSION_TIMEOUT", "TLS_ADMISSION_TIMEOUT"
                    tls.message = (
                        "The shared request slot was not available in time; no connection was attempted."
                    )
                else:
                    span.failure = "TIMEOUT" if isinstance(error, TimeoutError) else "CONNECTION"
                    tls.failure = "CONNECTION_UNAVAILABLE"
                    tls.message = (
                        "A connection to the configured host and port was not established within the check. "
                        "This does not establish that the gateway is down."
                    )
            finally:
                if began is not None and tls.duration_ms is None:
                    tls.duration_ms = self._elapsed(began)
                if writer:
                    writer.close()
                    try:
                        async with asyncio.timeout(1):
                            await writer.wait_closed()
                    except (OSError, TimeoutError):
                        pass
        resource.observations.append(tls)
        if tls.health == "healthy":
            facts, expiry = certificate_evidence(certificate, read_at)
            resource.facts.update(facts)
        else:
            expiry = not_observed(self._clock.now())
        resource.observations.append(expiry)
        self._session.confirm()
        return resource
