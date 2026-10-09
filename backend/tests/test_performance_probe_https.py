"""Fixed probe acceptance against an owned TLS peer, using the real HTTP transport."""

import asyncio
import hashlib
import json
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpcore
import httpx
import pytest
from pydantic import SecretStr

from app.clients.observer import LastSpan
from app.clients.sharing import SharingClient
from app.operations.catalog import ErrorClass
from app.performance.network_phases import NetworkPhaseCode
from app.performance.probes import PerformanceProbeResult, PerformanceProbeService

CERTIFICATE = Path(__file__).parent / "fixtures" / "tls" / "public-localhost.pem"
CERTIFICATE_SHA256 = "7b5b8ea34c11ccb76e0b10e8ab01252d7f835a4f3e7c8bfe93d1c43b0b133fda"
PRIVATE = "synthetic-private-https-body-header-account"
SYNTHETIC_CREDENTIAL = "synthetic-owned-peer-credential"
PREFIXES = (
    "connection.connect_tcp",
    "connection.start_tls",
    "http11.send_request_headers",
    "http11.send_request_body",
    "http11.receive_response_headers",
    "http11.receive_response_body",
    "http11.response_closed",
)
INFORMATION = {"currentVersion": "11.4", "privateConfiguration": PRIVATE}
SEARCH = {
    "total": 2,
    "start": 1,
    "num": 1,
    "nextStart": 2,
    "results": [{"id": PRIVATE, "owner": PRIVATE}],
}


def trusted_fixture_context() -> ssl.SSLContext:
    # A public test key is trusted only by this isolated client context.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile=str(CERTIFICATE))
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    return context


@dataclass(frozen=True)
class Reply:
    body: bytes
    status: int = 200
    location: str | None = None

    @classmethod
    def json(cls, body: object) -> "Reply":
        return cls(json.dumps(body).encode())


class OwnedHttpsPeer:
    """Owns all bounded application handlers; TLS refusal never reaches them."""

    def __init__(self, replies: tuple[Reply, ...]):
        self._replies = replies
        self.handlers: set[asyncio.Task] = set()
        self.requests: list[bytes] = []
        self.connections = 0
        self.port = 0
        self.errors: list[Exception] = []

    @property
    def portal_url(self) -> str:
        return f"https://localhost:{self.port}/portal"

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self.handlers.add(task)
        self.connections += 1
        try:
            for _ in range(4):
                request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=2)
                self.requests.append(request)
                index = len(self.requests) - 1
                if index >= len(self._replies):
                    raise AssertionError("The fixed probe made an unexpected application request.")
                reply = self._replies[index]
                headers = (
                    f"HTTP/1.1 {reply.status} Owned peer\r\n"
                    f"Content-Length: {len(reply.body)}\r\n"
                    "Content-Type: application/json\r\n"
                    f"X-Private-Header: {PRIVATE}\r\n"
                    f"Set-Cookie: private={PRIVATE}\r\n"
                )
                if reply.location is not None:
                    headers += f"Location: {reply.location}\r\n"
                writer.write(headers.encode() + b"\r\n" + reply.body)
                await asyncio.wait_for(writer.drain(), timeout=2)
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            # Normal client close, including a bounded response refused mid-stream.
            pass
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self.errors.append(error)
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=1)
            except (TimeoutError, ConnectionError, ssl.SSLError):
                pass


@asynccontextmanager
async def owned_https_peer(*replies: Reply) -> AsyncIterator[OwnedHttpsPeer]:
    assert hashlib.sha256(CERTIFICATE.read_bytes()).hexdigest() == CERTIFICATE_SHA256
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(CERTIFICATE))
    peer = OwnedHttpsPeer(replies)
    server = await asyncio.start_server(
        peer.handle,
        "127.0.0.1",
        0,
        ssl=context,
        ssl_handshake_timeout=2,
        ssl_shutdown_timeout=1,
        limit=8192,
    )
    assert server.sockets
    peer.port = server.sockets[0].getsockname()[1]
    try:
        yield peer
    finally:
        server.close()
        await asyncio.wait_for(server.wait_closed(), timeout=2)
        handlers = tuple(peer.handlers)
        for task in handlers:
            if not task.done():
                task.cancel()
        await asyncio.wait_for(asyncio.gather(*handlers, return_exceptions=True), timeout=3)
        assert all(task.done() for task in handlers)
        assert peer.errors == []


def service_for(http: httpx.AsyncClient, portal_url: str) -> tuple[PerformanceProbeService, LastSpan]:
    observer = LastSpan()

    def factory(network, observed):
        return SharingClient(
            http,
            portal_url,
            SecretStr(SYNTHETIC_CREDENTIAL),
            observer=observed,
            transport_trace=network.trace,
        )

    return PerformanceProbeService(factory, lambda: None, observer), observer


def assert_safe_native_result(result: PerformanceProbeResult, before: datetime, after: datetime) -> None:
    assert before <= result.checked_at <= after and result.checked_at.tzinfo is UTC
    assert result.duration_ms is not None and result.duration_ms.isdecimal()
    assert 0 <= int(result.duration_ms) <= 2**63 - 1
    for phase in result.network_phases.phases:
        assert phase.started_at is not None and phase.finished_at is not None
        assert phase.started_at.tzinfo is UTC and phase.finished_at.tzinfo is UTC
        assert before <= phase.started_at <= phase.finished_at <= after
        assert phase.duration_ms is not None and phase.duration_ms.isdecimal()
        assert 0 <= int(phase.duration_ms) <= 2**63 - 1
    encoded = result.model_dump_json()
    for private_value in (
        PRIVATE,
        SYNTHETIC_CREDENTIAL,
        "localhost",
        "127.0.0.1",
        "X-Private-Header",
        "X-Esri-Authorization",
        "Set-Cookie",
        "CERTIFICATE_VERIFY_FAILED",
        "currentVersion",
        "privateConfiguration",
        "results",
    ):
        assert private_value not in encoded


def request_target(request: bytes) -> tuple[str, dict[str, list[str]]]:
    method, target, version = request.split(b"\r\n", 1)[0].decode().split(" ")
    assert method == "GET" and version == "HTTP/1.1"
    parsed = urlsplit(target)
    assert parsed.scheme == "" and parsed.netloc == ""
    return parsed.path, parse_qs(parsed.query)


def assert_synthetic_header_only(request: bytes) -> None:
    headers = request.split(b"\r\n\r\n", 1)[0].split(b"\r\n")[1:]
    parsed = dict(header.decode().split(": ", 1) for header in headers)
    assert parsed["X-Esri-Authorization"] == f"Bearer {SYNTHETIC_CREDENTIAL}"
    assert SYNTHETIC_CREDENTIAL.encode() not in request.split(b"\r\n", 1)[0]


def test_fixed_information_then_search_use_verified_https_and_actual_connection_reuse():
    async def run():
        assert httpx.__version__ == "0.28.1" and httpcore.__version__ == "1.0.9"
        async with owned_https_peer(Reply.json(INFORMATION), Reply.json(SEARCH)) as peer:
            async with httpx.AsyncClient(
                verify=trusted_fixture_context(),
                trust_env=False,
                follow_redirects=False,
                http2=False,
                timeout=2,
            ) as http:
                service, observed = service_for(http, peer.portal_url)
                before = datetime.now(UTC)
                first = await asyncio.wait_for(service.run("portal-information"), timeout=5)
                middle = datetime.now(UTC)
                second = await asyncio.wait_for(service.run("portal-search"), timeout=5)
                after = datetime.now(UTC)
                assert observed.span is not None
                assert observed.span.http_status == 200 and observed.span.arcgis_code is None
            assert peer.connections == 1
            assert len(peer.requests) == 2
            assert request_target(peer.requests[0]) == ("/portal/sharing/rest", {"f": ["json"]})
            assert request_target(peer.requests[1]) == (
                "/portal/sharing/rest/search",
                {"f": ["json"], "q": ["*"], "num": ["1"], "start": ["1"]},
            )
            for request in peer.requests:
                assert_synthetic_header_only(request)
            assert first.status == second.status == "completed"
            assert first.http_status == second.http_status == 200
            assert first.error_class is second.error_class is None
            assert first.network_phases.status == "complete"
            assert first.network_phases.issues == []
            assert first.network_phases.unobserved_phase_codes == []
            assert first.network_phases.native_event_names == [
                f"{prefix}.{state}" for prefix in PREFIXES for state in ("started", "complete")
            ]
            assert second.network_phases.native_event_names == [
                f"{prefix}.{state}" for prefix in PREFIXES[2:] for state in ("started", "complete")
            ]
            assert second.network_phases.status == "partial"
            assert second.network_phases.issues == ["unobserved_phases"]
            assert second.network_phases.unobserved_phase_codes == [
                NetworkPhaseCode.CONNECT,
                NetworkPhaseCode.TLS,
            ]
            assert all(phase.status == "complete" for phase in first.network_phases.phases)
            assert all(phase.status == "complete" for phase in second.network_phases.phases)
            assert_safe_native_result(first, before, middle)
            assert_safe_native_result(second, middle, after)

    asyncio.run(run())


@pytest.mark.parametrize("refusal", ["wrong-hostname", "untrusted-ca"])
def test_actual_tls_refusal_precedes_application_request_and_credential_receipt(refusal):
    async def run():
        async with owned_https_peer(Reply.json(INFORMATION)) as peer:
            context = (
                trusted_fixture_context() if refusal == "wrong-hostname" else ssl.create_default_context()
            )
            portal_url = (
                f"https://127.0.0.1:{peer.port}/portal" if refusal == "wrong-hostname" else peer.portal_url
            )
            async with httpx.AsyncClient(
                verify=context,
                trust_env=False,
                follow_redirects=False,
                http2=False,
                timeout=2,
            ) as http:
                service, observed = service_for(http, portal_url)
                before = datetime.now(UTC)
                result = await asyncio.wait_for(service.run("portal-information"), timeout=5)
                after = datetime.now(UTC)
            assert peer.connections == 0 and peer.requests == []
            assert observed.span is not None and observed.span.http_status is None
            assert result.status == "failed"
            assert result.http_status is None and result.arcgis_code is None
            assert result.error_class == ErrorClass.TLS
            assert result.network_phases.error_class == ErrorClass.TLS
            assert result.network_phases.native_event_names == [
                "connection.connect_tcp.started",
                "connection.connect_tcp.complete",
                "connection.start_tls.started",
                "connection.start_tls.failed",
            ]
            assert [phase.code for phase in result.network_phases.phases] == [
                NetworkPhaseCode.CONNECT,
                NetworkPhaseCode.TLS,
            ]
            assert result.network_phases.phases[1].status == "failed"
            assert "transport_failed" in result.network_phases.issues
            assert_safe_native_result(result, before, after)

    asyncio.run(run())


def test_https_redirect_is_projected_safely_and_never_followed():
    async def run():
        redirect = Reply(b"", 302, f"/redirected-{PRIVATE}?credential={SYNTHETIC_CREDENTIAL}")
        async with owned_https_peer(redirect) as peer:
            async with httpx.AsyncClient(
                verify=trusted_fixture_context(),
                trust_env=False,
                follow_redirects=False,
                http2=False,
                timeout=2,
            ) as http:
                service, observed = service_for(http, peer.portal_url)
                before = datetime.now(UTC)
                result = await asyncio.wait_for(service.run("portal-information"), timeout=5)
                after = datetime.now(UTC)
            assert peer.connections == 1 and len(peer.requests) == 1
            assert request_target(peer.requests[0]) == ("/portal/sharing/rest", {"f": ["json"]})
            assert observed.span is not None and observed.span.http_status == 302
            assert result.status == "failed" and result.http_status == 302
            assert result.error_class == ErrorClass.HTTP_RESPONSE
            assert "transport_failed" not in result.network_phases.issues
            assert "http11.response_closed.complete" in result.network_phases.native_event_names
            assert "http11.receive_response_body.started" not in result.network_phases.native_event_names
            assert NetworkPhaseCode.RECEIVE_BODY in result.network_phases.unobserved_phase_codes
            assert_safe_native_result(result, before, after)

    asyncio.run(run())


def test_actual_https_stream_enforces_existing_finite_body_limit_without_exposing_native_body():
    async def run():
        body = b"{" + b" " * SharingClient.MAX_RESPONSE_BYTES + PRIVATE.encode() + b"}"
        async with owned_https_peer(Reply(body)) as peer:
            async with httpx.AsyncClient(
                verify=trusted_fixture_context(),
                trust_env=False,
                follow_redirects=False,
                http2=False,
                timeout=2,
            ) as http:
                service, observed = service_for(http, peer.portal_url)
                result = await asyncio.wait_for(service.run("portal-information"), timeout=5)
            assert peer.connections == 1 and len(peer.requests) == 1
            assert observed.span is not None and observed.span.http_status == 200
            assert result.status == "failed" and result.http_status == 200
            assert result.error_class == ErrorClass.RESPONSE_LIMIT
            assert "http11.receive_response_body.started" in result.network_phases.native_event_names
            assert "http11.response_closed.complete" in result.network_phases.native_event_names
            assert "transport_failed" not in result.network_phases.issues
            assert PRIVATE not in result.model_dump_json()
            assert SYNTHETIC_CREDENTIAL not in result.model_dump_json()

    asyncio.run(run())
