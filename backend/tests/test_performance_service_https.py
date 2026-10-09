"""Service metadata/query use isolated verified HTTPS; only the query supplies native facts."""

import asyncio
import ssl
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from urllib.parse import parse_qs

import httpx
import pytest

from app.inventory.client import InventoryClient
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.sources import MonitoringSourceResolver
from app.operations.catalog import ErrorClass
from app.operations.policy import OperationsError
from app.performance.network_phases import NetworkPhaseCode
from app.performance.service_probe_config import ServiceProbeRegistry
from app.performance.service_query_probes import ServiceQueryProbeService
from tests.test_inventory_client import NOW, PORTAL, PORTAL_TOKEN, REFERER, SERVER_TOKEN, Session, issued
from tests.test_performance_probe_https import (
    PREFIXES,
    PRIVATE,
    Reply,
    assert_safe_native_result,
    owned_https_peer,
    request_target,
    trusted_fixture_context,
)
from tests.test_performance_probes import Recorder
from tests.test_performance_service_config import configured

METADATA = {
    "id": 0,
    "type": "Feature Layer",
    "capabilities": "Query",
    "name": PRIVATE,
    "url": f"https://foreign.invalid/{PRIVATE}",
}


@asynccontextmanager
async def native_service(public_url, *, final_http=None):
    session, gate, recorder = Session(), asyncio.Semaphore(1), Recorder()
    target = InventoryTarget(
        key="hosting",
        kind="server",
        label="Synthetic owned HTTPS service",
        public_url=public_url,
        admin_url=public_url + "/admin",
    )
    registry = TargetRegistry([target])
    portal_calls, written = [], []

    def portal_peer(request):
        portal_calls.append(request)
        assert request.url.host == "portal.example" and request.extensions.get("trace") is None
        assert request.headers["Cookie"] == ""
        if request.url.path.endswith("/generateToken"):
            assert request.method == "POST" and "X-Esri-Authorization" not in request.headers
            assert parse_qs(request.content.decode()) == {
                "f": ["json"],
                "token": [PORTAL_TOKEN],
                "serverUrl": [target.public_url],
            }
            body = issued()
        else:
            assert (
                request.method == "GET"
                and request.headers["X-Esri-Authorization"] == f"Bearer {PORTAL_TOKEN}"
            )
            body = (
                {"id": "owned-org"}
                if request.url.path.endswith("/self")
                else {
                    "servers": [
                        {"id": "owned-server", "url": target.public_url, "adminUrl": target.admin_url}
                    ]
                }
            )
        return httpx.Response(200, json=body)

    async with httpx.AsyncClient(
        verify=trusted_fixture_context(),
        trust_env=False,
        follow_redirects=False,
        http2=False,
        timeout=2,
        mounts={"https://portal.example": httpx.MockTransport(portal_peer)},
    ) as admission_http:

        def admission(observed):
            return InventoryClient(
                admission_http, PORTAL, session.lease, REFERER, gate, observed, wall_clock=lambda: NOW
            )

        def resolver(observed):
            return MonitoringSourceResolver(admission(observed), registry)

        def final(network, observed):
            return InventoryClient(
                final_http or admission_http,
                PORTAL,
                session.lease,
                REFERER,
                gate,
                observed,
                transport_trace=network.trace,
            )

        async def save(result):
            written.append(result)

        yield (
            ServiceQueryProbeService(
                ServiceProbeRegistry([configured()], registry),
                resolver,
                admission,
                final,
                session.lease.confirm,
                recorder,
                save,
            ),
            recorder,
            portal_calls,
            written,
            session,
        )


def assert_scoped_fixed_request(request, *, query):
    path = "/arcgis/rest/services/Synthetic/EmptyCount/FeatureServer/0"
    expected = {"f": ["json"]}
    if query:
        path += "/query"
        expected.update(where=["1=0"], returnCountOnly=["true"], returnGeometry=["false"])
    assert request_target(request) == (path, expected)
    lines = request.split(b"\r\n\r\n", 1)[0].split(b"\r\n")[1:]
    headers = {line.partition(b":")[0].lower(): line.partition(b":")[2].strip() for line in lines}
    assert headers[b"cookie"] == b""
    assert headers[b"x-esri-authorization"] == f"Bearer {SERVER_TOKEN}".encode()
    assert (
        b"authorization" not in headers
        and PORTAL_TOKEN.encode() not in request
        and PRIVATE.encode() not in request
    )


def assert_safe(result, before, after):
    assert_safe_native_result(result, before, after)
    assert result.kind == "service-empty-count" and result.source_key == "hosting"
    assert result.service_key == "synthetic-empty-count" and result.returned_count == (
        0 if result.status == "completed" else None
    )
    payload = result.model_dump_json()
    assert (
        PORTAL_TOKEN not in payload
        and SERVER_TOKEN not in payload
        and "EmptyCount" not in payload
        and "capabilities" not in payload
    )


def test_real_metadata_connection_reuse_does_not_borrow_its_connection_or_tls_events_for_the_query():
    async def run():
        async with owned_https_peer(
            Reply.json(METADATA), Reply.json({"count": 0}), Reply.json(METADATA), Reply.json({"count": 0})
        ) as peer:
            async with native_service(f"https://localhost:{peer.port}/arcgis") as (
                service,
                recorder,
                portal,
                written,
                session,
            ):
                before = datetime.now(UTC)
                first = await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
                middle = datetime.now(UTC)
                second = await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
                after = datetime.now(UTC)
            assert peer.connections == 1 and len(peer.requests) == 4 and len(portal) == 6
            assert len(recorder.steps) == 10 and written == [first, second] and session.live
            for result, start, end in [(first, before, middle), (second, middle, after)]:
                assert result.status == "completed" and result.network_phases.status == "partial"
                assert result.network_phases.native_event_names == [
                    f"{prefix}.{state}" for prefix in PREFIXES[2:] for state in ("started", "complete")
                ]
                assert result.network_phases.unobserved_phase_codes == [
                    NetworkPhaseCode.CONNECT,
                    NetworkPhaseCode.TLS,
                ]
                assert_safe(result, start, end)
            for index, request in enumerate(peer.requests):
                assert_scoped_fixed_request(request, query=index % 2 == 1)

    asyncio.run(run())


def test_separate_verified_final_connection_supplies_only_its_own_real_query_native_intervals():
    async def run():
        async with owned_https_peer(Reply.json(METADATA), Reply.json({"count": 0})) as peer:
            async with httpx.AsyncClient(
                verify=trusted_fixture_context(),
                trust_env=False,
                follow_redirects=False,
                http2=False,
                timeout=2,
            ) as final:
                async with native_service(f"https://localhost:{peer.port}/arcgis", final_http=final) as (
                    service,
                    _,
                    _,
                    _,
                    _,
                ):
                    before = datetime.now(UTC)
                    result = await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
                    after = datetime.now(UTC)
            assert peer.connections == len(peer.requests) == 2
            assert result.status == "completed" and result.network_phases.status == "complete"
            assert result.network_phases.native_event_names == [
                f"{prefix}.{state}" for prefix in PREFIXES for state in ("started", "complete")
            ]
            assert_safe(result, before, after)
            assert_scoped_fixed_request(peer.requests[-1], query=True)

    asyncio.run(run())


def test_real_final_tls_refusal_keeps_admission_http_facts_out_and_sends_no_query_application_request():
    async def run():
        async with owned_https_peer(Reply.json(METADATA)) as peer:
            async with httpx.AsyncClient(
                verify=ssl.create_default_context(),
                trust_env=False,
                follow_redirects=False,
                http2=False,
                timeout=2,
            ) as final:
                async with native_service(f"https://localhost:{peer.port}/arcgis", final_http=final) as (
                    service,
                    recorder,
                    portal,
                    written,
                    session,
                ):
                    before = datetime.now(UTC)
                    result = await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
                    after = datetime.now(UTC)
            assert len(peer.requests) == peer.connections == 1 and len(portal) == 3 and session.live
            assert (
                result.status == "failed"
                and result.error_class == recorder.steps[-1].classification == ErrorClass.TLS
            )
            assert result.http_status is None and result.arcgis_code is None and written == [result]
            assert result.network_phases.native_event_names == [
                "connection.connect_tcp.started",
                "connection.connect_tcp.complete",
                "connection.start_tls.started",
                "connection.start_tls.failed",
            ]
            assert "transport_failed" in result.network_phases.issues
            assert_safe(result, before, after)

    asyncio.run(run())


def test_real_metadata_hostname_refusal_is_admission_failure_without_any_query_dto_or_private_write():
    async def run():
        async with owned_https_peer(Reply.json(METADATA)) as peer:
            async with native_service(f"https://127.0.0.1:{peer.port}/arcgis") as (
                service,
                recorder,
                portal,
                written,
                session,
            ):
                with pytest.raises(OperationsError) as caught:
                    await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
            assert (caught.value.status, caught.value.code) == (503, "SERVICE_PROBE_NOT_VERIFIED")
            assert (
                len(portal) == 3
                and len(recorder.steps) == 4
                and recorder.steps[-1].classification == ErrorClass.TLS
            )
            assert peer.requests == [] and peer.connections == 0 and written == [] and session.live

    asyncio.run(run())


def test_real_query_redirect_is_not_followed_and_metadata_cookie_is_never_inherited():
    async def run():
        async with owned_https_peer(
            Reply.json(METADATA), Reply(b"", 302, f"https://foreign.invalid/{PRIVATE}")
        ) as peer:
            async with native_service(f"https://localhost:{peer.port}/arcgis") as (
                service,
                recorder,
                _,
                _,
                session,
            ):
                before = datetime.now(UTC)
                result = await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
                after = datetime.now(UTC)
            assert len(peer.requests) == 2 and result.http_status == 302 and session.live
            assert result.error_class == recorder.steps[-1].classification == ErrorClass.HTTP_RESPONSE
            assert "transport_failed" not in result.network_phases.issues
            assert_scoped_fixed_request(peer.requests[-1], query=True)
            assert_safe(result, before, after)

    asyncio.run(run())


@pytest.mark.parametrize(
    "body,expected",
    [
        ({"count": 1}, ErrorClass.INVALID_RESPONSE),
        ({"error": {"code": 500, "message": PRIVATE}}, ErrorClass.PORTAL_API_ERROR),
    ],
)
def test_real_query_invalid_count_or_arcgis_error_inside_http_200_is_failed_and_private(body, expected):
    async def run():
        async with owned_https_peer(Reply.json(METADATA), Reply.json(body)) as peer:
            async with native_service(f"https://localhost:{peer.port}/arcgis") as (
                service,
                recorder,
                _,
                _,
                session,
            ):
                before = datetime.now(UTC)
                result = await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
                after = datetime.now(UTC)
            assert len(peer.requests) == 2 and result.http_status == 200 and session.live
            assert result.error_class == recorder.steps[-1].classification == expected
            assert "transport_failed" not in result.network_phases.issues
            assert_scoped_fixed_request(peer.requests[-1], query=True)
            assert_safe(result, before, after)

    asyncio.run(run())


def test_real_query_stream_bound_closes_response_without_publishing_private_rows_or_headers():
    async def run():
        body = b"{" + b" " * InventoryClient.MAX_RESPONSE_BYTES + PRIVATE.encode() + b"}"
        async with owned_https_peer(Reply.json(METADATA), Reply(body)) as peer:
            async with native_service(f"https://localhost:{peer.port}/arcgis") as (
                service,
                recorder,
                _,
                _,
                _,
            ):
                result = await asyncio.wait_for(service.run("synthetic-empty-count"), timeout=5)
            assert len(peer.requests) == 2 and result.http_status == 200
            assert result.error_class == recorder.steps[-1].classification == ErrorClass.RESPONSE_LIMIT
            assert "http11.response_closed.complete" in result.network_phases.native_event_names
            assert "transport_failed" not in result.network_phases.issues
            assert PRIVATE not in result.model_dump_json() and SERVER_TOKEN not in result.model_dump_json()
            assert_scoped_fixed_request(peer.requests[-1], query=True)

    asyncio.run(run())
