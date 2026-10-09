"""Opt-in synthetic service admission with final reads on the owned HTTPS peer."""

import asyncio
import time
from collections import deque
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import httpx

from app.inventory.client import InventoryClient
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.models import MonitoringSource
from app.monitoring.sources import MonitoringSourceResolver
from app.performance.probe_models import ServiceProbeOption
from app.performance.server_probes import ServerInformationProbeService
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry
from app.performance.service_query_probes import ServiceQueryProbeService
from tests.fixture_performance_probes import (
    SERVER_CREDENTIAL_PREFIX,
    SERVER_INFO_PATH,
    SERVICE_LAYER_PATH,
    SERVICE_QUERY_PATH,
    FixturePerformanceProbes,
)

SOURCE_KEY = "synthetic-probe-server"
SERVICE_KEY = "synthetic-empty-count"
SERVICE_FIXTURE_LABEL = "Synthetic Server and service probes target the owned local HTTPS peer"


@dataclass(frozen=True)
class AdmissionRequest:
    """Bounded fixed facts; no address, raw header, body or credential is retained."""

    method: str
    path: str
    actor: str


class FixtureProbeTransport(httpx.AsyncBaseTransport):
    """Route only fixed private Portal admission or fixed owned-loopback HTTPS reads."""

    def __init__(self, peer: FixturePerformanceProbes, portal: TrustedTarget, admission):
        self._peer, self._portal = peer, portal
        self._mock = httpx.MockTransport(admission)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        portal = urlsplit(self._portal.base_url)
        if (
            request.url.scheme == portal.scheme
            and request.url.host == portal.hostname
            and (request.url.port or 443) == (portal.port or 443)
        ):
            return await self._mock.handle_async_request(request)
        owned = urlsplit(self._peer.server_url)
        if (
            request.method == "GET"
            and request.url.scheme == "https"
            and request.url.host == owned.hostname
            and request.url.port == owned.port
            and request.url.path in (SERVER_INFO_PATH, SERVICE_LAYER_PATH, SERVICE_QUERY_PATH)
        ):
            # Native callbacks and connection reuse belong to the existing real HTTP client.
            return await self._peer.client.send(request, stream=True, follow_redirects=False)
        return httpx.Response(400, json={"error": {"code": 400}})

    async def aclose(self) -> None:
        await self._mock.aclose()


class FixtureLogCatalog:
    """Append one probe-only selection while delegating all existing log/grant behavior."""

    def __init__(self, native, source: MonitoringSource):
        self._native, self._source = native, source

    def catalog(self, actor, *, confirm):
        sources = self._native.catalog(actor, confirm=confirm)
        confirm()
        return [*sources, self._source]

    def confirm_source(self, *args, **kwargs):
        return self._native.confirm_source(*args, **kwargs)

    async def read(self, *args, **kwargs):
        return await self._native.read(*args, **kwargs)


class FixtureServiceProbes:
    """Ephemeral immutable configuration; no production target registry is changed."""

    def __init__(self, peer: FixturePerformanceProbes, portal_url: str):
        self._peer, self._portal = peer, TrustedTarget(portal_url)
        self._http: httpx.AsyncClient | None = None
        self._requests: deque[AdmissionRequest] = deque(maxlen=64)
        self._target = InventoryTarget(
            key=SOURCE_KEY,
            kind="server",
            label="Synthetic owned HTTPS probe Server",
            public_url=peer.server_url,
            admin_url=f"{peer.server_url}/admin",
        )
        self._targets = TargetRegistry([self._target])
        self._registry = ServiceProbeRegistry(
            [
                ConfiguredServiceProbe(
                    key=SERVICE_KEY,
                    source=SOURCE_KEY,
                    label="Synthetic owned HTTPS empty-count layer",
                    service_path=("Synthetic", "EmptyCount"),
                    service_kind="FeatureServer",
                    layer_id=0,
                )
            ],
            self._targets,
        )

    @property
    def requests(self) -> tuple[AdmissionRequest, ...]:
        return tuple(self._requests)

    @property
    def closed(self) -> bool:
        return self._http is None

    async def __aenter__(self):
        if not self.closed:
            raise RuntimeError("The synthetic service admission fixture is already running.")
        self._http = httpx.AsyncClient(
            transport=FixtureProbeTransport(self._peer, self._portal, self._admission),
            trust_env=False,
            follow_redirects=False,
            timeout=self._peer.IO_SECONDS,
        )
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        http, self._http = self._http, None
        if http is not None:
            await asyncio.wait_for(http.aclose(), timeout=3)

    def options(self) -> list[ServiceProbeOption]:
        return [
            ServiceProbeOption(key=probe.key, label=probe.label, source_key=probe.source)
            for probe in self._registry.probes
        ]

    def source(self) -> MonitoringSource:
        return MonitoringSource(
            key=SOURCE_KEY,
            label=self._target.label,
            kind="server",
            logs=False,
            live_tail=False,
            usage_reports=False,
            trust="registration_unverified",
        )

    def log_catalog(self, native) -> FixtureLogCatalog:
        return FixtureLogCatalog(native, self.source())

    def services(self, lease, referer, gate, observer, on_result):
        if self._http is None:
            raise RuntimeError("The synthetic service admission client is not running.")

        def client(observed, network=None):
            return InventoryClient(
                self._http,
                self._portal,
                lease,
                referer,
                gate,
                observed,
                transport_trace=network.trace if network is not None else None,
            )

        def resolver(observed):
            return MonitoringSourceResolver(client(observed), self._targets)

        return (
            ServerInformationProbeService(
                resolver,
                lambda network, observed: client(observed, network),
                lease.confirm,
                observer,
                on_result=on_result,
            ),
            ServiceQueryProbeService(
                self._registry,
                resolver,
                client,
                lambda network, observed: client(observed, network),
                lease.confirm,
                observer,
                on_result=on_result,
            ),
        )

    def _admission(self, request: httpx.Request) -> httpx.Response:
        # These are fixed synthetic private Portal exchanges, never discovered targets.
        paths = {
            self._portal.endpoint("sharing", "rest", "portals", "self"): "organization",
            self._portal.endpoint("sharing", "rest", "portals", "fixture-org", "servers"): "registration",
            self._portal.endpoint("sharing", "rest", "generateToken"): "exchange",
        }
        kind = paths.get(str(request.url.copy_with(query=None)))
        if kind is None or "trace" in request.extensions:
            return httpx.Response(400, json={"error": {"code": 400}})
        if kind == "exchange":
            if len(request.content) > self._peer.MAX_REQUEST_LINE_BYTES:
                return httpx.Response(400, json={"error": {"code": 400}})
            try:
                form = parse_qs(request.content.decode("ascii"), strict_parsing=True, max_num_fields=3)
            except (ValueError, UnicodeError):
                return httpx.Response(400, json={"error": {"code": 400}})
            credential = form.get("token", [None])[0]
            actor = next(
                (name for name in ("fixture-owner", "fixture-reader") if credential == f"synthetic-{name}"),
                None,
            )
            if (
                request.method != "POST"
                or request.url.params
                or actor is None
                or form != {"f": ["json"], "token": [credential], "serverUrl": [self._target.public_url]}
                or "x-esri-authorization" in request.headers
            ):
                return httpx.Response(400, json={"error": {"code": 400}})
            body = {
                "token": f"{SERVER_CREDENTIAL_PREFIX}{actor}",
                "expires": int((time.time() + 3600) * 1000),
                "ssl": True,
            }
        else:
            actor = next(
                (
                    name
                    for name in ("fixture-owner", "fixture-reader")
                    if request.headers.get("x-esri-authorization") == f"Bearer synthetic-{name}"
                ),
                None,
            )
            if (
                request.method != "GET"
                or dict(request.url.params) != {"f": "json"}
                or request.content
                or actor is None
            ):
                return httpx.Response(400, json={"error": {"code": 400}})
            body = (
                {"id": "fixture-org"}
                if kind == "organization"
                else {
                    "servers": [
                        {
                            "id": "synthetic-probe-site",
                            "url": self._target.public_url,
                            "adminUrl": self._target.admin_url,
                        }
                    ]
                }
            )
        self._requests.append(AdmissionRequest(request.method, request.url.path, actor))
        return httpx.Response(200, json=body)
