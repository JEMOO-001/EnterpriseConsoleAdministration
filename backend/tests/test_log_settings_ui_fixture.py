"""Actual fixture route delegates settings reads to the native admission/session boundary."""

import asyncio

import pytest

from app.inventory.registry import TargetRegistry
from tests import ui_fixture
from tests.fixture_log_settings import (
    LOG_SETTINGS_FIXTURE_LABEL,
    PORTAL_ENDPOINT,
    PRIVATE_SETTINGS,
    SERVER_ENDPOINT,
)
from tests.inventory_fixture import SERVER
from tests.operations_support import browser, persisted_text, table
from tests.test_usage_comparison_ui_fixture import sign_in

ENDPOINT = "/api/monitoring/log-settings"


@pytest.fixture
def captured(monkeypatch):
    for key in (
        "CONSOLE_FIXTURE_LOG_CONTEXT",
        "CONSOLE_FIXTURE_USAGE_COMPARISON",
        "CONSOLE_FIXTURE_SERVICE_PROBES",
    ):
        monkeypatch.delenv(key, raising=False)
    calls = []
    original = ui_fixture.handler

    def record(request):
        calls.append(request)
        return original(request)

    monkeypatch.setattr(ui_fixture, "handler", record)
    return calls


def assert_private(payload):
    for hidden in (
        PRIVATE_SETTINGS,
        "fixture-org",
        "hosting-site",
        SERVER["public_url"],
        SERVER["admin_url"],
        "synthetic-server-fixture",
        "synthetic-fixture-owner",
        "synthetic-fixture-reader",
        "fixture-password",
    ):
        assert hidden not in payload


def assert_released(app):
    # UI fixture gate is its own 4-slot semaphore (ui_fixture.py),
    # not the main.py 8-slot shared gate.
    assert app.state.connections._request_gate._value == 4
    assert app.state.operations.database._engine.pool.checkedout() == 0


def test_manual_settings_preview_uses_real_fixed_scoped_reads_zero_off_missing_and_private_owned_traces(
    captured, isolated_operation_storage
):
    app = ui_fixture.app

    async def run():
        async with (
            asyncio.timeout(30),
            app.router.lifespan_context(app),
            browser(app) as owner,
            browser(app) as reader,
        ):
            await sign_in(owner)
            await sign_in(reader, "fixture-reader")
            for source, native_endpoint, steps in (
                ("Portal", PORTAL_ENDPOINT, 3),
                (SERVER["key"], SERVER_ENDPOINT, 6),
            ):
                captured.clear()
                response = await owner.get(ENDPOINT, params={"source": source})
                assert response.status_code == 200 and response.headers["cache-control"] == "no-store", (
                    response.text
                )
                body = response.json()
                assert body["source"] == source and body["outcome"] == "read" and body["checked_at"]
                assert body["limitations"][0] == LOG_SETTINGS_FIXTURE_LABEL
                if source == "Portal":
                    assert body["log_level"] == {"state": "reported", "value": "OFF"}
                    assert body["max_log_file_age_days"] == {"state": "reported", "value": 0}
                    assert body["max_error_reports_count"] == {"state": "not_applicable", "value": None}
                else:
                    assert body["log_level"] == {"state": "reported", "value": "WARNING"}
                    assert body["max_log_file_age_days"] == {"state": "missing", "value": None}
                    assert body["max_error_reports_count"] == {"state": "reported", "value": 0}
                assert all(row["health"] == "unknown" for row in body["observations"])
                assert len(captured) == steps
                [request] = [
                    call
                    for call in captured
                    if str(call.url.copy_with(query=None, fragment=None)) == native_endpoint
                ]
                assert request.method == "GET" and list(request.url.params.multi_items()) == [("f", "json")]
                credential = "synthetic-fixture-owner" if source == "Portal" else "synthetic-server-fixture"
                assert request.headers.get("X-Esri-Authorization") == "Bearer " + credential
                assert not request.headers.get("cookie")
                assert captured[-1].url.path.endswith("/self" if source == "Portal" else "/servers")
                assert sum(call.method == "POST" for call in captured) == (0 if source == "Portal" else 1)
                assert all(call.url.host in {"fixture.test", "admin.fixture.test"} for call in captured)
                trace_id = response.headers["x-console-trace-id"]
                trace = await owner.get("/api/traces/" + trace_id)
                assert trace.status_code == 200
                assert trace.json()["trace"]["operation"] == "monitoring.log_settings"
                assert trace.json()["trace"]["step_count"] == steps
                assert (await reader.get("/api/traces/" + trace_id)).status_code == 404
                assert_private(response.text + trace.text)
                assert_released(app)
            assert table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections")[0][0] == 0
            assert app.state.performance_probe_fixture.requests == ()
            assert_private(persisted_text(isolated_operation_storage))

    asyncio.run(run())


def test_settings_preview_source_refusal_precedes_any_mock_contact_or_local_log_read(captured):
    app = ui_fixture.app

    async def run():
        async with asyncio.timeout(30), app.router.lifespan_context(app), browser(app) as client:
            captured.clear()
            assert (await client.get(ENDPOINT, params={"source": "Portal"})).status_code == 403
            assert captured == []
            await sign_in(client)
            for params in (
                {"source": "Console"},
                {"source": "IIS:" + "a" * 40},
                {"source": "unconfigured"},
                {"source": "Portal", "logLevel": PRIVATE_SETTINGS},
                [("source", "Portal"), ("source", SERVER["key"])],
            ):
                captured.clear()
                response = await client.get(ENDPOINT, params=params)
                assert response.status_code == 422, response.text
                assert captured == [] and "log_level" not in response.json()
                assert_private(response.text)
            assert_released(app)

    asyncio.run(run())


def test_settings_preview_native_refusal_is_unknown_for_reader_and_cannot_inherit_owner_values(captured):
    app = ui_fixture.app

    async def run():
        async with (
            asyncio.timeout(30),
            app.router.lifespan_context(app),
            browser(app) as owner,
            browser(app) as reader,
        ):
            await sign_in(owner)
            await sign_in(reader, "fixture-reader")
            owner_response = await owner.get(ENDPOINT, params={"source": "Portal"})
            assert owner_response.status_code == 200 and owner_response.json()["log_level"]["value"] == "OFF"
            captured.clear()
            response = await reader.get(ENDPOINT, params={"source": "Portal"})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["outcome"] == "unavailable" and body["limitations"][0] == LOG_SETTINGS_FIXTURE_LABEL
            assert body["log_level"] == {"state": "missing", "value": None}
            assert body["max_log_file_age_days"] == {"state": "missing", "value": None}
            assert any(
                row["availability"] == "unavailable" and row["arcgis_code"] == 403
                for row in body["observations"]
            )
            assert all(row["health"] == "unknown" for row in body["observations"])
            assert len(captured) == 3 and captured[-1].url.path.endswith("/self")
            assert (await reader.get("/api/auth/session")).json()["state"] == "authenticated"
            trace = await reader.get("/api/traces/" + response.headers["x-console-trace-id"])
            assert trace.status_code == 200
            detail = trace.json()
            assert detail["trace"]["status"] == "succeeded"
            assert "1 failed" in detail["trace"]["summary"]
            [failed] = [step for step in detail["steps"] if step["status"] == "failed"]
            assert failed["endpoint"] == "portaladmin/logs/settings" and failed["arcgis_code"] == 403
            assert (
                await owner.get("/api/traces/" + response.headers["x-console-trace-id"])
            ).status_code == 404
            assert_private(response.text + trace.text)
            assert_released(app)

    asyncio.run(run())


def test_settings_preview_changed_current_configuration_withholds_native_result(captured, monkeypatch):
    app = ui_fixture.app
    original = ui_fixture.handler

    def replace_source(request):
        response = original(request)
        if str(request.url.copy_with(query=None, fragment=None)) == SERVER_ENDPOINT:
            app.state.connections._inventory_registry = TargetRegistry([])
        return response

    monkeypatch.setattr(ui_fixture, "handler", replace_source)

    async def run():
        async with asyncio.timeout(30), app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            captured.clear()
            response = await owner.get(ENDPOINT, params={"source": SERVER["key"]})
            assert (
                response.status_code == 503 and response.json()["code"] == "LOG_SETTINGS_SOURCE_NOT_VERIFIED"
            ), response.text
            assert "log_level" not in response.json() and len(captured) == 4
            trace = await owner.get("/api/traces/" + response.headers["x-console-trace-id"])
            assert trace.status_code == 200 and trace.json()["trace"]["status"] == "failed"
            assert_private(response.text + trace.text)
            assert_released(app)

    asyncio.run(run())


def test_settings_preview_result_outliving_original_signed_in_session_is_withheld(captured, monkeypatch):
    app = ui_fixture.app
    original = ui_fixture.handler

    def expire_owner(request):
        response = original(request)
        if str(request.url.copy_with(query=None, fragment=None)) == PORTAL_ENDPOINT:
            store = app.state.auth_service._store
            now = store._clock()
            store._clock = lambda: now + store.IDLE_SECONDS + 1
        return response

    monkeypatch.setattr(ui_fixture, "handler", expire_owner)

    async def run():
        async with asyncio.timeout(30), app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            response = await owner.get(ENDPOINT, params={"source": "Portal"})
            assert response.status_code == 401 and "log_level" not in response.json(), response.text
            assert_private(response.text)
            assert_released(app)

    asyncio.run(run())
