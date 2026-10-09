"""Configured anonymous Server probes through real sessions, observers and migrated storage."""

import asyncio
import json

import httpx
import pytest
from sqlalchemy import select, update

from app.inventory.registry import InventoryTarget
from app.operations.catalog import ErrorClass, Operation
from app.performance.probe_models import PROBE_LIMITATIONS, SERVER_PROBE_LIMITATIONS
from app.performance.probe_storage import ProbeStorage
from app.performance.repository import PerformanceRepository
from app.performance.server_probes import ServerInformationProbeService
from app.storage.database import StorageUnavailable
from app.storage.schema import performance_probe_results, traces
from tests.operations_support import (
    FakePortal,
    browser,
    console,
    ok,
    route_outbound,
    sign_in,
    sign_out,
)

ENDPOINT = "/api/performance/probes/server-information"
PRIVATE = "private-server-native-body-callback-header-sentinel"
SERVER = InventoryTarget(
    key="gis",
    kind="server",
    label="Configured GIS",
    public_url="https://gis.example/server",
    admin_url="https://gis.example/server/admin",
)
OTHER_SERVER = InventoryTarget(
    key="other-gis",
    kind="server",
    label="Other configured GIS",
    public_url="https://other-gis.example/server",
    admin_url="https://other-gis.example/server/admin",
)
PHASE_PREFIXES = (
    "connection.connect_tcp",
    "connection.start_tls",
    "http11.send_request_headers",
    "http11.send_request_body",
    "http11.receive_response_headers",
    "http11.receive_response_body",
    "http11.response_closed",
)


async def native_information(request):
    callback = request.extensions["trace"]
    for prefix in PHASE_PREFIXES:
        await callback(f"{prefix}.started", {"private": PRIVATE})
        await callback(f"{prefix}.complete", {"private": PRIVATE})
    return ok(
        {
            "currentVersion": "11.4",
            "private": PRIVATE,
            "authInfo": {"tokenServicesUrl": f"https://{PRIVATE}.example/token"},
            "owningSystemUrl": f"https://{PRIVATE}.example/portal",
        }
    )


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()

    def organization(request):
        # Registration admission is recorded, but is outside the final native trace.
        assert "trace" not in request.extensions
        return ok({"id": "org1", "private": PRIVATE})

    def registrations(request):
        assert "trace" not in request.extensions
        return ok(
            {
                "servers": [
                    {"id": f"registered-{target.key}", "url": target.public_url, "adminUrl": target.admin_url}
                    for target in (SERVER, OTHER_SERVER)
                ],
                "private": PRIVATE,
            }
        )

    peer.overrides["sharing/rest/portals/self"] = organization
    peer.overrides["sharing/rest/portals/org1/servers"] = registrations
    peer.overrides["/server/rest/info"] = native_information
    peer.overrides["sharing/rest"] = native_information
    route_outbound(monkeypatch, peer)
    return peer


def server_calls(peer):
    return [request for request in peer.calls if request.url.host in ("gis.example", "other-gis.example")]


async def payload_rows(app):
    async with app.state.operations.database.transaction() as session:
        return (await session.execute(select(performance_probe_results))).all()


def assert_safe(payload):
    text = json.dumps(payload)
    assert all(
        value not in text
        for value in (PRIVATE, SERVER.public_url, SERVER.admin_url, "tokenServicesUrl", "owningSystemUrl")
    )


def test_actual_anonymous_configured_information_read_records_only_final_native_phases_and_reopens_privately(
    peer,
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"source": "gis"})
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            immediate = response.json()
            assert immediate["kind"] == "server-information" and immediate["source_key"] == "gis"
            assert immediate["label"] == "Configured Server information"
            assert immediate["status"] == "completed" and immediate["error_class"] is None
            assert immediate["http_status"] == 200 and immediate["arcgis_code"] is None
            assert immediate["limitations"] == list(SERVER_PROBE_LIMITATIONS)
            assert immediate["network_phases"]["status"] == "complete"
            assert len(immediate["network_phases"]["phases"]) == 7
            assert len(immediate["network_phases"]["native_event_names"]) == 14
            attempted = peer.calls[before:]
            assert [request.url.path for request in attempted] == [
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
                "/server/rest/info",
            ]
            [target] = server_calls(peer)
            assert target.method == "GET" and dict(target.url.params) == {"f": "json"}
            assert target.headers.get("cookie", "") == ""
            assert "authorization" not in target.headers and "x-esri-authorization" not in target.headers
            assert target.content == b"" and "generateToken" not in str(target.url)
            assert all("generateToken" not in str(request.url) for request in attempted)
            identifier = response.headers["x-console-trace-id"]
            diagnosis = await client.get(f"/api/performance/{identifier}")
            assert diagnosis.status_code == 200 and diagnosis.json()["probe"] == immediate
            assert diagnosis.json()["operation"] == Operation.PERFORMANCE_SERVER_INFORMATION
            assert len(diagnosis.json()["steps"]) == 3 and diagnosis.json()["status"] == "succeeded"
            assert diagnosis.json()["baseline"]["sample_count"] == 0
            assert_safe(immediate)
            assert_safe(diagnosis.json())
            [row] = await payload_rows(app)
            assert row.trace_id == identifier and json.loads(row.payload) == immediate
            assert PRIVATE not in row.payload and SERVER.public_url not in row.payload
        async with (
            console(inventory_targets=[SERVER]) as reopened,
            browser(reopened) as alice,
            browser(reopened) as bob,
        ):
            await sign_in(alice)
            await sign_in(bob, username="bob")
            before = len(peer.calls)
            retained = await alice.get(f"/api/performance/{identifier}")
            assert retained.status_code == 200 and retained.json()["probe"] == immediate
            foreign = await bob.get(f"/api/performance/{identifier}")
            assert foreign.status_code == 404 and foreign.json()["code"] == "NOT_FOUND"
            assert "network_phases" not in foreign.text and len(peer.calls) == before
            assert len(await payload_rows(reopened)) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "status,body,classification,arcgis_code",
    [
        (403, {"private": PRIVATE}, ErrorClass.PERMISSION, None),
        (503, {"private": PRIVATE}, ErrorClass.SERVER_ERROR, None),
        (302, {"private": PRIVATE}, ErrorClass.HTTP_RESPONSE, None),
        (200, {"error": {"code": 403, "message": PRIVATE}}, ErrorClass.NOT_VISIBLE, 403),
        (200, {"error": {"code": 498, "message": PRIVATE}}, ErrorClass.NOT_VISIBLE, 498),
        (200, {"currentVersion": None, "private": PRIVATE}, ErrorClass.INVALID_RESPONSE, None),
    ],
)
def test_failed_target_read_retains_actual_complete_native_phases_without_rejecting_portal_session(
    peer, status, body, classification, arcgis_code
):
    original = peer.overrides["/server/rest/info"]

    async def failed(request):
        await original(request)
        return httpx.Response(status, json=body, headers={"Location": f"https://{PRIVATE}.example/redirect"})

    peer.overrides["/server/rest/info"] = failed

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"source": "gis"})
            assert response.status_code == 200
            result = response.json()
            assert result["status"] == "failed" and result["error_class"] == classification
            assert result["http_status"] == status and result["arcgis_code"] == arcgis_code
            assert result["network_phases"]["status"] == "complete"
            assert "transport_failed" not in result["network_phases"]["issues"]
            identifier = response.headers["x-console-trace-id"]
            diagnosis = (await client.get(f"/api/performance/{identifier}")).json()
            # The Console completed its read and durable recording of the failed target result.
            assert diagnosis["probe"] == result and diagnosis["status"] == "succeeded"
            assert diagnosis["steps"][-1]["error_class"] == classification
            assert len(server_calls(peer)) == 1
            assert (await client.get("/api/auth/session")).json()["state"] == "authenticated"
            assert_safe(diagnosis)
            [row] = await payload_rows(app)
            assert json.loads(row.payload) == result

    asyncio.run(run())


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"source": "Portal"},
        {"source": "../gis"},
        {"source": "https://private.example"},
        {"source": "g" * 49},
        {"source": "unknown"},
        {"source": "gis", "url": PRIVATE},
        {"source": "gis", "token": PRIVATE},
        {"source": "gis", "query": PRIVATE},
    ],
)
def test_extra_malformed_or_unconfigured_selections_have_no_outbound_contact_or_payload(peer, params):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 422 and PRIVATE not in response.text
            assert response.json()["code"] == "INVALID_INPUT"
            assert "kind" not in response.json() and "network_phases" not in response.text
            assert len(peer.calls) == before and await payload_rows(app) == []

    asyncio.run(run())


def test_anonymous_requests_cannot_start_current_registration_or_server_contact(peer):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            response = await client.get(ENDPOINT, params={"source": "gis"})
            assert response.status_code == 403 and peer.calls == [] and await payload_rows(app) == []

    asyncio.run(run())


@pytest.mark.parametrize("case", ["absent", "admin_mismatch", "public_mismatch", "duplicate", "error"])
def test_current_registration_refusal_never_sends_server_request_or_retains_target_dto(peer, case):
    row = {"id": "registered-gis", "url": SERVER.public_url, "adminUrl": SERVER.admin_url}
    body = {"servers": [row]}
    if case == "absent":
        body = {"servers": []}
    elif case == "admin_mismatch":
        body = {"servers": [{**row, "adminUrl": "https://wrong.example/server/admin"}]}
    elif case == "public_mismatch":
        body = {"servers": [{**row, "url": "https://wrong.example/server"}]}
    elif case == "duplicate":
        body = {"servers": [row, row]}
    else:
        body = {"error": {"code": 403, "message": PRIVATE}}
    peer.overrides["sharing/rest/portals/org1/servers"] = lambda request: ok(body)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"source": "gis"})
            assert response.status_code == 503 and response.json()["code"] == "SERVER_SOURCE_NOT_VERIFIED"
            retained = (await client.get(f"/api/traces/{response.headers['x-console-trace-id']}")).json()
            assert retained["trace"]["status"] == "failed"
            assert "source admission could not be verified" in retained["trace"]["summary"]
            assert any("required access/capabilities" in note for note in retained["notes"])
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.error_class == ErrorClass.SOURCE_UNVERIFIED
            if case == "duplicate":
                assert all(step["status"] == "ok" for step in retained["steps"])
            assert "network_phases" not in response.text and "source_key" not in response.text
            assert server_calls(peer) == [] and await payload_rows(app) == []
            assert_safe(response.json())

    asyncio.run(run())


def test_whole_probe_admission_budget_refuses_without_native_server_facts(peer, monkeypatch):
    assert ServerInformationProbeService.PROBE_TIMEOUT_SECONDS == 10
    monkeypatch.setattr(ServerInformationProbeService, "PROBE_TIMEOUT_SECONDS", 0.02)

    async def stalled(request):
        await asyncio.Event().wait()

    peer.overrides["sharing/rest/portals/org1/servers"] = stalled

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"source": "gis"})
            assert response.status_code == 503 and response.json()["code"] == "SERVER_PROBE_ADMISSION_TIMEOUT"
            assert "network_phases" not in response.text and "http_status" not in response.json()
            assert server_calls(peer) == [] and await payload_rows(app) == []
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.status == "failed" and trace.error_class == ErrorClass.TIMEOUT

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["registration", "target"])
@pytest.mark.parametrize("ending", ["sign_out", "idle_expiry"])
def test_actual_session_ending_during_registration_or_target_withholds_private_evidence(peer, stage, ending):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            reached, release = asyncio.Event(), asyncio.Event()
            path = "sharing/rest/portals/org1/servers" if stage == "registration" else "/server/rest/info"
            original = peer.overrides[path]

            async def held(request):
                reached.set()
                await release.wait()
                result = original(request)
                return await result if asyncio.iscoroutine(result) else result

            peer.overrides[path] = held
            task = asyncio.create_task(client.get(ENDPOINT, params={"source": "gis"}))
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
                assert len(server_calls(peer)) == (0 if stage == "registration" else 1)
                assert await payload_rows(app) == []
                assert app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["target", "persist"])
def test_asgi_cancellation_after_target_admission_releases_storage_and_never_retains_probe(
    peer, monkeypatch, stage
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            reached = asyncio.Event()
            if stage == "target":

                async def stalled(request):
                    reached.set()
                    await asyncio.Event().wait()

                peer.overrides["/server/rest/info"] = stalled
            else:
                original = ProbeStorage.write

                async def held(repository, *args, **kwargs):
                    await original(repository, *args, **kwargs)
                    reached.set()
                    await asyncio.Event().wait()

                monkeypatch.setattr(ProbeStorage, "write", held)
            task = asyncio.create_task(client.get(ENDPOINT, params={"source": "gis"}))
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
                    trace.operation == Operation.PERFORMANCE_SERVER_INFORMATION
                    and trace.status == "interrupted"
                )

    asyncio.run(run())


def test_required_storage_outage_withholds_successful_target_result_without_fabricating_transport_failure(
    peer, monkeypatch
):
    async def unavailable(*args, **kwargs):
        raise StorageUnavailable()

    monkeypatch.setattr(ProbeStorage, "write", unavailable)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"source": "gis"})
            assert response.status_code == 503 and response.json()["code"] == "STORAGE_UNAVAILABLE"
            assert "network_phases" not in response.text and await payload_rows(app) == []
            assert len(server_calls(peer)) == 1
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.status == "failed" and trace.error_class == ErrorClass.STORAGE
                assert trace.step_count == 3 and trace.failed_steps == 0

    asyncio.run(run())


def test_server_aliases_and_prior_successes_never_authorize_an_operation_baseline_query(peer, monkeypatch):
    original = PerformanceRepository.baseline
    baseline_operations = []

    async def tracked(repository, session, actor, selected, cutoff):
        baseline_operations.append(selected.operation)
        assert selected.operation != Operation.PERFORMANCE_SERVER_INFORMATION
        return await original(repository, session, actor, selected, cutoff)

    monkeypatch.setattr(PerformanceRepository, "baseline", tracked)

    async def run():
        async with console(inventory_targets=[SERVER, OTHER_SERVER]) as app, browser(app) as client:
            await sign_in(client)
            for source in ("gis", "other-gis", "gis", "other-gis", "gis", "other-gis"):
                response = await client.get(ENDPOINT, params={"source": source})
                assert response.status_code == 200 and response.json()["source_key"] == source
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
            portal_response = await client.get("/api/performance/probes/portal-information")
            assert portal_response.status_code == 200 and portal_response.json()["source_key"] is None
            diagnosis = await client.get(f"/api/performance/{portal_response.headers['x-console-trace-id']}")
            assert diagnosis.status_code == 200 and baseline_operations == [Operation.PERFORMANCE_INFORMATION]

    asyncio.run(run())


@pytest.mark.parametrize("kind", ["portal-information", "server-information"])
def test_legacy_portal_payload_without_source_key_remains_compatible_but_server_payload_requires_it(
    peer, kind
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(
                ENDPOINT if kind == "server-information" else "/api/performance/probes/portal-information",
                params={"source": "gis"} if kind == "server-information" else None,
            )
            assert response.status_code == 200
            identifier = response.headers["x-console-trace-id"]
            payload = response.json()
            payload.pop("source_key")
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(performance_probe_results)
                    .where(performance_probe_results.c.trace_id == identifier)
                    .values(payload=json.dumps(payload))
                )
            diagnosis = await client.get(f"/api/performance/{identifier}")
            assert diagnosis.status_code == 200
            probe = diagnosis.json()["probe"]
            if kind == "portal-information":
                assert probe is not None and probe["source_key"] is None
                assert probe["limitations"] == list(PROBE_LIMITATIONS)
            else:
                assert probe is None

    asyncio.run(run())
