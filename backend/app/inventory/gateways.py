"""DNS and verified TLS observations for explicitly configured gateway hosts and ports."""

import asyncio
import socket
import ssl
import time
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import urlsplit

from app.clients.observer import RequestObserver, unobserved
from app.inventory.credentials import InventoryCredential
from app.inventory.models import InventoryResource, Observation
from app.inventory.projection import text
from app.inventory.registry import InventoryTarget


class GatewayInspector:
    def __init__(
        self,
        context: ssl.SSLContext,
        gate: asyncio.Semaphore,
        session: InventoryCredential,
        observer: RequestObserver | None = None,
    ):
        self._context, self._gate, self._session, self._observer = context, gate, session, observer
        if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
            raise ValueError("Gateway inspection requires certificate and hostname verification.")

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
            source="network/configured-gateway/dns",
            checked_at=datetime.now(UTC),
            message="DNS resolution was not established.",
        )
        began = time.monotonic()
        async with observe("DNS", dns.source) as span:
            try:
                async with asyncio.timeout(4), self._gate:
                    self._session.confirm()
                    addresses = await asyncio.get_running_loop().getaddrinfo(
                        host, port, type=socket.SOCK_STREAM
                    )
                    if not addresses:
                        raise OSError()
                    resource.facts["Resolved address count"] = str(len(addresses))
                    dns.health, dns.message = (
                        "healthy",
                        "The configured gateway host resolved from the Console host.",
                    )
            except (OSError, TimeoutError):
                span.failure = "CONNECTION"
                dns.health, dns.availability, dns.failure = "down", "unavailable", "DNS_UNAVAILABLE"
            finally:
                dns.duration_ms = round((time.monotonic() - began) * 1000)
        resource.observations.append(dns)
        if dns.failure:
            self._session.confirm()
            return resource
        if admit:
            admit()
        tls = Observation(
            source="network/configured-gateway/tls",
            checked_at=datetime.now(UTC),
            message="A verified TLS connection was not established.",
        )
        began = time.monotonic()
        writer = None
        async with observe("TLS", tls.source) as span:
            try:
                async with asyncio.timeout(8), self._gate:
                    self._session.confirm()
                    _, writer = await asyncio.open_connection(
                        host, port, ssl=self._context, server_hostname=host
                    )
                    connection = writer.get_extra_info("ssl_object")
                    certificate = connection.getpeercert() if connection else {}
                    resource.facts["TLS protocol"] = text(connection.version() if connection else None)
                    for field, label in (("notBefore", "TLS valid from"), ("notAfter", "TLS valid until")):
                        resource.facts[label] = text(certificate.get(field))
                    tls.health, tls.message = (
                        "healthy",
                        "TCP connection and certificate-verified TLS handshake succeeded for the configured host and port.",
                    )
            except ssl.SSLError:
                span.failure = "TLS"
                tls.health, tls.availability, tls.failure = "degraded", "unavailable", "TLS_UNAVAILABLE"
            except (OSError, TimeoutError):
                span.failure = "CONNECTION"
                tls.health, tls.availability, tls.failure = "down", "unavailable", "CONNECTION_UNAVAILABLE"
            finally:
                if writer:
                    writer.close()
                    try:
                        async with asyncio.timeout(1):
                            await writer.wait_closed()
                    except (OSError, TimeoutError):
                        pass
                tls.duration_ms = round((time.monotonic() - began) * 1000)
        resource.observations.append(tls)
        self._session.confirm()
        return resource
