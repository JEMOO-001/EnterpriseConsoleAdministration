"""Fixed service empty-count probes through real sessions and private migrated storage."""

import asyncio
import json
import time
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import select, update

from app.inventory.registry import InventoryTarget
from app.operations.catalog import ErrorClass, Operation, classify_operation
from app.operations.policy import OperationsError
from app.performance.probe_models import SERVICE_PROBE_LIMITATIONS
from app.performance.probe_storage import ProbeStorage
from app.performance.repository import PerformanceRepository
from app.performance.service_query_probes import ServiceQueryProbeService
from app.storage.database import StorageUnavailable
from app.storage.schema import performance_probe_results, traces
from tests.operations_support import (
    FakePortal,
    browser,
    console,
    ok,
    persisted_text,
    route_outbound,
    sign_in,
    sign_out,
)

ENDPOINT = "/api/performance/probes/service-empty-count"
CATALOG = "/api/performance/service-probes"
PRIVATE = "private-service-native-response-sentinel"


def test_source_admission_classification_does_not_relabel_unrelated_policy_errors():
    for code in ("UNRELATED", "JOB_LIMIT", "SERVER_PROBE_ADMISSION_TIMEOUT_SUFFIX"):
        assert classify_operation(OperationsError(503, code, "Safe refusal.")) == ErrorClass.CONSOLE_INTERNAL


SERVER_TOKEN = "synthetic-private-exchanged-server-token"
SERVER = InventoryTarget(
    key="gis",
    kind="server",
    label="Configured GIS",
    public_url="https://gis.example/server",
    admin_url="https://gis.example/server/admin",
)
FEATURE = {
    "key": "roads-count",
    "source": "gis",
    "label": "Configured roads empty count",
    "service_path": ("Synthetic", "PrivateRoads"),
    "service_kind": "FeatureServer",
    "layer_id": 0,
}
MAP = {**FEATURE, "key": "map-count", "label": "Configured map empty count", "service_kind": "MapServer"}
METADATA = "/server/rest/services/Synthetic/PrivateRoads/FeatureServer/0"
MAP_METADATA = "/server/rest/services/Synthetic/PrivateRoads/MapServer/0"
QUERY = f"{METADATA}/query"
PHASE_PREFIXES = (
    "connection.connect_tcp",
    "connection.start_tls",
    "http11.send_request_headers",
    "http11.send_request_body",
    "http11.receive_response_headers",
    "http11.receive_response_body",
    "http11.response_closed",
)


async def native_count(request):
    callback = request.extensions["trace"]
    for prefix in PHASE_PREFIXES:
        await callback(f"{prefix}.started", {"private": PRIVATE})
        await callback(f"{prefix}.complete", {"private": PRIVATE})
    return ok({"count": 0, "private": PRIVATE})


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()

    def organization(request):
        assert "trace" not in request.extensions
        return ok({"id": "org1", "private": PRIVATE})

    def registrations(request):
        assert "trace" not in request.extensions
        return ok(
            {"servers": [{"id": "registered-gis", "url": SERVER.public_url, "adminUrl": SERVER.admin_url}]}
        )

    def exchange(request):
        form = parse_qs(request.content.decode())
        if "serverUrl" not in form:
            return peer.default(request)
        assert "trace" not in request.extensions
        assert form["serverUrl"] == [SERVER.public_url]
        return ok({"token": SERVER_TOKEN, "expires": int((time.time() + 3600) * 1000), "ssl": True})

    def metadata(request):
        assert "trace" not in request.extensions
        return ok({"id": 0, "type": "Feature Layer", "capabilities": "Query,Data", "name": PRIVATE})

    peer.overrides["sharing/rest/portals/self"] = organization
    peer.overrides["sharing/rest/portals/org1/servers"] = registrations
    peer.overrides["sharing/rest/generateToken"] = exchange
    peer.overrides[METADATA] = metadata
    peer.overrides[MAP_METADATA] = metadata
    peer.overrides[QUERY] = native_count
    peer.overrides[f"{MAP_METADATA}/query"] = native_count
    peer.overrides["/server/rest/info"] = lambda request: ok({"currentVersion": "11.4"})
    peer.overrides["sharing/rest"] = lambda request: ok({"currentVersion": "11.4"})
    route_outbound(monkeypatch, peer)
    return peer


def query_calls(peer):
    return [request for request in peer.calls if request.url.path.endswith("/query")]


async def payload_rows(app):
    async with app.state.operations.database.transaction() as session:
        return (await session.execute(select(performance_probe_results))).all()


def assert_safe(payload):
    text = json.dumps(payload)
    assert all(
        value not in text
        for value in (
            PRIVATE,
            SERVER_TOKEN,
            "synthetic-token-alice",
            SERVER.public_url,
            SERVER.admin_url,
            "PrivateRoads",
        )
    )


def test_catalog_is_signed_in_local_configuration_only_without_upstream_contact_or_trace(peer):
    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE, MAP]) as app,
            browser(app) as client,
        ):
            anonymous = await client.get(CATALOG)
            assert anonymous.status_code == 403 and peer.calls == []
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(CATALOG)
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            assert response.json() == [
                {"key": probe["key"], "label": probe["label"], "source_key": "gis"}
                for probe in (FEATURE, MAP)
            ]
            assert_safe(response.json())
            assert len(peer.calls) == before and await payload_rows(app) == []
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(traces))).all() == []

    asyncio.run(run())


def test_catalog_read_does_not_extend_actual_session_idle_expiry(peer):
    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            before = len(peer.calls)
            store = app.state.auth_service._store
            clock = store._clock()
            store._clock = lambda: clock + store.IDLE_SECONDS - 1
            assert (await client.get(CATALOG)).status_code == 200
            store._clock = lambda: clock + store.IDLE_SECONDS + 1
            expired = await client.get(CATALOG)
            assert expired.status_code == 401 and "roads-count" not in expired.text
            assert len(peer.calls) == before and await payload_rows(app) == []

    asyncio.run(run())


@pytest.mark.parametrize("probe,metadata_path", [(FEATURE, METADATA), (MAP, MAP_METADATA)])
def test_current_registration_exchange_and_exact_layer_precede_only_the_fixed_native_count_query(
    peer, probe, metadata_path
):
    async def run():
        async with console(inventory_targets=[SERVER], service_probes=[probe]) as app, browser(app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"probe": probe["key"]})
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            result = response.json()
            assert result["kind"] == "service-empty-count" and result["service_key"] == probe["key"]
            assert result["source_key"] == "gis" and result["label"] == "Configured service empty-count query"
            assert result["status"] == "completed" and result["returned_count"] == 0
            assert result["http_status"] == 200 and result["error_class"] is None
            assert result["limitations"] == list(SERVICE_PROBE_LIMITATIONS)
            assert result["network_phases"]["status"] == "complete"
            assert len(result["network_phases"]["native_event_names"]) == 14
            assert len(result["network_phases"]["phases"]) == 7
            attempted = peer.calls[before:]
            assert [request.url.path for request in attempted] == [
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
                "/portal/sharing/rest/generateToken",
                metadata_path,
                f"{metadata_path}/query",
            ]
            exchange = attempted[2]
            assert exchange.method == "POST" and "password" not in parse_qs(exchange.content.decode())
            assert SERVER_TOKEN not in exchange.content.decode()
            for request in attempted[-2:]:
                assert request.headers.get("x-esri-authorization") == f"Bearer {SERVER_TOKEN}"
                assert request.headers.get("cookie", "") == "" and "authorization" not in request.headers
                assert "token" not in request.url.params and request.content == b""
            [query] = query_calls(peer)
            assert query.method == "GET" and dict(query.url.params) == {
                "f": "json",
                "where": "1=0",
                "returnCountOnly": "true",
                "returnGeometry": "false",
            }
            identifier = response.headers["x-console-trace-id"]
            diagnosis = await client.get(f"/api/performance/{identifier}")
            assert diagnosis.status_code == 200 and diagnosis.json()["probe"] == result
            assert diagnosis.json()["operation"] == Operation.PERFORMANCE_SERVICE_EMPTY_COUNT
            assert diagnosis.json()["status"] == "succeeded" and len(diagnosis.json()["steps"]) == 5
            assert_safe(result)
            assert_safe(diagnosis.json())
            [stored] = await payload_rows(app)
            assert json.loads(stored.payload) == result and PRIVATE not in stored.payload
            persisted = persisted_text(Path(app.state.operations.database._engine.url.database))
            assert all(
                value not in persisted
                for value in (PRIVATE, SERVER_TOKEN, "synthetic-token-alice", "PrivateRoads")
            )
        async with (
            console(inventory_targets=[SERVER], service_probes=[probe]) as reopened,
            browser(reopened) as alice,
            browser(reopened) as bob,
        ):
            await sign_in(alice)
            await sign_in(bob, username="bob")
            before = len(peer.calls)
            retained = await alice.get(f"/api/performance/{identifier}")
            assert retained.status_code == 200 and retained.json()["probe"] == result
            foreign = await bob.get(f"/api/performance/{identifier}")
            assert foreign.status_code == 404 and foreign.json()["code"] == "NOT_FOUND"
            assert "network_phases" not in foreign.text and len(peer.calls) == before
            assert len(await payload_rows(reopened)) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"probe": "Roads"},
        {"probe": "../roads"},
        {"probe": f"https://{PRIVATE}.example"},
        {"probe": "p" * 49},
        {"probe": "unknown"},
        {"probe": "roads-count", "source": PRIVATE},
        {"probe": "roads-count", "url": PRIVATE},
        {"probe": "roads-count", "token": PRIVATE},
        {"probe": "roads-count", "where": PRIVATE},
        {"probe": "roads-count", "query": PRIVATE},
        [("probe", "roads-count"), ("probe", "map-count")],
    ],
)
def test_only_one_configured_alias_is_accepted_without_user_queries_or_outbound_contact(peer, params):
    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert PRIVATE not in response.text and "network_phases" not in response.text
            assert len(peer.calls) == before and await payload_rows(app) == []

    asyncio.run(run())


def test_anonymous_alias_selection_cannot_start_registration_or_service_contact(peer):
    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            response = await client.get(ENDPOINT, params={"probe": "roads-count"})
            assert response.status_code == 403 and peer.calls == [] and await payload_rows(app) == []

    asyncio.run(run())


@pytest.mark.parametrize("case", ["registration", "exchange", "id", "type", "capability", "metadata_error"])
def test_current_service_admission_refusal_withholds_target_facts_and_never_sends_query(peer, case):
    if case == "registration":
        peer.overrides["sharing/rest/portals/org1/servers"] = lambda request: ok({"servers": []})
    elif case == "exchange":
        original = peer.overrides["sharing/rest/generateToken"]
        peer.overrides["sharing/rest/generateToken"] = lambda request: (
            ok({"token": SERVER_TOKEN, "expires": 1, "ssl": True})
            if "serverUrl" in parse_qs(request.content.decode())
            else original(request)
        )
    else:
        body = {"id": 0, "type": "Feature Layer", "capabilities": "Query", "private": PRIVATE}
        if case == "id":
            body["id"] = 1
        elif case == "type":
            body["type"] = "Raster Layer"
        elif case == "capability":
            body["capabilities"] = "QueryRelatedRecords"
        else:
            body = {"error": {"code": 498, "message": PRIVATE}}
        peer.overrides[METADATA] = lambda request: ok(body)

    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": "roads-count"})
            assert response.status_code == 503 and response.json()["code"] == "SERVICE_PROBE_NOT_VERIFIED"
            retained = (await client.get(f"/api/traces/{response.headers['x-console-trace-id']}")).json()
            assert retained["trace"]["status"] == "failed"
            assert "source admission could not be verified" in retained["trace"]["summary"]
            assert any("required access/capabilities" in note for note in retained["notes"])
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.error_class == ErrorClass.SOURCE_UNVERIFIED
            assert_safe(retained)
            assert "network_phases" not in response.text and "returned_count" not in response.text
            assert query_calls(peer) == [] and await payload_rows(app) == []
            assert_safe(response.json())
            assert (await client.get("/api/auth/session")).json()["state"] == "authenticated"

    asyncio.run(run())


def test_mapserver_feature_layer_without_current_data_capability_cannot_be_queried(peer):
    peer.overrides[MAP_METADATA] = lambda request: ok(
        {"id": 0, "type": "Feature Layer", "capabilities": "Query"}
    )

    async def run():
        async with console(inventory_targets=[SERVER], service_probes=[MAP]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": "map-count"})
            assert response.status_code == 503 and response.json()["code"] == "SERVICE_PROBE_NOT_VERIFIED"
            assert query_calls(peer) == [] and await payload_rows(app) == []

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["registration", "exchange"])
def test_rejected_portal_token_during_admission_ends_the_portal_session_and_never_queries_service(
    peer, stage
):
    if stage == "registration":
        peer.overrides["sharing/rest/portals/org1/servers"] = lambda request: ok(
            {"error": {"code": 498, "message": PRIVATE}}
        )
    else:
        original = peer.overrides["sharing/rest/generateToken"]
        peer.overrides["sharing/rest/generateToken"] = lambda request: (
            ok({"error": {"code": 498, "message": PRIVATE}})
            if "serverUrl" in parse_qs(request.content.decode())
            else original(request)
        )

    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": "roads-count"})
            assert response.status_code == 401 and "network_phases" not in response.text
            assert query_calls(peer) == [] and await payload_rows(app) == []
            assert (await client.get("/api/auth/session")).json()["state"] == "expired"
            assert_safe(response.json())

    asyncio.run(run())


@pytest.mark.parametrize(
    "status,body,classification,arcgis_code",
    [
        (403, {"private": PRIVATE}, ErrorClass.PERMISSION, None),
        (503, {"private": PRIVATE}, ErrorClass.SERVER_ERROR, None),
        (302, {"private": PRIVATE}, ErrorClass.HTTP_RESPONSE, None),
        (200, {"error": {"code": 498, "message": PRIVATE}}, ErrorClass.NOT_VISIBLE, 498),
        (200, {"count": 1, "private": PRIVATE}, ErrorClass.INVALID_RESPONSE, None),
        (200, {"count": True, "private": PRIVATE}, ErrorClass.INVALID_RESPONSE, None),
    ],
)
def test_failed_final_query_retains_native_facts_but_never_returns_a_nonzero_count_or_ends_portal_session(
    peer, status, body, classification, arcgis_code
):
    async def failed(request):
        await native_count(request)
        return httpx.Response(status, json=body, headers={"Location": f"https://{PRIVATE}.example/redirect"})

    peer.overrides[QUERY] = failed

    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": "roads-count"})
            assert response.status_code == 200
            result = response.json()
            assert result["status"] == "failed" and result["error_class"] == classification
            assert result["http_status"] == status and result["arcgis_code"] == arcgis_code
            assert result["returned_count"] is None and result["network_phases"]["status"] == "complete"
            assert "transport_failed" not in result["network_phases"]["issues"]
            identifier = response.headers["x-console-trace-id"]
            diagnosis = (await client.get(f"/api/performance/{identifier}")).json()
            assert diagnosis["probe"] == result and diagnosis["status"] == "succeeded"
            assert diagnosis["steps"][-1]["error_class"] == classification
            assert len(query_calls(peer)) == 1
            assert (await client.get("/api/auth/session")).json()["state"] == "authenticated"
            assert_safe(diagnosis)
            [stored] = await payload_rows(app)
            assert json.loads(stored.payload) == result

    asyncio.run(run())


def test_whole_admission_budget_during_metadata_has_no_final_native_facts_and_retains_timeout(
    peer, monkeypatch
):
    assert ServiceQueryProbeService.PROBE_TIMEOUT_SECONDS == 10
    monkeypatch.setattr(ServiceQueryProbeService, "PROBE_TIMEOUT_SECONDS", 0.02)

    async def stalled(request):
        await asyncio.Event().wait()

    peer.overrides[METADATA] = stalled

    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": "roads-count"})
            assert (
                response.status_code == 503 and response.json()["code"] == "SERVICE_PROBE_ADMISSION_TIMEOUT"
            )
            assert "network_phases" not in response.text and "returned_count" not in response.text
            assert query_calls(peer) == [] and await payload_rows(app) == []
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.status == "failed" and trace.error_class == ErrorClass.TIMEOUT

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage,ending",
    [("metadata", "sign_out"), ("query", "sign_out"), ("persist", "sign_out"), ("query", "idle_expiry")],
)
def test_actual_session_ending_withholds_service_payload_even_during_durable_write(
    peer, monkeypatch, stage, ending
):
    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            reached, release = asyncio.Event(), asyncio.Event()
            if stage == "persist":
                original_write = ProbeStorage.write

                async def held_write(repository, *args, **kwargs):
                    await original_write(repository, *args, **kwargs)
                    reached.set()
                    await release.wait()

                monkeypatch.setattr(ProbeStorage, "write", held_write)
            else:
                path = METADATA if stage == "metadata" else QUERY
                original = peer.overrides[path]

                async def held(request):
                    reached.set()
                    await release.wait()
                    result = original(request)
                    return await result if asyncio.iscoroutine(result) else result

                peer.overrides[path] = held
            task = asyncio.create_task(client.get(ENDPOINT, params={"probe": "roads-count"}))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    if ending == "sign_out":
                        await sign_out(client)
                    else:
                        store = app.state.auth_service._store
                        clock = store._clock()
                        store._clock = lambda: clock + store.IDLE_SECONDS + 1
                    release.set()
                    response = await task
                assert response.status_code == 401 and "network_phases" not in response.text
                assert len(query_calls(peer)) == (0 if stage == "metadata" else 1)
                assert await payload_rows(app) == []
                assert app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["query", "persist"])
def test_asgi_cancellation_during_query_or_persistence_rolls_back_private_payload_and_releases_connection(
    peer, monkeypatch, stage
):
    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            reached = asyncio.Event()
            if stage == "query":

                async def stalled(request):
                    reached.set()
                    await asyncio.Event().wait()

                peer.overrides[QUERY] = stalled
            else:
                original = ProbeStorage.write

                async def held(repository, *args, **kwargs):
                    await original(repository, *args, **kwargs)
                    reached.set()
                    await asyncio.Event().wait()

                monkeypatch.setattr(ProbeStorage, "write", held)
            task = asyncio.create_task(client.get(ENDPOINT, params={"probe": "roads-count"}))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                assert await payload_rows(app) == []
                assert app.state.operations.database._engine.pool.checkedout() == 0
                async with app.state.operations.database.transaction() as session:
                    [trace] = (await session.execute(select(traces))).all()
                    assert (
                        trace.operation == Operation.PERFORMANCE_SERVICE_EMPTY_COUNT
                        and trace.status == "interrupted"
                    )
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_required_storage_failure_withholds_completed_count_without_claiming_transport_failure(
    peer, monkeypatch
):
    async def unavailable(*args, **kwargs):
        raise StorageUnavailable()

    monkeypatch.setattr(ProbeStorage, "write", unavailable)

    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": "roads-count"})
            assert response.status_code == 503 and response.json()["code"] == "STORAGE_UNAVAILABLE"
            assert "network_phases" not in response.text and await payload_rows(app) == []
            assert len(query_calls(peer)) == 1
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.status == "failed" and trace.error_class == ErrorClass.STORAGE
                assert trace.step_count == 5 and trace.failed_steps == 0

    asyncio.run(run())


def test_configured_service_aliases_never_authorize_unproven_physical_operation_baseline(peer, monkeypatch):
    original = PerformanceRepository.baseline
    baseline_operations = []

    async def tracked(repository, session, actor, selected, cutoff):
        baseline_operations.append(selected.operation)
        assert selected.operation != Operation.PERFORMANCE_SERVICE_EMPTY_COUNT
        return await original(repository, session, actor, selected, cutoff)

    monkeypatch.setattr(PerformanceRepository, "baseline", tracked)
    alias = {
        **FEATURE,
        "key": "roads-alias",
        "label": "Other configured alias",
        "service_path": ("Synthetic", "OtherRoads"),
    }
    other_metadata = "/server/rest/services/Synthetic/OtherRoads/FeatureServer/0"
    peer.overrides[other_metadata] = peer.overrides[METADATA]
    peer.overrides[f"{other_metadata}/query"] = native_count

    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE, alias]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            for key in ("roads-count", "roads-alias", "roads-count", "roads-alias", "roads-count"):
                response = await client.get(ENDPOINT, params={"probe": key})
                assert response.status_code == 200 and response.json()["service_key"] == key
                diagnosis = await client.get(f"/api/performance/{response.headers['x-console-trace-id']}")
                baseline = diagnosis.json()["baseline"]
                assert baseline["availability"] == "insufficient_history" and baseline["candidate_count"] == 0
                assert (
                    baseline["sample_count"] == 0
                    and baseline["median_ms"] is None
                    and baseline["p95_ms"] is None
                )
                assert "physical-target cohort" in " ".join(diagnosis.json()["limitations"])
            assert baseline_operations == []
            portal = await client.get("/api/performance/probes/portal-information")
            diagnosis = await client.get(f"/api/performance/{portal.headers['x-console-trace-id']}")
            assert diagnosis.status_code == 200 and baseline_operations == [Operation.PERFORMANCE_INFORMATION]

    asyncio.run(run())


@pytest.mark.parametrize("kind", ["portal-information", "server-information", "service-empty-count"])
def test_old_portal_and_server_json_without_new_service_fields_reloads_but_service_json_requires_them(
    peer, kind
):
    async def run():
        async with (
            console(inventory_targets=[SERVER], service_probes=[FEATURE]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            if kind == "service-empty-count":
                path, params = ENDPOINT, {"probe": "roads-count"}
            elif kind == "server-information":
                path, params = "/api/performance/probes/server-information", {"source": "gis"}
            else:
                path, params = "/api/performance/probes/portal-information", None
            response = await client.get(path, params=params)
            assert response.status_code == 200
            identifier = response.headers["x-console-trace-id"]
            stored = response.json()
            stored.pop("service_key")
            stored.pop("returned_count")
            if kind == "portal-information":
                stored.pop("source_key")
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(performance_probe_results)
                    .where(performance_probe_results.c.trace_id == identifier)
                    .values(payload=json.dumps(stored))
                )
            diagnosis = await client.get(f"/api/performance/{identifier}")
            assert diagnosis.status_code == 200
            probe = diagnosis.json()["probe"]
            if kind == "service-empty-count":
                assert probe is None
            else:
                assert probe is not None and probe["service_key"] is None and probe["returned_count"] is None
                assert probe["source_key"] == ("gis" if kind == "server-information" else None)

    asyncio.run(run())
