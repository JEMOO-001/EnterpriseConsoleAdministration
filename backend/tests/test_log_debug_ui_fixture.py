"""Opt-in fixture exercises real browser routes and storage against fixed synthetic native peers."""

import asyncio
from urllib.parse import parse_qs

import httpx
import pytest

from app.core.config import Settings
from app.monitoring.logs.log_debug_api_models import LogDebugActionStatus, LogDebugPreviewResponse
from tests import ui_fixture
from tests.fixture_log_debug import (
    DIRECTORY,
    EXPIRES_AT,
    INITIAL_LEVELS,
    LOG_DEBUG_FIXTURE_LABEL,
    ORIGINAL_SERVER_TOKEN,
    ORIGINAL_TOKEN,
    PORTAL,
    RECOVERY_SERVER_TOKEN,
    RECOVERY_TOKEN,
    RECOVERY_USERNAME,
    FixtureLogDebug,
)
from tests.fixture_log_settings import PORTAL_ENDPOINT, PRIVATE_SETTINGS, SERVER_ENDPOINT
from tests.inventory_fixture import SERVER
from tests.operations_support import browser, mutation, persisted_text, table
from tests.test_usage_comparison_ui_fixture import sign_in

ENDPOINT = "/api/monitoring/log-debug"


def fields(source="Portal", token=ORIGINAL_TOKEN, level="FINE"):
    return {
        "f": "json",
        "token": token,
        "logLevel": level,
        "logDir": DIRECTORY,
        "maxLogFileAge": "0",
        **({} if source == "Portal" else {"maxErrorReportsCount": "0"}),
    }


def edits(fixture):
    return [request for request in fixture.requests if request.url.path.endswith("/logs/settings/edit")]


def assert_private(text):
    for value in (
        ORIGINAL_TOKEN,
        ORIGINAL_SERVER_TOKEN,
        RECOVERY_TOKEN,
        RECOVERY_SERVER_TOKEN,
        RECOVERY_USERNAME,
        PRIVATE_SETTINGS,
        SERVER["public_url"],
        SERVER["admin_url"],
        "fixture-password",
        "fixture-org",
        "hosting-site",
    ):
        assert value not in text


async def post(client, path, body):
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    return await client.post(path, json=body, headers=mutation(csrf, ui_fixture.ORIGIN))


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("CONSOLE_FIXTURE_LOG_DEBUG", "true")
    for key in (
        "CONSOLE_FIXTURE_LOG_DEBUG_OUTCOME",
        "CONSOLE_FIXTURE_LOG_CONTEXT",
        "CONSOLE_FIXTURE_USAGE_COMPARISON",
        "CONSOLE_FIXTURE_SERVICE_PROBES",
    ):
        monkeypatch.delenv(key, raising=False)


def test_disabled_fixture_neither_enables_recovery_nor_intercepts_the_existing_reader():
    fixture = FixtureLogDebug(False)
    assert fixture.configuration() == {
        "log_debug_enabled": False,
        "log_debug_recovery_worker_enabled": False,
        "log_debug_grants": [],
        "log_debug_recovery": None,
    }
    for request in (
        httpx.Request("GET", PORTAL_ENDPOINT, params={"f": "json"}),
        httpx.Request("POST", PORTAL_ENDPOINT + "/edit", data=fields()),
    ):
        assert fixture.response(request) is None
    assert fixture.requests == []
    with pytest.raises(ValueError, match="synthetic temporary logging outcome"):
        FixtureLogDebug(True, "invalid")


def test_enabled_configuration_has_exact_owner_grants_and_independent_synthetic_recovery():
    fixture = FixtureLogDebug(True)
    configured = Settings(
        _env_file=None,
        portal_url=PORTAL,
        inventory_targets=[SERVER],
        collector_username="fixture-owner",
        collector_token="backend-fixture-owner",
        collector_token_expires_at=EXPIRES_AT,
        portal_token="synthetic-cli-only",
        **fixture.configuration(),
    )
    assert configured.log_debug_enabled and configured.log_debug_recovery_worker_enabled
    assert "worker_enabled" not in fixture.configuration()
    assert [(grant.username, grant.source) for grant in configured.log_debug_grants] == [
        ("fixture-owner", "Portal"),
        ("fixture-owner", SERVER["key"]),
    ]
    recovery = configured.log_debug_recovery
    assert recovery.username == RECOVERY_USERNAME and recovery.expires_at == EXPIRES_AT
    assert recovery.sources == ("Portal", SERVER["key"])
    assert (
        len(
            {
                recovery.token.get_secret_value(),
                ORIGINAL_TOKEN,
                ORIGINAL_SERVER_TOKEN,
                RECOVERY_SERVER_TOKEN,
                configured.collector_token.get_secret_value(),
                configured.portal_token.get_secret_value(),
            }
        )
        == 6
    )
    assert fixture.label == LOG_DEBUG_FIXTURE_LABEL


@pytest.mark.parametrize(
    "source,endpoint,original,recovery",
    [
        ("Portal", PORTAL_ENDPOINT, ORIGINAL_TOKEN, RECOVERY_TOKEN),
        (SERVER["key"], SERVER_ENDPOINT, ORIGINAL_SERVER_TOKEN, RECOVERY_SERVER_TOKEN),
    ],
)
def test_fixed_native_fields_credentials_and_restore_only_recovery(source, endpoint, original, recovery):
    fixture = FixtureLogDebug(True)

    def read():
        return fixture.response(
            httpx.Request(
                "GET",
                endpoint,
                params={"f": "json"},
                headers={"X-Esri-Authorization": "Bearer " + original},
            )
        ).json()["settings"]

    before = read()
    assert before["logLevel"] == INITIAL_LEVELS[source] and before["maxLogFileAge"] == 0
    assert fixture.response(
        httpx.Request(
            "POST",
            endpoint + "/edit",
            data=fields(source, original),
        )
    ).json() == {"status": "success"}
    assert read() == {**before, "logLevel": "FINE"}
    assert fixture.response(
        httpx.Request(
            "POST",
            endpoint + "/edit",
            data=fields(source, recovery, INITIAL_LEVELS[source]),
        )
    ).json() == {"status": "success"}
    assert read() == before
    for changes, headers, suffix in (
        ({"logDir": "D:/unreviewed"}, {}, ""),
        ({"maxLogFileAge": "1"}, {}, ""),
        ({"extra": "field"}, {}, ""),
        ({"token": "synthetic-fixture-reader"}, {}, ""),
        ({}, {"Cookie": "private=value"}, ""),
        ({}, {"X-Esri-Authorization": "Bearer " + original}, ""),
        ({}, {}, "?f=json"),
        ({}, {}, "#fragment"),
    ):
        result = fixture.response(
            httpx.Request(
                "POST",
                endpoint + "/edit" + suffix,
                data={**fields(source, original), **changes},
                headers=headers,
            )
        )
        assert result.json()["error"]["code"] == 403
        assert read() == before
    assert (
        fixture.response(
            httpx.Request(
                "POST",
                endpoint.replace("fixture.test", "other.test") + "/edit",
                data=fields(source, original),
            )
        )
        is None
    )


def test_recovery_identity_exchange_and_ownership_metadata_have_fixed_distinct_boundaries():
    fixture = FixtureLogDebug(True)
    principal = fixture.response(
        httpx.Request(
            "GET",
            PORTAL + "/sharing/rest/community/self",
            params={"f": "json"},
            headers={"X-Esri-Authorization": "Bearer " + RECOVERY_TOKEN},
        )
    )
    assert principal.json() == {
        "username": RECOVERY_USERNAME,
        "role": "org_admin",
        "disabled": False,
        "orgId": "fixture-org",
    }
    for token, expected in ((ORIGINAL_TOKEN, ORIGINAL_SERVER_TOKEN), (RECOVERY_TOKEN, RECOVERY_SERVER_TOKEN)):
        exchange = {"f": "json", "token": token, "serverUrl": SERVER["public_url"]}
        response = fixture.response(
            httpx.Request(
                "POST",
                PORTAL + "/sharing/rest/generateToken",
                data=exchange,
            )
        )
        assert response.json()["token"] == expected
        response = fixture.response(
            httpx.Request(
                "POST",
                PORTAL + "/sharing/rest/generateToken",
                data={**exchange, "serverUrl": "https://other.test"},
            )
        )
        assert response.json()["error"]["code"] == 403
    owner = SERVER["public_url"] + "/rest/info"
    assert fixture.response(httpx.Request("GET", owner, params={"f": "json"})).json() == {
        "owningSystemUrl": PORTAL
    }
    assert (
        fixture.response(
            httpx.Request(
                "GET",
                owner,
                params={"f": "json"},
                headers={"X-Esri-Authorization": "Bearer " + ORIGINAL_TOKEN},
            )
        ).json()["error"]["code"]
        == 403
    )


@pytest.mark.parametrize("source", ["Portal", SERVER["key"]])
def test_opt_in_actual_fixture_preview_apply_status_and_recheck_preserve_fields_and_trace_privacy(
    enabled,
    isolated_operation_storage,
    source,
):
    app = ui_fixture.app

    async def run():
        async with asyncio.timeout(30), app.router.lifespan_context(app), browser(app) as client:
            await sign_in(client)
            fixture = app.state.log_debug_fixture
            assert fixture.enabled
            response = await post(client, ENDPOINT + "/previews", {"source": source})
            assert response.status_code == 201, response.text
            preview = LogDebugPreviewResponse.model_validate_json(response.content)
            assert preview.source == source and preview.previous_level == INITIAL_LEVELS[source]
            assert preview.max_log_file_age_days == 0 and preview.directory_preserved
            assert preview.max_error_reports_count == (None if source == "Portal" else 0)
            assert preview.window_seconds == 900 and not edits(fixture)
            applied = await post(client, ENDPOINT + "/" + preview.id + "/apply", {})
            assert applied.status_code == 200, applied.text
            action = LogDebugActionStatus.model_validate_json(applied.content)
            assert action.state == "active" and action.current_level == "FINE"
            assert action.original_attempt == "reported" and not action.manual_required
            [edit] = edits(fixture)
            token = ORIGINAL_TOKEN if source == "Portal" else ORIGINAL_SERVER_TOKEN
            assert parse_qs(edit.content.decode()) == {
                key: [value] for key, value in fields(source, token).items()
            }
            fixture.requests.clear()
            saved = await client.get(ENDPOINT + "/" + preview.id)
            assert saved.status_code == 200 and not fixture.requests
            assert "x-console-trace-id" not in saved.headers and saved.headers["cache-control"] == "no-store"
            checked = await post(client, ENDPOINT + "/" + preview.id + "/recheck", {})
            assert checked.status_code == 200 and checked.json()["current_level"] == "FINE", checked.text
            assert checked.json()["original_attempt"] == "reported" and not edits(fixture)
            trace = await client.get("/api/traces/" + applied.headers["x-console-trace-id"])
            assert trace.status_code == 200
            assert_private(response.text + applied.text + saved.text + checked.text + trace.text)
            # UI fixture gate is its own 4-slot semaphore (ui_fixture.py),
            # not the main.py 8-slot shared gate.
            assert app.state.connections._request_gate._value == 4
            assert app.state.operations.database._engine.pool.checkedout() == 0

    asyncio.run(run())
    assert_private(persisted_text(isolated_operation_storage))


def test_enabled_fixture_reader_has_no_logging_grant_or_native_contact(enabled, isolated_operation_storage):
    app = ui_fixture.app

    async def run():
        async with asyncio.timeout(30), app.router.lifespan_context(app), browser(app) as client:
            await sign_in(client, "fixture-reader")
            fixture = app.state.log_debug_fixture
            fixture.requests.clear()
            for source in INITIAL_LEVELS:
                response = await post(client, ENDPOINT + "/previews", {"source": source})
                assert response.status_code == 403, response.text
                assert fixture.requests == []
            assert table(isolated_operation_storage, "SELECT count(*) FROM log_debug_actions") == [(0,)]

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", SERVER["key"]])
def test_timeout_after_native_fine_preserves_unknown_manual_obligation_lock_and_no_replay(
    enabled,
    monkeypatch,
    isolated_operation_storage,
    source,
):
    monkeypatch.setenv("CONSOLE_FIXTURE_LOG_DEBUG_OUTCOME", "timeout")
    app = ui_fixture.app

    async def run():
        async with asyncio.timeout(30), app.router.lifespan_context(app), browser(app) as client:
            await sign_in(client)
            fixture = app.state.log_debug_fixture
            preview = await post(client, ENDPOINT + "/previews", {"source": source})
            assert preview.status_code == 201, preview.text
            action_id = preview.json()["id"]
            applied = await post(client, ENDPOINT + "/" + action_id + "/apply", {})
            assert applied.status_code == 504, applied.text
            assert fixture.native[source]["logLevel"] == "FINE" and len(edits(fixture)) == 1
            fixture.requests.clear()
            saved = await client.get(ENDPOINT + "/" + action_id)
            assert saved.status_code == 200 and fixture.requests == [], saved.text
            assert saved.json()["original_attempt"] == "unknown" and saved.json()["manual_required"]
            assert saved.json()["current_level"] is None
            replay = await post(client, ENDPOINT + "/" + action_id + "/apply", {})
            assert replay.status_code == 409 and replay.json()["code"] == "LOG_DEBUG_PREVIEW_USED"
            assert fixture.requests == []
            checked = await post(client, ENDPOINT + "/" + action_id + "/recheck", {})
            assert checked.status_code == 200, checked.text
            result = checked.json()
            assert result["state"] == "active" and result["current_level"] == "FINE"
            assert result["original_attempt"] == "unknown" and result["manual_required"]
            assert result["evidence_code"] == "fine_confirmed" and not edits(fixture)
            assert table(isolated_operation_storage, "SELECT count(*) FROM log_debug_locks") == [(1,)]
            trace = await client.get("/api/traces/" + applied.headers["x-console-trace-id"])
            assert trace.status_code == 200 and "Do not repeat the native edit" in trace.text
            assert_private(applied.text + saved.text + replay.text + checked.text + trace.text)

    asyncio.run(run())
    assert_private(persisted_text(isolated_operation_storage))


def test_default_off_fixture_retains_read_only_missing_retention_and_never_edits(monkeypatch):
    monkeypatch.delenv("CONSOLE_FIXTURE_LOG_DEBUG", raising=False)
    monkeypatch.delenv("CONSOLE_FIXTURE_LOG_DEBUG_OUTCOME", raising=False)
    app = ui_fixture.app

    async def run():
        async with asyncio.timeout(30), app.router.lifespan_context(app), browser(app) as client:
            await sign_in(client)
            fixture = app.state.log_debug_fixture
            response = await post(client, ENDPOINT + "/previews", {"source": "Portal"})
            assert response.status_code == 403 and response.json()["code"] == "LOG_DEBUG_DISABLED"
            assert fixture.requests == []
            read = await client.get("/api/monitoring/log-settings", params={"source": SERVER["key"]})
            assert read.status_code == 200, read.text
            assert read.json()["log_level"] == {"state": "reported", "value": "WARNING"}
            assert read.json()["max_log_file_age_days"] == {"state": "missing", "value": None}
            assert read.json()["max_error_reports_count"] == {"state": "reported", "value": 0}
            assert fixture.requests == []
            assert app.state.operations.log_debug_recovery.status.state == "disabled"

    asyncio.run(run())
