"""Public Server information uses actual isolated HTTPS and final-exchange events."""

import asyncio
import ssl
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import httpx
import pytest

from app.inventory.client import InventoryClient
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.sources import MonitoringSourceResolver
from app.operations.catalog import ErrorClass
from app.performance.network_phases import NetworkPhaseCode
from app.performance.server_probes import ServerInformationProbeService
from tests.test_inventory_client import PORTAL, PORTAL_TOKEN, REFERER, Session
from tests.test_performance_probe_https import (
    INFORMATION,
    PREFIXES,
    PRIVATE,
    Reply,
    assert_safe_native_result,
    owned_https_peer,
    request_target,
    trusted_fixture_context,
)
from tests.test_performance_probes import Recorder


@asynccontextmanager
async def native_service(http, public_url):
    session, gate, recorder = Session(), asyncio.Semaphore(1), Recorder()
    target = InventoryTarget(
        key="hosting",
        kind="server",
        label="Synthetic owned HTTPS Server",
        public_url=public_url,
        admin_url=public_url + "/admin",
    )
    admission_calls = []

    def admission_peer(request):
        admission_calls.append(request)
        assert request.url.host == "portal.example" and request.method == "GET"
        assert request.headers["X-Esri-Authorization"] == f"Bearer {PORTAL_TOKEN}"
        assert request.extensions.get("trace") is None
        if request.url.path.endswith("/self"):
            body = {"id": "synthetic-org"}
        else:
            assert request.url.path.endswith("/servers")
            body = {
                "servers": [
                    {"id": "owned-https-server", "url": target.public_url, "adminUrl": target.admin_url}
                ]
            }
        return httpx.Response(200, json=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(admission_peer), trust_env=False) as admission:

        def resolver(observed):
            return MonitoringSourceResolver(
                InventoryClient(admission, PORTAL, session.lease, REFERER, gate, observed),
                TargetRegistry([target]),
            )

        def client(network, observed):
            return InventoryClient(
                http, PORTAL, session.lease, REFERER, gate, observed, transport_trace=network.trace
            )

        yield (
            ServerInformationProbeService(resolver, client, session.lease.confirm, recorder),
            recorder,
            admission_calls,
            session,
        )


def assert_anonymous_fixed_request(request):
    assert request_target(request) == ("/arcgis/rest/info", {"f": ["json"]})
    lines = request.split(b"\r\n\r\n", 1)[0].split(b"\r\n")[1:]
    headers = {line.partition(b":")[0].lower(): line.partition(b":")[2].strip() for line in lines}
    assert headers[b"cookie"] == b""
    assert b"x-esri-authorization" not in headers and b"authorization" not in headers
    assert PORTAL_TOKEN.encode() not in request and PRIVATE.encode() not in request


def test_actual_verified_https_and_reuse_keep_registration_outside_native_phase_evidence():
    async def run():
        async with owned_https_peer(Reply.json(INFORMATION), Reply.json(INFORMATION)) as peer:
            async with (
                httpx.AsyncClient(
                    verify=trusted_fixture_context(),
                    trust_env=False,
                    follow_redirects=False,
                    http2=False,
                    timeout=2,
                ) as http,
                native_service(http, f"https://localhost:{peer.port}/arcgis") as (
                    service,
                    recorder,
                    admission,
                    session,
                ),
            ):
                before = datetime.now(UTC)
                first = await asyncio.wait_for(service.run("hosting"), timeout=5)
                middle = datetime.now(UTC)
                second = await asyncio.wait_for(service.run("hosting"), timeout=5)
                after = datetime.now(UTC)
            assert peer.connections == 1 and len(peer.requests) == 2
            assert len(admission) == 4 and len(recorder.steps) == 6 and session.live
            assert first.status == second.status == "completed"
            assert first.network_phases.status == "complete"
            assert first.network_phases.native_event_names == [
                f"{prefix}.{state}" for prefix in PREFIXES for state in ("started", "complete")
            ]
            assert second.network_phases.status == "partial"
            assert second.network_phases.native_event_names == [
                f"{prefix}.{state}" for prefix in PREFIXES[2:] for state in ("started", "complete")
            ]
            assert second.network_phases.unobserved_phase_codes == [
                NetworkPhaseCode.CONNECT,
                NetworkPhaseCode.TLS,
            ]
            assert all(step.span.exchange_started for step in recorder.steps)
            for request in peer.requests:
                assert_anonymous_fixed_request(request)
            assert_safe_native_result(first, before, middle)
            assert_safe_native_result(second, middle, after)
            assert PORTAL_TOKEN not in first.model_dump_json() + second.model_dump_json()

    asyncio.run(run())


@pytest.mark.parametrize("refusal", ["wrong-hostname", "untrusted-ca"])
def test_actual_server_tls_refusal_sends_no_application_request_or_portal_credential(refusal):
    async def run():
        async with owned_https_peer(Reply.json(INFORMATION)) as peer:
            context = (
                trusted_fixture_context() if refusal == "wrong-hostname" else ssl.create_default_context()
            )
            host = "127.0.0.1" if refusal == "wrong-hostname" else "localhost"
            async with (
                httpx.AsyncClient(
                    verify=context, trust_env=False, follow_redirects=False, http2=False, timeout=2
                ) as http,
                native_service(http, f"https://{host}:{peer.port}/arcgis") as (
                    service,
                    recorder,
                    admission,
                    session,
                ),
            ):
                before = datetime.now(UTC)
                result = await asyncio.wait_for(service.run("hosting"), timeout=5)
                after = datetime.now(UTC)
            assert len(admission) == 2 and len(recorder.steps) == 3 and session.live
            assert peer.connections == 0 and peer.requests == []
            assert result.status == "failed" and result.error_class == ErrorClass.TLS
            assert result.http_status is None and result.arcgis_code is None
            assert result.network_phases.error_class == ErrorClass.TLS
            assert result.network_phases.native_event_names == [
                "connection.connect_tcp.started",
                "connection.connect_tcp.complete",
                "connection.start_tls.started",
                "connection.start_tls.failed",
            ]
            assert "transport_failed" in result.network_phases.issues
            assert_safe_native_result(result, before, after)

    asyncio.run(run())


def test_actual_server_redirect_is_never_followed_and_response_metadata_stays_private():
    async def run():
        redirect = Reply(b"", 302, f"https://foreign.invalid/{PRIVATE}")
        async with owned_https_peer(redirect) as peer:
            async with (
                httpx.AsyncClient(
                    verify=trusted_fixture_context(),
                    trust_env=False,
                    follow_redirects=False,
                    http2=False,
                    timeout=2,
                ) as http,
                native_service(http, f"https://localhost:{peer.port}/arcgis") as (service, recorder, _, _),
            ):
                before = datetime.now(UTC)
                result = await asyncio.wait_for(service.run("hosting"), timeout=5)
                after = datetime.now(UTC)
            assert len(peer.requests) == peer.connections == 1
            assert result.status == "failed" and result.http_status == 302
            assert result.error_class == recorder.steps[-1].classification == ErrorClass.HTTP_RESPONSE
            assert "transport_failed" not in result.network_phases.issues
            assert_anonymous_fixed_request(peer.requests[0])
            assert_safe_native_result(result, before, after)

    asyncio.run(run())


def test_actual_server_body_size_bound_stops_stream_and_withholds_private_payload():
    async def run():
        body = b"{" + b" " * InventoryClient.MAX_RESPONSE_BYTES + PRIVATE.encode() + b"}"
        async with owned_https_peer(Reply(body)) as peer:
            async with (
                httpx.AsyncClient(
                    verify=trusted_fixture_context(),
                    trust_env=False,
                    follow_redirects=False,
                    http2=False,
                    timeout=2,
                ) as http,
                native_service(http, f"https://localhost:{peer.port}/arcgis") as (service, recorder, _, _),
            ):
                result = await asyncio.wait_for(service.run("hosting"), timeout=5)
            assert len(peer.requests) == 1 and result.status == "failed" and result.http_status == 200
            assert result.error_class == recorder.steps[-1].classification == ErrorClass.RESPONSE_LIMIT
            assert "http11.receive_response_body.started" in result.network_phases.native_event_names
            assert "http11.response_closed.complete" in result.network_phases.native_event_names
            assert "transport_failed" not in result.network_phases.issues
            assert PRIVATE not in result.model_dump_json() and PORTAL_TOKEN not in result.model_dump_json()
            assert_anonymous_fixed_request(peer.requests[0])

    asyncio.run(run())


def test_actual_server_arcgis_error_inside_http_200_remains_failed_without_rejecting_portal():
    async def run():
        body = {"error": {"code": 500, "message": PRIVATE}}
        async with owned_https_peer(Reply.json(body)) as peer:
            async with (
                httpx.AsyncClient(
                    verify=trusted_fixture_context(),
                    trust_env=False,
                    follow_redirects=False,
                    http2=False,
                    timeout=2,
                ) as http,
                native_service(http, f"https://localhost:{peer.port}/arcgis") as (
                    service,
                    recorder,
                    _,
                    session,
                ),
            ):
                before = datetime.now(UTC)
                result = await asyncio.wait_for(service.run("hosting"), timeout=5)
                after = datetime.now(UTC)
            assert len(peer.requests) == 1 and session.live
            assert result.status == "failed" and (result.http_status, result.arcgis_code) == (200, 500)
            assert result.error_class == recorder.steps[-1].classification == ErrorClass.PORTAL_API_ERROR
            assert result.network_phases.status == "complete"
            assert "transport_failed" not in result.network_phases.issues
            assert_anonymous_fixed_request(peer.requests[0])
            assert_safe_native_result(result, before, after)

    asyncio.run(run())
