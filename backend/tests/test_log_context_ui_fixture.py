"""Opt-in local context preview preserves actual admission, private history and readers."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from tests import fixture_usage_comparison, ui_fixture
from tests.fixture_log_context import LOG_CONTEXT_FIXTURE_LABEL
from tests.fixture_performance_probes import FixturePerformanceProbes
from tests.fixture_service_probes import SOURCE_KEY
from tests.fixture_usage_comparison import COMPARISON_REPORT_NAME, COMPARISON_RESOURCE, completed_hour_start
from tests.inventory_fixture import SERVER
from tests.operations_support import browser, persisted_text, table
from tests.test_usage_comparison_ui_fixture import selection, sign_in

ENDPOINT = "/api/monitoring/history/log-context"


@pytest.fixture
def enabled(monkeypatch):
    start = completed_hour_start()
    monkeypatch.setattr(fixture_usage_comparison, "completed_hour_start", lambda now=None: start)
    monkeypatch.setenv("CONSOLE_FIXTURE_LOG_CONTEXT", "true")
    monkeypatch.delenv("CONSOLE_FIXTURE_USAGE_COMPARISON", raising=False)
    calls = []
    original = ui_fixture.handler

    def record(request):
        calls.append(request)
        return original(request)

    monkeypatch.setattr(ui_fixture, "handler", record)
    return start, calls


def assert_private(payload: str) -> None:
    for hidden in (
        "fixture-org",
        "hosting-site",
        SERVER["public_url"],
        SERVER["admin_url"],
        COMPARISON_REPORT_NAME,
        COMPARISON_RESOURCE,
        "synthetic-context-private-machine",
        "synthetic-context-private-request",
        "private-original-payload",
        "synthetic-server-fixture",
        "synthetic-fixture-owner",
        "synthetic-fixture-reader",
        "fixture-password",
    ):
        assert hidden not in payload


def test_context_preview_uses_real_scoped_reads_and_owner_private_storage_and_console_trace(
    enabled, isolated_operation_storage
):
    start, calls = enabled
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as reader:
            # The context opt-in alone seeds the existing comparison namespace.
            assert table(isolated_operation_storage, "SELECT count(*) FROM usage_history_series")[0][0] > 0
            calls.clear()
            assert (await owner.get(ENDPOINT, params=selection(start))).status_code == 403
            assert calls == []
            await sign_in(owner)
            await sign_in(reader, "fixture-reader")
            calls.clear()
            before = datetime.now(UTC)
            response = await owner.get(ENDPOINT, params=selection(start))
            assert response.status_code == 200, response.text
            assert response.headers["cache-control"] == "no-store"
            body = response.json()
            assert body["source_association"] == "unknown"
            comparison, logs = body["comparison"], body["logs"]
            assert comparison["selected"]["value_seconds"] == pytest.approx(2.1)
            assert comparison["baseline"]["sample_count"] == 10
            assert comparison["baseline"]["median_seconds"] == pytest.approx(0.48)
            assert comparison["continuity"] == "unknown"
            assert LOG_CONTEXT_FIXTURE_LABEL in logs["scope"]
            assert datetime.fromisoformat(logs["from_time"]) == start
            assert datetime.fromisoformat(logs["to_time"]) == start + timedelta(hours=1)
            assert logs["retained_id"]
            result = logs["result"]
            observed = result["observations"][-1]
            assert observed["availability"] == "observed", (
                observed["failure"],
                observed["http_status"],
                observed["arcgis_code"],
            )
            assert result["target"] == SERVER["key"] and not result["complete"]
            assert result["scanned"] == 3 and [row["code"] for row in result["logs"]] == [7202, 7201]
            assert [row["elapsed_value"] for row in result["logs"]] == [250.0, 0.0]
            assert all(row["elapsed_unit"] == "ms" and row["service_ref"] for row in result["logs"])
            assert sum(pattern["count"] for pattern in logs["patterns"]) == 2
            assert any("half-open" in limit for limit in result["limitations"])
            assert len(calls) == 18
            assert all(call.url.host in {"fixture.test", "admin.fixture.test"} for call in calls)
            server_reads = [call for call in calls if call.url.host == "admin.fixture.test"]
            assert len(server_reads) == 7
            assert all(
                call.headers.get("X-Esri-Authorization") == "Bearer synthetic-server-fixture"
                and not call.headers.get("cookie")
                and "token" not in call.url.params
                for call in server_reads
            )
            [native_logs] = [call for call in server_reads if call.url.path.endswith("/logs/query")]
            params = parse_qs(native_logs.url.query.decode())
            assert params["level"] == ["WARNING"] and params["pageSize"] == ["200"]
            assert json.loads(params["filter"][0]) == {"machines": "*", "services": "*"}
            assert int(params["endTime"][0]) == int(start.timestamp() * 1000)
            assert int(params["startTime"][0]) == int((start + timedelta(hours=1)).timestamp() * 1000)
            assert app.state.performance_probe_fixture.requests == ()
            assert_private(response.text)
            trace_id = response.headers["x-console-trace-id"]
            detail = await owner.get(f"/api/traces/{trace_id}")
            assert detail.status_code == 200 and detail.json()["trace"]["step_count"] == 18
            assert (await reader.get(f"/api/traces/{trace_id}")).status_code == 404
            retained = await owner.get(
                "/api/monitoring/latest", params={"source": SERVER["key"], "kind": "logs"}
            )
            assert retained.status_code == 200 and retained.json()["id"] == logs["retained_id"]
            assert retained.json()["report"]["result"] == logs["result"]
            foreign_retained = await reader.get(
                "/api/monitoring/latest", params={"source": SERVER["key"], "kind": "logs"}
            )
            # A non-administrator no longer reaches monitoring at all (see app.auth.access).
            assert foreign_retained.status_code == 403 and foreign_retained.json()["code"] == "NOT_PERMITTED"
            # A native Server request hash is not a Console trace identifier.
            assert (await owner.get(f"/api/traces/{result['logs'][0]['request_ref']}")).status_code == 404
            calls.clear()
            console = await owner.get(
                "/api/logs",
                params={
                    "source": "Console",
                    "level": "INFO",
                    "from_time": before.isoformat(),
                    "to_time": datetime.now(UTC).isoformat(),
                    "request_id": trace_id,
                },
            )
            assert console.status_code == 200, console.text
            [event] = console.json()["result"]["logs"]
            assert event["request_ref"] == f"trace-{trace_id}" and event["target"] == "Console"
            assert calls == []
            private = await reader.get(ENDPOINT, params=selection(start))
            assert private.status_code == 200, private.text
            assert private.json()["comparison"]["comparison_availability"] == "insufficient_history"
            assert private.json()["comparison"]["baseline"]["sample_count"] == 0
            assert private.json()["logs"]["result"]["scanned"] == 3
            assert_private(private.text)

    asyncio.run(run())
    stored = persisted_text(isolated_operation_storage)
    assert LOG_CONTEXT_FIXTURE_LABEL in stored
    assert_private(stored)


def test_context_fixture_distinguishes_missing_retained_hour_and_genuine_empty_fresh_logs(enabled):
    start, _ = enabled
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            unknown = await owner.get(ENDPOINT, params=selection(start - timedelta(weeks=3)))
            assert unknown.status_code == 200, unknown.text
            body = unknown.json()
            assert body["comparison"]["comparison_availability"] == "selected_hour_unavailable"
            assert body["comparison"]["baseline"]["sample_count"] == 8
            assert body["comparison"]["selected"]["value_seconds"] is None
            observed = body["logs"]["result"]["observations"][-1]
            assert observed["availability"] == "observed", (
                observed["failure"],
                observed["http_status"],
                observed["arcgis_code"],
            )
            assert body["logs"]["result"]["complete"] and body["logs"]["result"]["scanned"] == 1
            assert [event["code"] for event in body["logs"]["result"]["logs"]] == [7210]
            empty = await owner.get(ENDPOINT, params=selection(start - timedelta(days=1)))
            assert empty.status_code == 200, empty.text
            fresh = empty.json()["logs"]
            assert fresh["result"]["complete"] and fresh["result"]["scanned"] == 0
            assert fresh["result"]["logs"] == fresh["patterns"] == []
            assert fresh["result"]["observations"][-1]["availability"] == "observed"
            assert fresh["retained_id"] and empty.json()["source_association"] == "unknown"
            assert app.state.performance_probe_fixture.requests == ()

    asyncio.run(run())


def test_fixture_wrapper_preserves_current_private_witness_and_withholds_changed_registration(
    enabled, monkeypatch
):
    start, calls = enabled
    app = ui_fixture.app
    original = ui_fixture.inventory_response

    def changed_after_logs(request, username):
        response = original(request, username)
        if request.url.path.endswith("/portals/fixture-org/servers") and any(
            call.url.path.endswith("/logs/query") for call in calls
        ):
            body = response.json()
            body["servers"][0]["id"] = "synthetic-replaced-registration"
            return httpx.Response(200, json=body)
        return response

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            calls.clear()
            monkeypatch.setattr(ui_fixture, "inventory_response", changed_after_logs)
            response = await owner.get(ENDPOINT, params=selection(start))
            assert (
                response.status_code == 503 and response.json()["code"] == "LOG_CONTEXT_SOURCE_NOT_VERIFIED"
            )
            assert "comparison" not in response.json() and "logs" not in response.json()
            assert "synthetic-replaced-registration" not in response.text
            assert len([call for call in calls if call.url.path.endswith("/logs/query")]) == 1
            assert app.state.performance_probe_fixture.requests == ()

    asyncio.run(run())


def test_context_fixture_opt_in_preserves_service_preview_source_boundaries(enabled, monkeypatch):
    start, calls = enabled
    monkeypatch.setenv("CONSOLE_FIXTURE_SERVICE_PROBES", "true")
    monkeypatch.setattr(FixturePerformanceProbes, "PROBE_SECONDS", 0.02)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            sources = (await owner.get("/api/monitoring/sources")).json()
            [probe] = [source for source in sources if source["key"] == SOURCE_KEY]
            assert not probe["logs"] and not probe["usage_reports"] and not probe["live_tail"]
            assert any(source["key"] == SERVER["key"] for source in sources)
            response = await owner.get(ENDPOINT, params=selection(start))
            assert response.status_code == 200, response.text
            calls.clear()
            unconfigured = await owner.get(ENDPOINT, params=selection(start, source=SOURCE_KEY))
            assert unconfigured.status_code == 503
            assert unconfigured.json()["code"] == "LOG_CONTEXT_SOURCE_NOT_VERIFIED"
            assert calls == []
            assert app.state.performance_probe_fixture.requests == ()
            assert app.state.service_probe_fixture.requests == ()

    asyncio.run(run())


def test_context_fixture_is_off_by_default_without_seeding_or_replacing_legacy_logs(
    monkeypatch, isolated_operation_storage
):
    monkeypatch.delenv("CONSOLE_FIXTURE_LOG_CONTEXT", raising=False)
    monkeypatch.delenv("CONSOLE_FIXTURE_USAGE_COMPARISON", raising=False)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            assert table(isolated_operation_storage, "SELECT count(*) FROM usage_history_series") == [(0,)]
            assert table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections") == [(0,)]
            await sign_in(owner)
            legacy = await owner.get(
                "/api/logs",
                params={
                    "source": SERVER["key"],
                    "from_time": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                    "to_time": datetime.now(UTC).isoformat(),
                },
            )
            assert legacy.status_code == 200 and legacy.json()["result"]["scanned"] == 3
            assert [row["code"] for row in legacy.json()["result"]["logs"]] == [1100, 1101, 1102]
            assert LOG_CONTEXT_FIXTURE_LABEL not in legacy.text
            context = await owner.get(ENDPOINT, params=selection(completed_hour_start()))
            assert context.status_code == 200, context.text
            assert context.json()["comparison"]["baseline"]["sample_count"] == 0
            assert LOG_CONTEXT_FIXTURE_LABEL not in context.text
            assert app.state.performance_probe_fixture.requests == ()

    asyncio.run(run())
