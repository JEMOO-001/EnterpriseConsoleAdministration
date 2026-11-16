"""Real private usage/log context with synthetic upstreams and migrated persistence."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import pytest
from sqlalchemy import select

from app.inventory.registry import TargetRegistry
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.models import LogInspection
from app.monitoring.service import MonitoringService
from app.monitoring.storage import CollectionRepository
from app.monitoring.usage.comparison_storage import UsageComparisonRepository
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.operations.traces import RequestRecorder
from app.storage.database import StorageUnavailable
from app.storage.schema import monitoring_collections, traces
from tests.operations_support import PORTAL, browser, console, ok, persisted_text, sign_in, sign_out
from tests.test_monitoring_api import SERVER
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_usage_comparison import RESOURCE, SOURCE, parameters, seed

ENDPOINT = "/api/monitoring/history/log-context"
LOGS = "/server/admin/logs/query"
DATA = "/server/admin/usagereports/private-report-name/data"
PRIVATE = "PRIVATE_LOG_CONTEXT_RAW_MESSAGE_USER_MACHINE_URL_SENTINEL"


def completed_hour():
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)


def native_event(at, *, level="WARNING", code=123, duration=0):
    return {
        "time": int(at.timestamp() * 1000),
        "type": level,
        "source": "private.MapServer",
        "code": code,
        "message": "timeout " + PRIVATE,
        "machine": PRIVATE,
        "requestID": PRIVATE,
        "elapsed": duration,
    }


def serve_logs(peer, start, rows=None):
    rows = [native_event(start + timedelta(minutes=15))] if rows is None else rows
    peer.overrides[LOGS] = lambda _: ok({"logMessages": rows, "hasMore": False})


def contacts(peer, path):
    return [request for request in peer.calls if peer.path(request) == path]


async def saved_logs(app):
    async with app.state.operations.database.transaction() as session:
        return list(
            (
                await session.execute(
                    select(monitoring_collections.c.report).where(monitoring_collections.c.kind == "logs")
                )
            ).scalars()
        )


async def trace_rows(app):
    async with app.state.operations.database.transaction() as session:
        return (await session.execute(select(traces))).all()


def pool_clear(app):
    assert app.state.operations.database._engine.pool.checkedout() == 0


async def arrived(event):
    async with asyncio.timeout(5):
        await event.wait()


def test_current_context_has_native_private_comparison_and_fresh_logs_without_alias_history_join(
    portal, monkeypatch, isolated_operation_storage
):
    async def forbidden_latest(*args, **kwargs):
        raise AssertionError("Old alias-only log collections must never supply current context.")

    async def forbidden_infrastructure(*args, **kwargs):
        raise AssertionError("Host and database source reads are outside this context.")

    monkeypatch.setattr(HostMetricRuntime, "read", forbidden_infrastructure)
    monkeypatch.setattr(DatabaseMetricRuntime, "read", forbidden_infrastructure)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client, browser(app) as other:
            await sign_in(client)
            await sign_in(other, "Alice")
            start = completed_hour()
            serve_logs(portal, start)
            await seed(app.state.operations.database, Actor.of(PORTAL, "alice"), start)
            # Real saved alias-only data intentionally contradicts the fresh native response.
            old = await client.get(
                "/api/logs",
                params={
                    "source": "gis",
                    "from_time": start.isoformat(),
                    "to_time": (start + timedelta(hours=1)).isoformat(),
                },
            )
            assert old.status_code == 200 and old.json()["retained_id"]
            serve_logs(portal, start, [native_event(start + timedelta(minutes=20), code=456)])
            monkeypatch.setattr(CollectionRepository, "latest", forbidden_latest)
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters(start))
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store", (
                response.text
            )
            body = response.json()
            assert body["source_association"] == "unknown"
            comparison = body["comparison"]
            assert comparison["selected"]["value_seconds"] == pytest.approx(2.1)
            assert comparison["baseline"]["sample_count"] == 12 and comparison["continuity"] == "unknown"
            logs = body["logs"]
            assert logs["retained_id"] != old.json()["retained_id"]
            assert datetime.fromisoformat(logs["from_time"]) == start
            assert logs["result"]["complete"] and logs["result"]["scanned"] == 1
            [event] = logs["result"]["logs"]
            assert event["code"] == 456 and event["elapsed_value"] == 0 and event["elapsed_unit"] == "ms"
            assert event["service_ref"] and event["service_ref"] != RESOURCE
            assert all(
                hidden not in response.text
                for hidden in (
                    PRIVATE,
                    SOURCE,
                    "org1",
                    "server1",
                    "private-report-name",
                    "private.MapServer",
                    SERVER.public_url,
                    SERVER.admin_url,
                )
            )
            recent = portal.calls[before:]
            assert recent and all(request.url.host in {"example.test", "gis.example"} for request in recent)
            assert len([request for request in recent if portal.path(request) == LOGS]) == 1
            log_request = contacts(portal, LOGS)[-1]
            assert log_request.headers["X-Esri-Authorization"] == "Bearer separate-server-credential"
            assert "cookie" not in log_request.headers
            params = parse_qs(log_request.url.query.decode())
            assert params["level"] == ["WARNING"] and params["pageSize"] == ["200"]
            assert json.loads(params["filter"][0])["services"] == "*"
            assert int(params["endTime"][0]) == int(start.timestamp() * 1000)
            assert int(params["startTime"][0]) == int((start + timedelta(hours=1)).timestamp() * 1000)
            trace_id = response.headers["x-console-trace-id"]
            assert (await client.get("/api/traces/" + trace_id)).status_code == 200
            assert (await other.get("/api/traces/" + trace_id)).status_code == 404
            assert (await client.get("/api/traces/" + event["request_ref"])).status_code == 404
            # A different current actor can read current native logs, but cannot inherit this baseline.
            foreign = await other.get(ENDPOINT, params=parameters(start))
            assert foreign.status_code == 200
            assert foreign.json()["comparison"]["baseline"]["sample_count"] == 0
            assert all(
                hidden not in persisted_text(isolated_operation_storage)
                for hidden in (PRIVATE, "separate-server-credential")
            )
            pool_clear(app)

    asyncio.run(run())


def test_context_half_open_utc_hour_preserves_boundary_omission_and_native_zero(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            end = start + timedelta(hours=1)
            serve_logs(
                portal,
                start,
                [
                    native_event(start, code=100),
                    native_event(start + timedelta(milliseconds=1), code=101),
                    native_event(end - timedelta(milliseconds=1), code=102),
                    native_event(end, code=103),
                ],
            )
            offset = start.astimezone(datetime.fromisoformat("2026-10-10T00:00:00+03:00").tzinfo)
            response = await client.get(ENDPOINT, params=parameters(offset))
            assert response.status_code == 200, response.text
            body = response.json()
            assert datetime.fromisoformat(body["comparison"]["hour_start"]) == start
            logs = body["logs"]["result"]
            assert logs["scanned"] == 4 and not logs["complete"]
            assert {row["code"] for row in logs["logs"]} == {100, 101, 102}
            assert all(start <= datetime.fromisoformat(row["time"]) < end for row in logs["logs"])
            assert all(row["elapsed_value"] == 0 for row in logs["logs"])
            assert logs["limitations"]
            saved = json.loads((await saved_logs(app))[-1])["report"]["result"]
            assert saved["scanned"] == 4 and {row["code"] for row in saved["logs"]} == {100, 101, 102}

    asyncio.run(run())


@pytest.mark.parametrize("case", ["empty", "bounded", "unavailable"])
def test_empty_partial_and_unavailable_log_reads_cannot_reconstruct_a_missing_hour(portal, case):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            page_calls = []
            if case == "empty":
                serve_logs(portal, start, [])
            elif case == "unavailable":
                portal.overrides[LOGS] = lambda _: ok({"error": {"code": 403}})
            else:

                def page(request):
                    page_calls.append(request)
                    finish = start + timedelta(minutes=60 - 10 * len(page_calls))
                    return ok(
                        {
                            "logMessages": [native_event(finish, code=index) for index in range(200)],
                            "hasMore": True,
                            "endTime": int(finish.timestamp() * 1000),
                        }
                    )

                portal.overrides[LOGS] = page
            response = await client.get(ENDPOINT, params=parameters(start))
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["comparison"]["selected"]["value_seconds"] is None
            assert not body["comparison"]["selected"]["eligible"]
            logs = body["logs"]["result"]
            assert logs["complete"] == (case == "empty")
            if case == "bounded":
                assert len(page_calls) == 3 and logs["scanned"] == 600 and len(logs["logs"]) == 600
                assert any("600" in note for note in logs["limitations"])
            elif case == "unavailable":
                assert any(observation["failure"] for observation in logs["observations"])
            else:
                assert logs["logs"] == [] and logs["scanned"] == 0
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("case", ["anonymous", "extra", "unaligned", "unfinished", "too_old"])
def test_invalid_context_selection_is_refused_before_native_contact(portal, case):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            if case != "anonymous":
                await sign_in(client)
            start = completed_hour()
            params = parameters(start)
            if case == "extra":
                params["url"] = "https://unconfigured.example/" + PRIVATE
            elif case == "unaligned":
                params["hour_start"] = (start + timedelta(minutes=1)).isoformat()
            elif case == "unfinished":
                params["hour_start"] = (
                    datetime.now(UTC).replace(minute=0, second=0, microsecond=0).isoformat()
                )
            elif case == "too_old":
                params["hour_start"] = (start - timedelta(days=91)).isoformat()
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == (403 if case == "anonymous" else 422)
            assert (
                len(portal.calls) == before
                and "comparison" not in response.json()
                and PRIVATE not in response.text
            )

    asyncio.run(run())


@pytest.mark.parametrize("case", ["resource", "report", "registration"])
def test_current_admission_precedes_retained_lookup_and_any_server_log_read(portal, monkeypatch, case):
    async def forbidden(*args, **kwargs):
        raise AssertionError("Retained values must not be read before current admission.")

    monkeypatch.setattr(UsageComparisonRepository, "read", forbidden)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            params = parameters(completed_hour())
            if case == "resource":
                params["resource_ref"] = "resource-" + "f" * 16
            elif case == "report":
                portal.overrides["/server/admin/usagereports"] = lambda _: ok({"error": {"code": 403}})
            else:
                portal.overrides["sharing/rest/portals/org1/servers"] = lambda _: ok({"servers": []})
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == (404 if case == "resource" else 503), response.text
            assert "comparison" not in response.json() and not contacts(portal, LOGS)
            [record] = await trace_rows(app)
            assert record.error_class == ("SOURCE_UNVERIFIED" if case == "registration" else "NOT_VISIBLE")
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("case", ["retarget", "unrelated_policy"])
def test_current_admission_during_actual_shared_gate_wait_records_no_exchange_failure(
    portal, monkeypatch, case
):
    spans = []
    original_request = RequestRecorder.request

    @asynccontextmanager
    async def observed_request(recorder, *args, **kwargs):
        async with original_request(recorder, *args, **kwargs) as span:
            spans.append(span)
            yield span

    monkeypatch.setattr(RequestRecorder, "request", observed_request)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            gate = app.state.connections._request_gate
            permits = gate._value
            for _ in range(permits):
                await gate.acquire()
            waiting = asyncio.Event()
            original = gate.acquire

            async def mark_wait():
                waiting.set()
                return await original()

            gate.acquire = mark_wait
            before = len(portal.calls)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(completed_hour())))
            released = False
            try:
                await arrived(waiting)
                if case == "retarget":
                    replacement = SERVER.model_copy(
                        update={
                            "public_url": "https://replacement.example/server",
                            "admin_url": "https://replacement.example/server/admin",
                        }
                    )
                    app.state.connections._inventory_registry = TargetRegistry([replacement])
                else:

                    def refuse(*args, **kwargs):
                        raise OperationsError(
                            503, "UNRELATED_CONTEXT_REFUSAL", "A different operation refusal occurred."
                        )

                    monkeypatch.setattr(MonitoringService, "confirm_source_configuration", refuse)
                for _ in range(permits):
                    gate.release()
                released = True
                async with asyncio.timeout(5):
                    response = await task
                expected_code = (
                    "LOG_CONTEXT_SOURCE_NOT_VERIFIED" if case == "retarget" else "UNRELATED_CONTEXT_REFUSAL"
                )
                expected_class = "SOURCE_UNVERIFIED" if case == "retarget" else "CONSOLE_INTERNAL"
                assert response.status_code == 503 and response.json()["code"] == expected_code, response.text
                assert len(portal.calls) == before and "comparison" not in response.json()
                [span] = spans
                assert not span.exchange_started and span.http_status is None and span.arcgis_code is None
                detail = await client.get("/api/traces/" + response.headers["x-console-trace-id"])
                assert detail.status_code == 200
                trace = detail.json()
                assert trace["trace"]["status"] == "failed"
                [record] = await trace_rows(app)
                assert record.error_class == expected_class
                [step] = trace["steps"]
                assert step["status"] == "failed" and step["error_class"] == expected_class
                assert step["http_status"] is None and step["arcgis_code"] is None
                pool_clear(app)
            finally:
                if not released:
                    for _ in range(permits):
                        gate.release()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_final_current_resource_disappearance_withholds_context_but_preserves_committed_snapshots(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            original = portal.overrides[LOGS]

            def remove_selected_resource(request):
                response = original(request)
                native_data = portal.overrides[DATA]

                def replaced_data(data_request):
                    body = native_data(data_request).json()
                    for query_rows in body["report"]["report-data"]:
                        for row in query_rows:
                            row["resourceURI"] = "services/replaced.MapServer"
                    return ok(body)

                portal.overrides[DATA] = replaced_data
                portal.overrides["/server/admin/usagereports/private-report-name"] = lambda _: ok(
                    {
                        "reportname": "private-report-name",
                        "since": "LAST_DAY",
                        "aggregationInterval": 30,
                        "queries": [
                            {
                                "resourceURIs": ["services/replaced.MapServer"],
                                "metrics": ["RequestCount", "RequestAvgResponseTime"],
                            }
                        ],
                    }
                )
                return response

            portal.overrides[LOGS] = remove_selected_resource
            response = await client.get(ENDPOINT, params=parameters(start))
            assert response.status_code == 404 and response.json()["code"] == "HISTORY_SERIES_NOT_VISIBLE", (
                response.text
            )
            assert "comparison" not in response.json() and "logs" not in response.json()
            assert len(await saved_logs(app)) == 1
            [record] = await trace_rows(app)
            assert record.error_class == "NOT_VISIBLE"
            pool_clear(app)

    asyncio.run(run())


def test_unrelated_operation_503_keeps_internal_error_class_in_actual_request_trace(portal, monkeypatch):
    async def unrelated(*args, **kwargs):
        raise OperationsError(503, "UNRELATED_CONTEXT_REFUSAL", "A different operation refusal occurred.")

    monkeypatch.setattr(UsageComparisonRepository, "read", unrelated)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params=parameters(completed_hour()))
            assert response.status_code == 503 and response.json()["code"] == "UNRELATED_CONTEXT_REFUSAL"
            [record] = await trace_rows(app)
            assert record.error_class == "CONSOLE_INTERNAL"
            assert not contacts(portal, LOGS)

    asyncio.run(run())


@pytest.mark.parametrize("identity", ["organization", "registration"])
@pytest.mark.parametrize("stage", ["initial_data", "logs", "final_data", "final_registration"])
def test_unchanged_endpoint_urls_cannot_hide_changed_current_registration_cohort(portal, identity, stage):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            initial_data, initial_logs = portal.overrides[DATA], portal.overrides[LOGS]
            data_reads = 0
            registry_reads = 0
            organization_reads = 0

            def change():
                if identity == "organization":
                    portal.overrides["sharing/rest/portals/self"] = lambda _: ok({"id": "org-replaced"})
                    portal.overrides["sharing/rest/portals/org-replaced/servers"] = lambda _: ok(
                        {
                            "servers": [
                                {"id": "server1", "url": SERVER.public_url, "adminUrl": SERVER.admin_url}
                            ]
                        }
                    )
                else:
                    portal.overrides["sharing/rest/portals/org1/servers"] = lambda _: ok(
                        {
                            "servers": [
                                {
                                    "id": "server-replaced",
                                    "url": SERVER.public_url,
                                    "adminUrl": SERVER.admin_url,
                                }
                            ]
                        }
                    )

            def data(request):
                nonlocal data_reads
                data_reads += 1
                response = initial_data(request)
                if stage == "initial_data" and data_reads == 1 or stage == "final_data" and data_reads == 2:
                    change()
                return response

            def logs(request):
                response = initial_logs(request)
                if stage == "logs":
                    change()
                return response

            original_registrations = portal.overrides["sharing/rest/portals/org1/servers"]

            def registrations(request):
                nonlocal registry_reads
                registry_reads += 1
                if stage == "final_registration" and identity == "registration" and registry_reads == 4:
                    change()
                    return portal.overrides["sharing/rest/portals/org1/servers"](request)
                return original_registrations(request)

            original_organization = portal.overrides["sharing/rest/portals/self"]

            def organization(request):
                nonlocal organization_reads
                organization_reads += 1
                if stage == "final_registration" and identity == "organization" and organization_reads == 4:
                    change()
                    return portal.overrides["sharing/rest/portals/self"](request)
                return original_organization(request)

            portal.overrides[DATA] = data
            portal.overrides[LOGS] = logs
            portal.overrides["sharing/rest/portals/org1/servers"] = registrations
            portal.overrides["sharing/rest/portals/self"] = organization
            response = await client.get(ENDPOINT, params=parameters(start))
            assert (
                response.status_code == 503 and response.json()["code"] == "LOG_CONTEXT_SOURCE_NOT_VERIFIED"
            ), response.text
            assert "comparison" not in response.json() and "logs" not in response.json()
            assert len(contacts(portal, LOGS)) == (0 if stage == "initial_data" else 1)
            assert SERVER.public_url not in response.text and "server-replaced" not in response.text
            [record] = await trace_rows(app)
            assert record.error_class == "SOURCE_UNVERIFIED"
            now = datetime.now(UTC)
            projected = await client.get(
                "/api/logs",
                params={
                    "source": "Console",
                    "from_time": (now - timedelta(minutes=1)).isoformat(),
                    "to_time": now.isoformat(),
                    "request_id": record.id,
                },
            )
            assert projected.status_code == 200, projected.text
            [event] = projected.json()["result"]["logs"]
            assert event["pattern"].startswith("console_failed_source_unverified:")
            assert (
                "portal" not in event["message"].casefold() and "physical" not in event["message"].casefold()
            )
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["sign_out", "expiry"])
@pytest.mark.parametrize("phase", ["log_read", "lookup", "log_save"])
def test_actual_session_end_across_context_reads_and_persistence_withholds_combined_payload(
    portal, monkeypatch, ending, phase
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            reached, release = asyncio.Event(), asyncio.Event()
            if phase == "log_read":
                original = portal.overrides[LOGS]

                async def hold(request):
                    reached.set()
                    await release.wait()
                    return original(request)

                portal.overrides[LOGS] = hold
            elif phase == "lookup":
                original = UsageComparisonRepository.read

                async def hold(repository, *args, **kwargs):
                    result = await original(repository, *args, **kwargs)
                    reached.set()
                    await release.wait()
                    return result

                monkeypatch.setattr(UsageComparisonRepository, "read", hold)
            else:
                original = CollectionRepository.save

                async def hold(repository, session, actor, report, **kwargs):
                    result = await original(repository, session, actor, report, **kwargs)
                    if isinstance(report, LogInspection):
                        reached.set()
                        await release.wait()
                    return result

                monkeypatch.setattr(CollectionRepository, "save", hold)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(start)))
            try:
                await arrived(reached)
                if ending == "sign_out":
                    await sign_out(client)
                else:
                    store = app.state.auth_service._store
                    clock = store._clock()
                    store._clock = lambda: clock + store.IDLE_SECONDS + 1
                release.set()
                async with asyncio.timeout(5):
                    response = await task
                assert (
                    response.status_code == 401
                    and "comparison" not in response.json()
                    and "logs" not in response.json()
                )
                assert await saved_logs(app) == []
                pool_clear(app)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["usage_save", "lookup", "log_read", "log_save"])
def test_actual_asgi_cancellation_during_context_reads_and_inserts_rolls_back_and_releases_pool(
    portal, monkeypatch, phase
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            reached = asyncio.Event()
            if phase == "log_read":

                async def hold(request):
                    reached.set()
                    await asyncio.Event().wait()

                portal.overrides[LOGS] = hold
            elif phase == "lookup":
                original = UsageComparisonRepository.read

                async def hold(repository, *args, **kwargs):
                    result = await original(repository, *args, **kwargs)
                    reached.set()
                    await asyncio.Event().wait()
                    return result

                monkeypatch.setattr(UsageComparisonRepository, "read", hold)
            else:
                original = CollectionRepository.save

                async def hold(repository, session, actor, report, **kwargs):
                    result = await original(repository, session, actor, report, **kwargs)
                    if isinstance(report, LogInspection) == (phase == "log_save"):
                        reached.set()
                        await asyncio.Event().wait()
                    return result

                monkeypatch.setattr(CollectionRepository, "save", hold)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(start)))
            try:
                await arrived(reached)
                task.cancel()
                async with asyncio.timeout(5):
                    with pytest.raises(asyncio.CancelledError):
                        await task
                assert await saved_logs(app) == []
                pool_clear(app)
                rows = await trace_rows(app)
                assert len(rows) == 1 and rows[0].status == "interrupted"
                if phase == "usage_save":
                    async with app.state.operations.database.transaction() as session:
                        assert (await session.execute(select(monitoring_collections.c.id))).all() == []
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["lookup", "log_save"])
def test_context_storage_failure_cannot_return_in_memory_combined_evidence(portal, monkeypatch, phase):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            if phase == "lookup":

                async def unavailable(*args, **kwargs):
                    raise StorageUnavailable()

                monkeypatch.setattr(UsageComparisonRepository, "read", unavailable)
            else:
                original = CollectionRepository.save

                async def unavailable(repository, session, actor, report, **kwargs):
                    saved = await original(repository, session, actor, report, **kwargs)
                    if isinstance(report, LogInspection):
                        raise StorageUnavailable()
                    return saved

                monkeypatch.setattr(CollectionRepository, "save", unavailable)
            response = await client.get(ENDPOINT, params=parameters(start))
            assert response.status_code == 503 and response.json()["code"] == "STORAGE_UNAVAILABLE"
            assert "comparison" not in response.json() and "logs" not in response.json()
            assert await saved_logs(app) == []
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["logs", "final_admission"])
def test_one_overall_context_deadline_withholds_payload_and_records_actual_timeout(
    portal, monkeypatch, stage
):
    from app.monitoring.context import UsageLogContextService

    monkeypatch.setattr(UsageLogContextService, "DEADLINE_SECONDS", 1.0)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            if stage == "logs":

                async def stall(request):
                    await asyncio.Event().wait()

                portal.overrides[LOGS] = stall
            else:
                original = portal.overrides["sharing/rest/portals/self"]

                async def stall(request):
                    if contacts(portal, LOGS):
                        await asyncio.Event().wait()
                    return original(request)

                portal.overrides["sharing/rest/portals/self"] = stall
            async with asyncio.timeout(5):
                response = await client.get(ENDPOINT, params=parameters(start))
            assert response.status_code == 504 and response.json()["code"] == "LOG_CONTEXT_TIMEOUT", (
                response.text
            )
            assert "comparison" not in response.json() and "logs" not in response.json()
            rows = await trace_rows(app)
            assert len(rows) == 1 and rows[0].status == "failed" and rows[0].error_class == "TIMEOUT"
            if stage == "logs":
                assert await saved_logs(app) == []
            else:
                assert len(await saved_logs(app)) == 1
            pool_clear(app)

    asyncio.run(run())
