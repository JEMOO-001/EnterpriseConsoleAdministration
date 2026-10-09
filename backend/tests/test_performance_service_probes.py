"""Fixed service queries preserve current admission, credentials and final-exchange facts."""

import asyncio
import ssl
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

import httpx
import pytest

from app.auth.errors import ConsoleAuthError
from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.monitoring.sources import MonitoringSourceResolver
from app.operations.catalog import ErrorClass
from app.operations.policy import OperationsError
from app.performance.probe_models import SERVICE_PROBE_LIMITATIONS
from app.performance.service_probe_config import ServiceProbeRegistry
from app.performance.service_query_probes import ServiceQueryProbeService
from tests.test_inventory_client import NOW, PORTAL, PORTAL_TOKEN, REFERER, SERVER_TOKEN, Session, issued
from tests.test_monitoring_sources import CONFIGURED, REGISTRATION
from tests.test_performance_probes import PREFIXES, PRIVATE, Peer, Recorder, Reply, event
from tests.test_performance_service_config import configured

METADATA = {
    "id": 0,
    "type": "Feature Layer",
    "capabilities": "Query,Create,Update",
    "name": PRIVATE,
    "url": f"https://foreign.invalid/{PRIVATE}",
}
LAYER_TEMPLATE = "service/rest/services/{service}/{type}/{layer}"
QUERY_TEMPLATE = LAYER_TEMPLATE + "/query"


@asynccontextmanager
async def harness(
    *,
    probe=None,
    query=None,
    metadata=None,
    exchange=None,
    registered=None,
    session=None,
    gate=None,
    observer=None,
    save=None,
):
    probe, session = probe or configured(), session or Session()
    gate, recorder = gate or asyncio.Semaphore(1), observer or Recorder()
    factories, written = [], []

    async def resolve_reply(candidate, request, default):
        value = candidate(request) if callable(candidate) else candidate
        if asyncio.iscoroutine(value):
            value = await value
        return default if value is None else value

    async def respond(request):
        if request.url.host == "portal.example":
            assert request.extensions.get("trace") is None and request.headers["Cookie"] == ""
            if request.url.path.endswith("/generateToken"):
                assert request.method == "POST"
                assert "X-Esri-Authorization" not in request.headers
                assert parse_qs(request.content.decode()) == {
                    "f": ["json"],
                    "token": [PORTAL_TOKEN],
                    "serverUrl": [CONFIGURED.public_url],
                }
                body = await resolve_reply(exchange, request, issued())
            else:
                assert request.method == "GET"
                assert request.headers["X-Esri-Authorization"] == f"Bearer {PORTAL_TOKEN}"
                body = (
                    {"id": "fixture-org"}
                    if request.url.path.endswith("/self")
                    else await resolve_reply(registered, request, {"servers": [REGISTRATION]})
                )
            return body if isinstance(body, (Reply, httpx.Response)) else Reply(body)
        assert request.url.host == "gateway.example" and request.method == "GET"
        assert request.headers["X-Esri-Authorization"] == f"Bearer {SERVER_TOKEN}"
        assert (
            request.headers["Cookie"] == ""
            and PORTAL_TOKEN not in str(request.url) + request.content.decode()
        )
        layer_path = "/arcgis/" + "/".join(probe.layer_segments)
        if request.url.path == layer_path:
            assert dict(request.url.params) == {"f": "json"} and request.extensions.get("trace") is None
            body = await resolve_reply(metadata, request, METADATA)
        else:
            assert request.url.path == layer_path + "/query" and not request.content
            assert dict(request.url.params) == {
                "f": "json",
                "where": "1=0",
                "returnCountOnly": "true",
                "returnGeometry": "false",
            }
            assert request.extensions.get("trace") is not None
            body = await resolve_reply(query, request, Reply({"count": 0, "private": PRIVATE}))
        return body if isinstance(body, (Reply, httpx.Response)) else Reply(body)

    peer = Peer(respond)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(peer), trust_env=False, follow_redirects=False
    ) as http:

        def admission(observed):
            return InventoryClient(
                http, PORTAL, session.lease, REFERER, gate, observed, wall_clock=lambda: NOW
            )

        def resolver(observed):
            return MonitoringSourceResolver(admission(observed), TargetRegistry([CONFIGURED]))

        def final(network, observed):
            factories.append((network, observed))
            return InventoryClient(
                http, PORTAL, session.lease, REFERER, gate, observed, transport_trace=network.trace
            )

        async def write(result):
            written.append(result)
            if save is not None:
                await save(result)

        service = ServiceQueryProbeService(
            ServiceProbeRegistry([probe], TargetRegistry([CONFIGURED])),
            resolver,
            admission,
            final,
            session.lease.confirm,
            recorder,
            write,
        )
        yield service, peer, recorder, factories, written, session, gate


def assert_safe(result):
    assert result.kind == "service-empty-count" and result.source_key == "hosting"
    assert result.service_key == "synthetic-empty-count"
    assert result.label == "Configured service empty-count query"
    assert result.limitations == list(SERVICE_PROBE_LIMITATIONS)
    assert result.returned_count == (0 if result.status == "completed" else None)
    for hidden in (
        PRIVATE,
        PORTAL_TOKEN,
        SERVER_TOKEN,
        "portal.example",
        "gateway.example",
        "foreign.invalid",
        "EmptyCount",
        "capabilities",
    ):
        assert hidden not in result.model_dump_json()


@pytest.mark.parametrize(
    "kind,capabilities", [("FeatureServer", "Query, Create"), ("MapServer", " Map, Query, Data ")]
)
def test_current_registration_scoped_token_and_metadata_precede_only_the_fixed_query_native_events(
    kind, capabilities
):
    async def run():
        probe = configured(service_kind=kind)
        async with harness(probe=probe, metadata={**METADATA, "capabilities": capabilities}) as (
            service,
            peer,
            recorder,
            factories,
            written,
            session,
            _,
        ):
            result = await service.run(probe.key)
            assert len(peer.requests) == len(recorder.steps) == 5 and len(factories) == 1
            assert [step.span.endpoint for step in recorder.steps] == [
                "sharing/rest/portals/self",
                "sharing/rest/portals/{portalId}/servers",
                "sharing/rest/generateToken",
                LAYER_TEMPLATE,
                QUERY_TEMPLATE,
            ]
            assert all(step.span.exchange_started and step.classification is None for step in recorder.steps)
            assert factories[0][1].span is recorder.steps[-1].span
            assert result.status == "completed" and result.http_status == 200 and session.live
            assert result.network_phases.status == "complete" and len(result.network_phases.phases) == 7
            assert result.network_phases.native_event_names == [
                f"{prefix}.{state}"
                for prefix in (*PREFIXES, "http11.receive_response_body", "http11.response_closed")
                for state in ("started", "complete")
            ]
            assert written == [result]
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "key", [None, False, 1, [], "", "UPPER", "../layer", "https://foreign.invalid/query", "unknown"]
)
def test_invalid_or_unconfigured_selector_never_starts_source_admission(key):
    async def run():
        async with harness() as (service, peer, _, factories, written, _, _):
            with pytest.raises(ConsoleAuthError) as caught:
                await service.run(key)
            assert caught.value.status == 422 and peer.requests == factories == written == []

    asyncio.run(run())


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        {**METADATA, "id": False},
        {**METADATA, "id": "0"},
        {**METADATA, "id": 1},
        {**METADATA, "type": "Table"},
        {**METADATA, "type": "Raster Layer"},
        {**METADATA, "capabilities": "Create,Update"},
        {**METADATA, "capabilities": "QueryRelatedRecords"},
        {**METADATA, "capabilities": "query"},
        {**METADATA, "capabilities": ["Query"]},
        {**METADATA, "capabilities": "Query\n"},
        {**METADATA, "capabilities": "Query," + "a" * 257},
        {"error": {"code": 403, "message": PRIVATE}},
    ],
)
def test_unverified_unsupported_or_invisible_metadata_produces_no_query_or_target_result(metadata):
    async def run():
        async with harness(metadata=metadata) as (service, peer, recorder, factories, written, session, _):
            with pytest.raises(OperationsError) as caught:
                await service.run("synthetic-empty-count")
            assert (caught.value.status, caught.value.code) == (503, "SERVICE_PROBE_NOT_VERIFIED")
            assert (
                len(peer.requests) == len(recorder.steps) == 4 and factories == written == [] and session.live
            )
            assert all(not request.url.path.endswith("/query") for request in peer.requests)
            assert PRIVATE not in str(caught.value)

    asyncio.run(run())


def test_map_layer_query_requires_both_query_and_documented_data_capabilities():
    async def run():
        async with harness(
            probe=configured(service_kind="MapServer"), metadata={**METADATA, "capabilities": "Map,Query"}
        ) as (service, peer, _, factories, written, _, _):
            with pytest.raises(OperationsError):
                await service.run("synthetic-empty-count")
            assert len(peer.requests) == 4 and factories == written == []

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["registration", "exchange", "metadata"])
def test_ordinary_admission_denial_stops_before_query_without_borrowing_its_http_facts(stage):
    async def run():
        denial = Reply({"error": {"code": 403, "message": PRIVATE}}, 200)
        args = {"registered" if stage == "registration" else stage: denial}
        async with harness(**args) as (service, peer, recorder, factories, written, session, _):
            with pytest.raises(OperationsError) as caught:
                await service.run("synthetic-empty-count")
            assert caught.value.code == "SERVICE_PROBE_NOT_VERIFIED" and session.live
            assert len(peer.requests) == (2 if stage == "registration" else 3 if stage == "exchange" else 4)
            assert (recorder.steps[-1].span.http_status, recorder.steps[-1].span.arcgis_code) == (200, 403)
            assert factories == written == []

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["registration", "exchange"])
def test_portal_credential_rejection_ends_the_real_session_and_is_not_masked_as_admission_failure(stage):
    async def run():
        args = {
            "registered" if stage == "registration" else "exchange": {
                "error": {"code": 498, "message": PRIVATE}
            }
        }
        async with harness(**args) as (service, _, _, factories, written, session, _):
            with pytest.raises(PortalAuthenticationError):
                await service.run("synthetic-empty-count")
            assert not session.live and factories == written == []

    asyncio.run(run())


@pytest.mark.parametrize("count", [False, True, "0", 0.0, None, -1, 1, [], {}])
def test_final_count_must_be_a_strict_integer_zero_inside_the_actual_observer_step(count):
    async def run():
        async with harness(query={"count": count}) as (service, _, recorder, _, written, session, _):
            result = await service.run("synthetic-empty-count")
            assert result.error_class == recorder.steps[-1].classification == ErrorClass.INVALID_RESPONSE
            assert result.http_status == 200 and result.returned_count is None and session.live
            assert result.network_phases.status == "complete" and len(written) == 1
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize("status", [401, 403, 404, 498, 499, 302, 503])
def test_final_query_refusal_does_not_retry_exchange_follow_redirects_or_reject_portal(status):
    async def run():
        async with harness(query=Reply({"private": PRIVATE}, status)) as (
            service,
            peer,
            recorder,
            _,
            _,
            session,
            _,
        ):
            result = await service.run("synthetic-empty-count")
            assert (
                result.status == "failed" and result.http_status == status and result.returned_count is None
            )
            assert result.error_class == recorder.steps[-1].classification != ErrorClass.AUTH_TOKEN
            assert len(peer.requests) == 5 and session.live
            assert "transport_failed" not in result.network_phases.issues
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize("code", [403, 498, 499, 500])
def test_arcgis_error_inside_final_http_200_is_a_failed_query_not_a_failed_portal_session(code):
    async def run():
        async with harness(query={"error": {"code": code, "message": PRIVATE}}) as (
            service,
            _,
            recorder,
            _,
            _,
            session,
            _,
        ):
            result = await service.run("synthetic-empty-count")
            assert result.status == "failed" and (result.http_status, result.arcgis_code) == (200, code)
            assert result.error_class == recorder.steps[-1].classification != ErrorClass.AUTH_TOKEN
            assert session.live and "transport_failed" not in result.network_phases.issues
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage", ["registration-queue", "registration", "exchange", "metadata", "query-headers", "query-body"]
)
def test_one_budget_includes_all_admission_and_final_transfer_but_only_query_has_native_failures(
    monkeypatch, stage
):
    monkeypatch.setattr(ServiceQueryProbeService, "PROBE_TIMEOUT_SECONDS", 0.03)

    async def stall(_):
        await asyncio.Event().wait()

    class Body(httpx.AsyncByteStream):
        def __init__(self, trace):
            self.trace = trace

        async def __aiter__(self):
            await event(self.trace, "http11.receive_response_body.started")
            yield b'{"count":'
            await asyncio.Event().wait()

        async def aclose(self):
            await event(self.trace, "http11.response_closed.started")
            await event(self.trace, "http11.response_closed.complete")

    async def run():
        gate = asyncio.Semaphore(1)
        if stage == "registration-queue":
            await gate.acquire()
        args = {"gate": gate}
        if stage in ("registration", "exchange", "metadata"):
            args["registered" if stage == "registration" else stage] = stall
        elif stage == "query-headers":
            args["query"] = stall
        elif stage == "query-body":

            def reply(request):
                return httpx.Response(200, stream=Body(request.extensions.get("trace")))

            args["query"] = reply
        async with harness(**args) as (service, peer, recorder, factories, written, _, _):
            if not stage.startswith("query"):
                with pytest.raises(OperationsError) as caught:
                    await service.run("synthetic-empty-count")
                assert caught.value.code == "SERVICE_PROBE_ADMISSION_TIMEOUT" and factories == written == []
                assert all(not request.url.path.endswith("/query") for request in peer.requests)
            else:
                result = await service.run("synthetic-empty-count")
                assert result.error_class == recorder.steps[-1].classification == ErrorClass.NETWORK
                assert result.http_status == (200 if stage == "query-body" else None)
                assert (
                    result.network_phases.error_class == ErrorClass.NETWORK
                    and "transport_failed" in result.network_phases.issues
                )
                assert len(written) == 1
            assert gate.locked() == (stage == "registration-queue")
        if stage == "registration-queue":
            gate.release()

    asyncio.run(run())


@pytest.mark.parametrize("tls", [False, True])
def test_original_final_network_or_tls_cause_survives_safe_inventory_error_projection(tls):
    async def reply(request):
        error = httpx.ConnectError(PRIVATE, request=request)
        if tls:
            raise error from ssl.SSLError(PRIVATE)
        raise error

    async def run():
        async with harness(query=reply) as (service, _, recorder, _, _, _, _):
            result = await service.run("synthetic-empty-count")
            expected = ErrorClass.TLS if tls else ErrorClass.NETWORK
            assert (
                result.error_class
                == recorder.steps[-1].classification
                == result.network_phases.error_class
                == expected
            )
            assert result.http_status is None and result.returned_count is None
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["exchange", "metadata", "query"])
def test_real_signout_during_admission_or_query_withholds_dto_and_private_write(stage):
    async def run():
        session = Session()

        def signout(_):
            session.sign_out()
            return issued() if stage == "exchange" else METADATA if stage == "metadata" else {"count": 0}

        async with harness(session=session, **{stage: signout}) as (service, _, _, _, written, _, gate):
            with pytest.raises(PortalAuthenticationError):
                await service.run("synthetic-empty-count")
            assert written == [] and not gate.locked()

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["exchange", "metadata", "query"])
def test_caller_cancellation_remains_cancellation_and_releases_gate_without_private_result(stage):
    async def run():
        started = asyncio.Event()

        async def stall(_):
            started.set()
            await asyncio.Event().wait()

        async with harness(**{stage: stall}) as (service, _, recorder, _, written, _, gate):
            pending = asyncio.create_task(service.run("synthetic-empty-count"))
            await started.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert recorder.steps[-1].classification == ErrorClass.CANCELLED
            assert written == [] and not gate.locked()

    asyncio.run(run())


def test_required_private_writer_failure_propagates_and_no_dto_can_leave_the_service():
    async def refuse(_):
        raise OperationsError(503, "OPERATIONS_STORAGE_UNAVAILABLE", "Synthetic storage refusal.")

    async def run():
        async with harness(save=refuse) as (service, peer, _, _, written, _, _):
            with pytest.raises(OperationsError, match="Synthetic storage refusal"):
                await service.run("synthetic-empty-count")
            assert len(peer.requests) == 5 and len(written) == 1

    asyncio.run(run())
