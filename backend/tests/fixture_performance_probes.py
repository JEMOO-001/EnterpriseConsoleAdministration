"""Test-only, owned HTTPS target for native fixed-probe browser verification."""

import asyncio
import hashlib
import json
import ssl
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx

from app.auth.store import SessionLease
from app.clients.observer import RequestObserver
from app.clients.sharing import SharingClient
from app.performance.probe_models import PerformanceProbeResult
from app.performance.probes import PerformanceProbeService

CERTIFICATE = Path(__file__).parent / "fixtures" / "tls" / "public-localhost.pem"
CERTIFICATE_SHA256 = "7b5b8ea34c11ccb76e0b10e8ab01252d7f835a4f3e7c8bfe93d1c43b0b133fda"
PERFORMANCE_FIXTURE_LABEL = "Performance probes target an owned local HTTPS peer"
PRIVATE_BODY = "synthetic-local-https-probe-body-sentinel"
SERVER_INFO_PATH = "/server/rest/info"
SERVICE_LAYER_PATH = "/server/rest/services/Synthetic/EmptyCount/FeatureServer/0"
SERVICE_QUERY_PATH = SERVICE_LAYER_PATH + "/query"
SERVER_CREDENTIAL_PREFIX = "synthetic-scoped-server-"


def trusted_probe_context() -> ssl.SSLContext:
    """Trust the public test certificate only within this isolated client."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile=str(CERTIFICATE))
    return context


@dataclass(frozen=True)
class ProbeRequest:
    """Bounded synthetic request facts; raw headers and credentials are never retained."""

    path: str
    query: tuple[tuple[str, str], ...]
    actor: str


class FixturePerformanceProbes:
    """Owns a bounded loopback TLS peer; service paths are an explicit opt-in."""

    PROBE_SECONDS = 0.3
    MAX_HEADER_BYTES = 8192
    MAX_REQUEST_LINE_BYTES = 2048
    MAX_HEADERS = 32
    MAX_HANDLERS = 8
    MAX_CONNECTION_REQUESTS = 64
    HEADER_SECONDS = 30
    IO_SECONDS = 2

    def __init__(self, *, service_probes: bool = False) -> None:
        self._server: asyncio.Server | None = None
        self._http: httpx.AsyncClient | None = None
        self._handlers: set[asyncio.Task] = set()
        self._requests: deque[ProbeRequest] = deque(maxlen=64)
        self._port = 0
        self._service_probes = service_probes
        self.connections = 0
        self.refusals = 0

    @property
    def portal_url(self) -> str:
        if self._server is None:
            raise RuntimeError("The owned HTTPS fixture is not running.")
        return f"https://localhost:{self._port}/portal"

    @property
    def server_url(self) -> str:
        return self.portal_url.removesuffix("/portal") + "/server"

    @property
    def client(self) -> httpx.AsyncClient:
        if self._http is None:
            raise RuntimeError("The owned HTTPS fixture client is not running.")
        return self._http

    @property
    def requests(self) -> tuple[ProbeRequest, ...]:
        return tuple(self._requests)

    @property
    def active_handlers(self) -> int:
        return len(self._handlers)

    @property
    def closed(self) -> bool:
        return self._server is None and self._http is None and not self._handlers

    async def __aenter__(self) -> "FixturePerformanceProbes":
        if not self.closed:
            raise RuntimeError("The owned HTTPS fixture is already running.")
        if hashlib.sha256(CERTIFICATE.read_bytes()).hexdigest() != CERTIFICATE_SHA256:
            raise RuntimeError("The owned HTTPS fixture certificate changed.")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(CERTIFICATE))
        self._server = await asyncio.start_server(
            self._handle,
            "127.0.0.1",
            0,
            ssl=context,
            ssl_handshake_timeout=self.IO_SECONDS,
            ssl_shutdown_timeout=1,
            limit=self.MAX_HEADER_BYTES,
            backlog=self.MAX_HANDLERS,
        )
        try:
            if not self._server.sockets:
                raise RuntimeError("The owned HTTPS fixture did not open a loopback socket.")
            self._port = self._server.sockets[0].getsockname()[1]
            self._http = httpx.AsyncClient(
                verify=trusted_probe_context(),
                trust_env=False,
                follow_redirects=False,
                http2=False,
                timeout=self.IO_SECONDS,
                limits=httpx.Limits(max_connections=4, max_keepalive_connections=4, keepalive_expiry=30),
            )
        except BaseException:
            await self.__aexit__(None, None, None)
            raise
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        try:
            if self._http is not None:
                await asyncio.wait_for(self._http.aclose(), timeout=3)
        finally:
            self._http = None
            server, self._server = self._server, None
            if server is not None:
                server.close()
            handlers = tuple(self._handlers)
            for task in handlers:
                task.cancel()
            try:
                if handlers:
                    await asyncio.wait_for(asyncio.gather(*handlers, return_exceptions=True), timeout=3)
            finally:
                if server is not None:
                    await asyncio.wait_for(server.wait_closed(), timeout=self.IO_SECONDS)

    def service(
        self,
        lease: SessionLease,
        referer: str,
        gate: asyncio.Semaphore,
        observer: RequestObserver | None,
        on_result: Callable[[PerformanceProbeResult], Awaitable[None]] | None,
    ) -> PerformanceProbeService:
        if self._http is None:
            raise RuntimeError("The owned HTTPS fixture client is not running.")
        return PerformanceProbeService(
            lambda network, observed: SharingClient(
                self._http,
                self.portal_url,
                session=lease,
                referer=referer,
                gate=gate,
                observer=observed,
                transport_trace=network.trace,
            ),
            lease.confirm,
            observer,
            on_result=on_result,
        )

    def _parse_request(self, raw: bytes) -> ProbeRequest:
        if len(raw) > self.MAX_HEADER_BYTES:
            raise ValueError("Oversized fixture headers.")
        lines = raw[:-4].split(b"\r\n")
        if len(lines[0]) > self.MAX_REQUEST_LINE_BYTES or len(lines) - 1 > self.MAX_HEADERS:
            raise ValueError("Oversized fixture request.")
        method, target, version = lines[0].decode("ascii").split(" ")
        if method != "GET" or version != "HTTP/1.1" or not target.startswith("/"):
            raise ValueError("The fixture allows only fixed GET reads.")
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc or parsed.fragment:
            raise ValueError("The fixture target must be an origin-form path.")
        query = parse_qs(parsed.query, strict_parsing=True, max_num_fields=4)
        expected = {"f": ["json"]}
        if parsed.path == "/portal/sharing/rest/search":
            expected.update(q=["*"], num=["1"], start=["1"])
        elif self._service_probes and parsed.path == SERVICE_QUERY_PATH:
            expected.update(where=["1=0"], returnCountOnly=["true"], returnGeometry=["false"])
        elif self._service_probes and parsed.path in (SERVER_INFO_PATH, SERVICE_LAYER_PATH):
            pass
        elif parsed.path != "/portal/sharing/rest":
            raise ValueError("The fixture allows only the two fixed probe paths.")
        if query != expected:
            raise ValueError("The fixture allows only fixed probe queries.")
        headers: dict[str, str] = {}
        for line in lines[1:]:
            name, value = line.decode("ascii").split(":", 1)
            name = name.lower()
            if name in headers or not name or any(character.isspace() for character in name):
                raise ValueError("Invalid fixture headers.")
            headers[name] = value.strip()
        if headers.get("host") != f"localhost:{self._port}":
            raise ValueError("The fixture requires its owned local host.")
        if "transfer-encoding" in headers or headers.get("content-length", "0") != "0":
            raise ValueError("The fixture does not accept request bodies.")
        if parsed.path in (SERVER_INFO_PATH, SERVICE_LAYER_PATH, SERVICE_QUERY_PATH):
            if "authorization" in headers or headers.get("cookie", ""):
                raise ValueError("The owned Server fixture refuses cookies and Authorization credentials.")
            if parsed.path == SERVER_INFO_PATH:
                if "x-esri-authorization" in headers:
                    raise ValueError("The owned Server information read must be anonymous.")
                actor = "anonymous"
            else:
                actor = next(
                    (
                        account
                        for account in ("fixture-owner", "fixture-reader")
                        if headers.get("x-esri-authorization")
                        == f"Bearer {SERVER_CREDENTIAL_PREFIX}{account}"
                    ),
                    None,
                )
                if actor is None:
                    raise ValueError("Only distinct synthetic Server-scoped credentials are accepted.")
            return ProbeRequest(
                parsed.path, tuple(sorted((key, value[0]) for key, value in query.items())), actor
            )
        actors = ("fixture-owner", "fixture-reader")
        actor = next(
            (actor for actor in actors if headers.get("x-esri-authorization") == f"Bearer synthetic-{actor}"),
            None,
        )
        if actor is None:
            raise ValueError("Only synthetic fixture credentials are accepted.")
        return ProbeRequest(
            parsed.path, tuple(sorted((key, value[0]) for key, value in query.items())), actor
        )

    @staticmethod
    def _body(request: ProbeRequest) -> bytes:
        if request.path == SERVER_INFO_PATH:
            body = {"currentVersion": "11.4", "privateFixtureData": PRIVATE_BODY}
        elif request.path == SERVICE_LAYER_PATH:
            body = {
                "id": 0,
                "type": "Feature Layer",
                "capabilities": "Query",
                "name": "Synthetic owned HTTPS empty-count layer",
                "privateFixtureData": PRIVATE_BODY,
            }
        elif request.path == SERVICE_QUERY_PATH:
            body = (
                {"error": {"code": 400, "message": PRIVATE_BODY}}
                if request.actor == "fixture-reader"
                else {"count": 0, "privateFixtureData": PRIVATE_BODY}
            )
        elif request.path == "/portal/sharing/rest":
            body = {"currentVersion": "11.4", "privateFixtureData": PRIVATE_BODY}
        elif request.actor == "fixture-reader":
            body = {"error": {"code": 400, "message": PRIVATE_BODY}}
        else:
            body = {
                "total": 1,
                "start": 1,
                "num": 1,
                "nextStart": -1,
                "results": [{"id": PRIVATE_BODY, "owner": "fixture-owner"}],
            }
        return json.dumps(body).encode("ascii")

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self.connections += 1
        self._handlers.add(task)
        try:
            if len(self._handlers) > self.MAX_HANDLERS:
                self.refusals += 1
                return
            for index in range(self.MAX_CONNECTION_REQUESTS):
                raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=self.HEADER_SECONDS)
                request = self._parse_request(raw)
                self._requests.append(request)
                await asyncio.sleep(self.PROBE_SECONDS)
                body = self._body(request)
                connection = "close" if index == self.MAX_CONNECTION_REQUESTS - 1 else "keep-alive"
                writer.write(
                    (
                        "HTTP/1.1 200 Owned fixture peer\r\n"
                        "Content-Type: application/json\r\n"
                        f"Content-Length: {len(body)}\r\n"
                        f"Connection: {connection}\r\n\r\n"
                    ).encode("ascii")
                    + body
                )
                await asyncio.wait_for(writer.drain(), timeout=self.IO_SECONDS)
        except (ValueError, UnicodeError, asyncio.LimitOverrunError):
            self.refusals += 1
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError, TimeoutError):
            pass
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=1)
            except (TimeoutError, ConnectionError, ssl.SSLError):
                pass
            finally:
                self._handlers.discard(task)
