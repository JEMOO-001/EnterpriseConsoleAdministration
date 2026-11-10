"""Real native client, original lease and query observer against synthetic HTTP only."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from app.auth.errors import ConsoleAuthError
from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.operations.catalog import ErrorClass
from app.operations.policy import OperationsError
from app.performance.cohort_models import COHORT_QUERY_LIMITATIONS, COHORT_VERSION
from app.performance.cohort_probe import CohortQueryProbeService
from app.performance.service_probe_config import ServiceProbeRegistry
from tests.test_inventory_client import NOW, PORTAL, PORTAL_TOKEN, REFERER, SERVER_TOKEN, Session, issued
from tests.test_monitoring_sources import CONFIGURED, REGISTRATION
from tests.test_performance_probes import PRIVATE, Peer, Recorder, Reply
from tests.test_performance_service_config import configured

WALL = datetime(2026, 10, 17, 12, tzinfo=UTC)
LAYER = {"id": 0, "type": "Feature Layer", "capabilities": "Query,Data,Map", "private": PRIVATE}
MARKERS = {
    "lifecycleinfos": [
        {"type": "created", "timestamp": 0, "user": PRIVATE},
        {"type": "started", "timestamp": 253402300799999},
    ],
    "lastmodified": 0,
    "private": PRIVATE,
}
QUERY_TEMPLATE = "service/rest/services/{service}/{type}/{layer}/query"


class Writer:
    def __init__(self, begin=None, stage=None):
        self.receipt = object()
        self.begun, self.captures = [], []
        self._begin, self._stage = begin, stage

    async def begin(self, probe, source):
        self.begun.append((probe, source))
        if self._begin is not None:
            await self._begin()
        return self.receipt

    async def stage(self, receipt, capture):
        assert receipt is self.receipt
        self.captures.append(capture)
        if self._stage is not None:
            await self._stage()


@asynccontextmanager
async def harness(
    *,
    probe=None,
    overrides=None,
    writer=None,
    observer=None,
    clock=None,
    monotonic_ns=None,
    final_session=None,
    gate=None,
):
    probe = probe or configured(service_kind="MapServer")
    session, recorder = Session(), observer or Recorder()
    writer, gate = writer or Writer(), gate or asyncio.Semaphore(1)
    registry = TargetRegistry([CONFIGURED])
    probes = ServiceProbeRegistry([probe], registry)
    current = [registry, probes]
    calls, factories = [], []
    counts = {"registration": 0, "self": 0, "admin": 0, "layer": 0, "lifecycle": 0}

    async def respond(request):
        assert writer.begun == [(probe.key, probe.source)]
        assert request.headers["Cookie"] == ""
        assert PORTAL_TOKEN not in str(request.url)
        if request.url.host == "portal.example":
            assert request.extensions.get("trace") is None
            if request.url.path.endswith("generateToken"):
                stage, body = "exchange", issued()
                assert request.method == "POST"
                assert parse_qs(request.content.decode()) == {
                    "f": ["json"],
                    "token": [PORTAL_TOKEN],
                    "serverUrl": [CONFIGURED.public_url],
                }
            else:
                assert request.headers["X-Esri-Authorization"] == f"Bearer {PORTAL_TOKEN}"
                key = "self" if request.url.path.endswith("/self") else "registration"
                counts[key] += 1
                stage = ("before_" if counts[key] == 1 else "after_") + key
                body = {"id": "fixture-org"} if key == "self" else {"servers": [REGISTRATION]}
        else:
            assert request.method == "GET" and not request.content
            assert PORTAL_TOKEN not in request.content.decode()
            assert request.headers["X-Esri-Authorization"] == f"Bearer {SERVER_TOKEN}"
            if request.url.path.endswith("/query"):
                stage, body = "query", {"count": 0, "private": PRIVATE}
                assert request.url.path == "/arcgis/" + "/".join(probe.layer_segments) + "/query"
                assert dict(request.url.params) == {
                    "f": "json",
                    "where": "1=0",
                    "returnCountOnly": "true",
                    "returnGeometry": "false",
                }
                assert request.extensions.get("trace") is not None
            else:
                assert dict(request.url.params) == {"f": "json"}
                assert request.extensions.get("trace") is None
                if request.url.path.endswith("/lifecycleinfos"):
                    key, body = "lifecycle", MARKERS
                elif request.url.host == "gateway.example":
                    key, body = "layer", LAYER
                    assert request.url.path == "/arcgis/" + "/".join(probe.layer_segments)
                else:
                    key, body = "admin", {"serviceName": probe.service_path[-1], "type": "MapServer"}
                    if probe.service_kind == "FeatureServer":
                        body["extensions"] = [{"typeName": "FeatureServer", "enabled": "true"}]
                    assert request.url.path == "/server/services/" + "/".join(
                        (*probe.service_path[:-1], probe.service_path[-1] + ".MapServer")
                    )
                counts[key] += 1
                stage = ("before_" if counts[key] == 1 else "after_") + key
        calls.append(stage)
        override = (overrides or {}).get(stage)
        if override is not None:
            body = override(request, session, current) if callable(override) else override
            if asyncio.iscoroutine(body):
                body = await body
        return body if isinstance(body, (Reply, httpx.Response)) else Reply(body)

    peer = Peer(respond)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(peer), trust_env=False, follow_redirects=False
    ) as http:
        client = InventoryClient(http, PORTAL, session.lease, REFERER, gate, recorder, wall_clock=lambda: NOW)

        def final(network, observed):
            factories.append((network, observed))
            return InventoryClient(
                http,
                PORTAL,
                final_session.lease if final_session else session.lease,
                REFERER,
                gate,
                observed,
                wall_clock=lambda: NOW,
                transport_trace=network.trace,
            )

        options = {"clock": clock or (lambda: WALL)}
        if monotonic_ns is not None:
            options["monotonic_ns"] = monotonic_ns
        service = CohortQueryProbeService(
            client,
            registry,
            probes,
            lambda: tuple(current),
            session.lease.confirm,
            writer,
            final,
            recorder,
            **options,
        )
        yield service, peer, calls, writer, recorder, session, current, factories, gate


def assert_private(result):
    assert result.recording == "provisional"
    assert result.query.version == COHORT_VERSION
    assert result.query.limitations == list(COHORT_QUERY_LIMITATIONS)
    encoded = result.model_dump_json()
    for hidden in (
        PRIVATE,
        PORTAL_TOKEN,
        SERVER_TOKEN,
        "portal.example",
        "gateway.example",
        "gis.example",
        "EmptyCount",
    ):
        assert hidden not in encoded
    assert all(
        hidden not in result.model_dump()
        for hidden in ("before_digest", "after_digest", "receipt", "witness")
    )


@pytest.mark.parametrize("kind", ["MapServer", "FeatureServer"])
def test_exact_before_query_reverse_after_reads_use_one_scoped_token_and_only_query_native_events(kind):
    async def run():
        probe = configured(
            service_kind=kind, lifecycle_admin_kind="MapServer" if kind == "FeatureServer" else None
        )
        async with harness(probe=probe) as (service, peer, calls, writer, recorder, session, _, factories, _):
            result = await service.run(probe.key)
            assert calls == [
                "before_self",
                "before_registration",
                "exchange",
                "before_admin",
                "before_layer",
                "before_lifecycle",
                "query",
                "after_lifecycle",
                "after_layer",
                "after_admin",
                "after_self",
                "after_registration",
            ]
            assert len(peer.requests) == len(recorder.steps) == 12 and len(factories) == 1
            assert factories[0][1].span is recorder.steps[6].span
            assert result.query.status == "completed" and result.query.returned_count == 0 and session.live
            assert result.query.network_phases.status == "complete"
            assert all(step.classification is None for step in recorder.steps)
            (capture,) = writer.captures
            assert capture.before_digest == capture.after_digest and capture.refusal is None
            assert capture.started_at <= result.query.checked_at <= capture.completed_at
            assert len(capture.before_digest) == 64
            assert_private(result)

    asyncio.run(run())


def test_query_duration_excludes_support_reads_and_recorder_entry_exit_persistence():
    async def run():
        nanos = [0]

        class ProgressRecorder(Recorder):
            @asynccontextmanager
            async def request(self, method, endpoint, target=None):
                async with super().request(method, endpoint, target) as span:
                    nanos[0] += 1_000_000_000
                    yield span
                    nanos[0] += 2_000_000_000

        def query(*_):
            nanos[0] += 17_900_000
            return {"count": 0}

        async with harness(
            observer=ProgressRecorder(), monotonic_ns=lambda: nanos[0], overrides={"query": query}
        ) as (service, _, _, writer, *_):
            result = await service.run("synthetic-empty-count")
            assert result.query.duration_ms == "17" and nanos[0] > 30_000_000_000
            assert writer.captures[0].refusal is None

    asyncio.run(run())


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"after_lifecycle": {**MARKERS, "lastmodified": 1}}, "observations_changed"),
        ({"after_layer": {**LAYER, "capabilities": "Query,Data"}}, "observations_changed"),
        ({"after_lifecycle": {"error": {"code": 403, "message": PRIVATE}}}, "observation_unavailable"),
        ({"after_lifecycle": {"lifecycleinfos": []}}, "observation_unavailable"),
        ({"after_layer": {**LAYER, "capabilities": "Query,Data,"}}, "observation_unavailable"),
    ],
)
def test_successful_actual_query_survives_changed_or_unavailable_post_observation_but_is_not_eligible(
    change, reason
):
    async def run():
        async with harness(overrides=change) as (service, peer, calls, writer, *_):
            result = await service.run("synthetic-empty-count")
            assert result.query.status == "completed" and result.query.returned_count == 0
            assert writer.captures[0].refusal == reason
            assert len(peer.requests) == 12 and calls[-1] == "after_registration"
            assert_private(result)

    asyncio.run(run())


def test_unrelated_native_fields_and_capability_order_do_not_create_an_observed_boundary():
    async def run():
        changes = {
            "after_layer": {**LAYER, "capabilities": " Map, Data, Query ", "name": PRIVATE + "changed"},
            "after_lifecycle": {
                **MARKERS,
                "private": "changed",
                "lifecycleinfos": [
                    {**event, "user": "changed", "nativeSecret": PRIVATE}
                    for event in MARKERS["lifecycleinfos"]
                ],
            },
        }
        async with harness(overrides=changes) as (service, _, _, writer, *_):
            await service.run("synthetic-empty-count")
            (capture,) = writer.captures
            assert capture.before_digest == capture.after_digest and capture.refusal is None

    asyncio.run(run())


@pytest.mark.parametrize("value", [False, "0", 1, None])
def test_invalid_query_count_is_recorded_as_failed_without_support_http_facts_or_a_retry(value):
    async def run():
        async with harness(overrides={"query": {"count": value}}) as (service, peer, _, writer, recorder, *_):
            result = await service.run("synthetic-empty-count")
            assert result.query.status == "failed" and result.query.returned_count is None
            assert result.query.error_class == recorder.steps[6].classification == ErrorClass.INVALID_RESPONSE
            assert result.query.http_status == 200 and writer.captures[0].refusal == "query_failed"
            assert len(peer.requests) == 12
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage,body",
    [
        ("before_lifecycle", {"lifecycleinfos": []}),
        ("before_layer", {**LAYER, "capabilities": "Query,Data,Data"}),
        ("before_layer", {**LAYER, "id": False}),
        ("before_admin", {"serviceName": "Other", "type": "MapServer"}),
        ("before_registration", {"servers": []}),
        ("exchange", issued(expires=int(NOW * 1000))),
    ],
)
def test_incomplete_initial_evidence_never_dispatches_query_or_stages_an_eligible_capture(stage, body):
    async def run():
        async with harness(overrides={stage: body}) as (service, _, calls, writer, *_):
            with pytest.raises(OperationsError):
                await service.run("synthetic-empty-count")
            assert "query" not in calls and not writer.captures and writer.begun

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage,body",
    [
        ("after_admin", {"serviceName": "Other", "type": "MapServer"}),
        ("after_registration", {"servers": [{**REGISTRATION, "id": "changed-registration"}]}),
        ("after_self", {"id": "changed-org"}),
    ],
)
def test_final_native_source_drift_withholds_actual_query_response_and_staging(stage, body):
    async def run():
        async with harness(overrides={stage: body}) as (service, _, calls, writer, *_):
            with pytest.raises(OperationsError) as caught:
                await service.run("synthetic-empty-count")
            assert caught.value.code == "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED"
            assert calls.count("query") == 1 and not writer.captures

    asyncio.run(run())


@pytest.mark.parametrize("key", [None, False, 7, "", "UPPER", "../service", "unknown"])
def test_invalid_selection_is_native_free(key):
    async def run():
        async with harness() as (service, peer, _, writer, *_):
            with pytest.raises(ConsoleAuthError):
                await service.run(key)
            assert not peer.requests and not writer.begun

    asyncio.run(run())


def test_unsupported_implicit_feature_mapping_is_native_free():
    async def run():
        async with harness(probe=configured(service_kind="FeatureServer")) as (service, peer, _, writer, *_):
            with pytest.raises(OperationsError) as caught:
                await service.run("synthetic-empty-count")
            assert caught.value.code == "SERVICE_LIFECYCLE_UNSUPPORTED_KIND"
            assert not peer.requests and not writer.begun

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["before_admin", "query", "after_layer", "after_registration"])
def test_signout_during_each_native_phase_withholds_result_and_private_stage(stage):
    async def run():
        def end(_, session, __):
            session.sign_out()
            return {"count": 0} if stage == "query" else {"id": "fixture-org"}

        async with harness(overrides={stage: end}) as (service, _, _, writer, *rest):
            with pytest.raises(PortalAuthenticationError):
                await service.run("synthetic-empty-count")
            assert not writer.captures and not rest[-1].locked()

    asyncio.run(run())


def test_mapping_configuration_change_during_post_observation_is_not_a_harmless_metadata_gap():
    async def run():
        def change(_, __, current):
            current[1] = ServiceProbeRegistry(
                [configured(service_kind="FeatureServer", lifecycle_admin_kind="MapServer")], current[0]
            )
            return MARKERS

        async with harness(overrides={"after_lifecycle": change}) as (service, _, calls, writer, *_):
            with pytest.raises(OperationsError) as caught:
                await service.run("synthetic-empty-count")
            assert caught.value.code == "SERVICE_LIFECYCLE_CONFIGURATION_CHANGED"
            assert calls[-1] == "after_lifecycle" and not writer.captures

    asyncio.run(run())


def test_final_query_factory_cannot_borrow_a_different_credential_owner():
    async def run():
        async with harness(final_session=Session()) as (service, _, calls, writer, *_):
            with pytest.raises(OperationsError):
                await service.run("synthetic-empty-count")
            assert "query" not in calls and not writer.captures

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["before_lifecycle", "query", "after_lifecycle"])
def test_caller_cancellation_propagates_with_pending_receipt_and_no_staged_result(stage):
    async def run():
        entered = asyncio.Event()

        async def stall(*_):
            entered.set()
            await asyncio.Event().wait()

        async with harness(overrides={stage: stall}) as (service, _, _, writer, _, _, _, _, gate):
            task = asyncio.create_task(service.run("synthetic-empty-count"))
            await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert writer.begun and not writer.captures and not gate.locked()

    asyncio.run(run())


def test_one_overall_budget_includes_waiting_before_first_native_dispatch(monkeypatch):
    monkeypatch.setattr(CohortQueryProbeService, "DEADLINE_SECONDS", 0.02)

    async def run():
        gate = asyncio.Semaphore(1)
        await gate.acquire()
        try:
            async with harness(gate=gate) as (service, peer, _, writer, *_):
                with pytest.raises(OperationsError) as caught:
                    await service.run("synthetic-empty-count")
                assert caught.value.code == "SERVICE_COHORT_TIMEOUT"
                assert not peer.requests and writer.begun and not writer.captures
        finally:
            gate.release()

    asyncio.run(run())


def test_query_sub_budget_failure_keeps_query_only_classification_and_finishes_post_observations(monkeypatch):
    monkeypatch.setattr(CohortQueryProbeService, "QUERY_TIMEOUT_SECONDS", 0.02)

    async def stall(*_):
        await asyncio.Event().wait()

    async def run():
        async with harness(overrides={"query": stall}) as (service, peer, calls, writer, *_):
            result = await service.run("synthetic-empty-count")
            assert result.query.status == "failed" and result.query.error_class == ErrorClass.NETWORK
            assert result.query.http_status is None and writer.captures[0].refusal == "query_failed"
            assert len(peer.requests) == 12 and calls[-1] == "after_registration"

    asyncio.run(run())


@pytest.mark.parametrize("ticks", [(2, 1), (0, 90_001_000_000)])
def test_invalid_query_monotonic_interval_keeps_real_success_but_refuses_comparison(ticks):
    async def run():
        values = iter(ticks)
        async with harness(monotonic_ns=lambda: next(values)) as (service, _, _, writer, *_):
            result = await service.run("synthetic-empty-count")
            assert result.query.status == "completed" and result.query.duration_ms is None
            assert writer.captures[0].refusal == "clock_changed"

    asyncio.run(run())


def test_storage_begin_precedes_native_and_stage_failure_or_post_stage_signout_withholds_response():
    async def refuse():
        raise OperationsError(503, "OPERATIONS_STORAGE_UNAVAILABLE", "Synthetic private storage refusal.")

    async def run():
        writer = Writer(begin=refuse)
        async with harness(writer=writer) as (service, peer, *_):
            with pytest.raises(OperationsError):
                await service.run("synthetic-empty-count")
            assert not peer.requests and not writer.captures
        writer = Writer(stage=refuse)
        async with harness(writer=writer) as (service, peer, *_):
            with pytest.raises(OperationsError):
                await service.run("synthetic-empty-count")
            assert len(peer.requests) == 12 and len(writer.captures) == 1
        writer = Writer()
        async with harness(writer=writer) as (service, _, _, _, _, session, *_):

            async def end():
                session.sign_out()

            writer._stage = end
            with pytest.raises(PortalAuthenticationError):
                await service.run("synthetic-empty-count")
            assert len(writer.captures) == 1

    asyncio.run(run())


def test_wall_clock_regression_during_native_support_withholds_even_successful_query():
    async def run():
        clock = [WALL]

        def regress(*_):
            clock[0] -= timedelta(microseconds=1)
            return MARKERS

        async with harness(clock=lambda: clock[0], overrides={"after_lifecycle": regress}) as (
            service,
            _,
            _,
            writer,
            *_,
        ):
            with pytest.raises(OperationsError) as caught:
                await service.run("synthetic-empty-count")
            assert caught.value.code == "SERVICE_COHORT_CLOCK_CHANGED" and not writer.captures

    asyncio.run(run())
