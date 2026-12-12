"""Private saved logging history through real ASGI, authentication and migrated SQLite."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_baseline import LogDebugBaseline
from app.monitoring.logs.log_debug_identity import LogDebugInspection, LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_store import LogDebugStore
from app.monitoring.logs.logging_change_storage import LoggingChangeStorage
from app.monitoring.sources import ServerAdmissionWitness
from app.operations.records import Actor
from tests.operations_support import (
    COOKIE,
    PASSWORD,
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    route_outbound,
    sign_in,
    sign_out,
    table,
)

ENDPOINT = "/api/monitoring/history/logging-changes"
PRIVATE = "PRIVATE_LOGGING_HISTORY_SENTINEL"
DIRECTORY = "D:/ArcGIS/" + PRIVATE
SESSION = "a" * 64
DISABLED = {
    "worker_enabled": False,
    "log_debug_enabled": False,
    "log_debug_recovery_worker_enabled": False,
    "log_debug_grants": [],
    "log_debug_recovery": None,
}


@pytest.fixture
def portal(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


def completed_hour():
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)


def parameters(hour):
    return {"hour_start": hour.strftime("%Y-%m-%dT%H:00:00Z")}


async def save_events(app, hour, *, actor=None, source="Portal", unknown=False):
    """Use real durable transitions; an intent/outcome is not invented native-change proof."""
    actor = actor or Actor.of(PORTAL, "alice")
    target = TrustedTarget(actor.portal)
    identity = (
        LogDebugSourceSnapshot.for_portal(target, PRIVATE)
        if source == "Portal"
        else LogDebugSourceSnapshot.for_server(
            target,
            ServerAdmissionWitness(
                source,
                PRIVATE,
                PRIVATE + "-registration",
                "https://retired-public.fixture.test/arcgis",
                "https://retired-admin.fixture.test/arcgis/admin",
            ),
        )
    )
    at = hour + timedelta(minutes=8)
    capture = LogDebugInspection(
        LogDebugBaseline.from_native(
            source,
            {"logLevel": "OFF", "logDir": DIRECTORY, "maxLogFileAge": 0, "maxErrorReportsCount": 0},
        ),
        identity,
        at,
    )
    store = LogDebugStore(app.state.operations.database, clock=ManualClock(at))
    preview = await store.create_preview(actor, SESSION, capture, confirm=lambda: None)
    saved = await store.reserve(actor, preview.id, SESSION, capture, confirm=lambda: None)
    if unknown:
        receipt = await store.begin_dispatch(actor, preview.id, SESSION, capture, confirm=lambda: None)
        saved = await store.record_dispatch(receipt, "unknown")
    return saved


def assert_private_read(response):
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "x-console-trace-id" not in response.headers
    for private in (
        PRIVATE,
        DIRECTORY,
        SESSION,
        PASSWORD,
        "retired-public.fixture.test",
        "retired-admin.fixture.test",
        "physical_key",
        "identity_digest",
        "log_dir_digest",
        "session_ref",
        "executor",
        "baseline",
        "synthetic-token-",
    ):
        assert private not in response.text


@pytest.mark.parametrize("source,unknown", [("Portal", False), ("retired-server", True)])
def test_saved_events_need_only_owner_session_not_current_logging_setup_or_native_calls(
    portal, isolated_operation_storage, monkeypatch, source, unknown
):
    async def run():
        async with console(**DISABLED) as app, browser(app) as client:
            hour = completed_hour()
            saved = await save_events(app, hour, source=source, unknown=unknown)
            await sign_in(client)
            record = app.state.auth_service._store.find(client.cookies[COOKIE])
            last_seen = record.last_seen
            monkeypatch.setattr(app.state.auth_service._store, "_clock", lambda: last_seen + 30)
            contacts = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters(hour))
            assert response.status_code == 200, response.text
            body = response.json()
            assert set(body) == {
                "hour_start",
                "hour_end",
                "checked_at",
                "events",
                "truncated",
                "target_association",
                "coverage",
                "interpretation",
            }
            assert body["hour_start"] == parameters(hour)["hour_start"]
            assert body["hour_end"] == parameters(hour + timedelta(hours=1))["hour_start"]
            assert datetime.fromisoformat(body["checked_at"]) >= hour + timedelta(hours=1)
            assert body["target_association"] == body["coverage"] == "not_established"
            assert body["truncated"] is False
            assert {event["stage"] for event in body["events"]} == (
                {"reserved", "dispatching", "unknown"} if unknown else {"reserved"}
            )
            assert len(body["events"]) == (3 if unknown else 1)
            for event in body["events"]:
                assert set(event) == {"id", "action_id", "source", "stage", "recorded_at"}
                assert event["action_id"] == saved.id and event["source"] == source
                assert datetime.fromisoformat(event["recorded_at"]) == saved.created_at
            assert len(body["interpretation"]) == 4
            assert "unknown attempts remain unknown" in " ".join(body["interpretation"])
            assert "Association with a current physical target" in " ".join(body["interpretation"])
            assert record.last_seen == last_seen and len(portal.calls) == contacts
            assert table(isolated_operation_storage, "SELECT count(*) FROM traces") == [(0,)]
            for digest in (
                saved.identity.identity_digest,
                saved.identity.physical_key,
                saved.baseline.log_dir_digest,
            ):
                assert digest not in response.text
            assert_private_read(response)

    asyncio.run(run())


def test_history_is_exact_case_and_tenant_private_and_survives_same_owner_relogin(portal):
    async def run():
        async with console(**DISABLED) as app, browser(app) as client:
            hour = completed_hour()
            own = await save_events(app, hour)
            differently_cased = await save_events(
                app, hour, actor=Actor.of(PORTAL, "Alice"), source="retired-server"
            )
            foreign = await save_events(
                app, hour, actor=Actor.of("https://foreign.fixture.test/portal", "alice")
            )
            for username, expected in (
                ("alice", own),
                ("Alice", differently_cased),
                ("bob", None),
                ("alice", own),
            ):
                await sign_in(client, username)
                contacts = len(portal.calls)
                response = await client.get(ENDPOINT, params=parameters(hour))
                assert response.status_code == 200, response.text
                assert [event["action_id"] for event in response.json()["events"]] == (
                    [expected.id] if expected else []
                )
                assert foreign.id not in response.text and len(portal.calls) == contacts
                assert_private_read(response)
                await sign_out(client)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["before_read", "after_read"])
@pytest.mark.parametrize("ending", ["sign_out", "expiry"])
def test_session_ending_across_storage_await_withholds_saved_events(portal, monkeypatch, phase, ending):
    async def run():
        async with console(**DISABLED) as app, browser(app) as client:
            hour = completed_hour()
            saved = await save_events(app, hour)
            await sign_in(client)
            reached, release = asyncio.Event(), asyncio.Event()
            original = LoggingChangeStorage.read

            async def held(storage, *args, **kwargs):
                if phase == "after_read":
                    result = await original(storage, *args, **kwargs)
                reached.set()
                await release.wait()
                return result if phase == "after_read" else await original(storage, *args, **kwargs)

            monkeypatch.setattr(LoggingChangeStorage, "read", held)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(hour)))
            try:
                async with asyncio.timeout(3):
                    await reached.wait()
                if ending == "sign_out":
                    await sign_out(client)
                else:
                    store = app.state.auth_service._store
                    current = store._clock()
                    monkeypatch.setattr(store, "_clock", lambda: current + store.IDLE_SECONDS + 1)
                contacts = len(portal.calls)
                release.set()
                response = await asyncio.wait_for(task, 3)
                assert response.status_code == 401, response.text
                assert "events" not in response.json() and saved.id not in response.text
                assert len(portal.calls) == contacts
                assert_private_read(response)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("state", ["anonymous", "preauth", "forged", "expired"])
def test_missing_or_expired_session_refuses_before_storage(portal, monkeypatch, state):
    async def run():
        async with (
            console(**DISABLED) as app,
            browser(app, "forged-logging-history-session" if state == "forged" else None) as client,
        ):
            if state == "preauth":
                await client.get("/api/auth/session")
            elif state == "expired":
                await sign_in(client)
                store = app.state.auth_service._store
                record = store.find(client.cookies[COOKIE])
                monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS)

            def forbidden(*args, **kwargs):
                raise AssertionError("An unauthenticated history request reached SQL.")

            contacts = len(portal.calls)
            with monkeypatch.context() as patch:
                patch.setattr(app.state.operations.database, "transaction", forbidden)
                response = await client.get(ENDPOINT, params=parameters(completed_hour()))
            assert response.status_code == (403 if state in ("anonymous", "preauth") else 401)
            assert "events" not in response.json() and len(portal.calls) == contacts
            assert_private_read(response)

    asyncio.run(run())


@pytest.mark.parametrize(
    "invalid", ["missing", "unknown", "duplicate", "url", "naive", "offset", "unaligned", "current", "old"]
)
def test_queries_are_bounded_generic_and_reject_raw_target_overrides_before_sql(portal, monkeypatch, invalid):
    async def run():
        async with console(**DISABLED) as app, browser(app) as client:
            await sign_in(client)
            hour = completed_hour()
            params = parameters(hour)
            private_url = "https://private.invalid/" + PRIVATE + "?credential=" + PRIVATE
            if invalid == "missing":
                params = {}
            elif invalid == "unknown":
                params["source"] = private_url
            elif invalid == "duplicate":
                params = [*params.items(), ("hour_start", private_url)]
            elif invalid == "url":
                params["hour_start"] = private_url
            elif invalid == "naive":
                params["hour_start"] = hour.replace(tzinfo=None).isoformat()
            elif invalid == "offset":
                params["hour_start"] = hour.strftime("%Y-%m-%dT%H:00:00+01:00")
            elif invalid == "unaligned":
                params["hour_start"] = (hour + timedelta(minutes=1)).isoformat()
            else:
                params = parameters(
                    hour + timedelta(hours=1) if invalid == "current" else hour - timedelta(days=91)
                )

            def forbidden(*args, **kwargs):
                raise AssertionError("An invalid history selection reached SQL.")

            contacts = len(portal.calls)
            with monkeypatch.context() as patch:
                patch.setattr(app.state.operations.database, "transaction", forbidden)
                response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT", response.text
            assert set(response.json()) == {"detail", "code"}
            assert "private.invalid" not in response.text and len(portal.calls) == contacts
            assert_private_read(response)

    asyncio.run(run())


def test_initial_storage_retention_boundary_uses_safe_input_error_before_sql(portal, monkeypatch):
    async def run():
        async with console(**DISABLED) as app, browser(app) as client:
            await sign_in(client)
            hour = completed_hour()
            cutoff = hour + timedelta(days=90)
            monkeypatch.setattr("app.api.logging_changes.Clock", lambda: ManualClock(cutoff))
            monkeypatch.setattr(
                "app.monitoring.logs.logging_change_storage.Clock",
                lambda: ManualClock(cutoff + timedelta(microseconds=1)),
            )

            def forbidden(*args, **kwargs):
                raise AssertionError("An expired change hour reached SQL.")

            contacts = len(portal.calls)
            with monkeypatch.context() as patch:
                patch.setattr(app.state.operations.database, "transaction", forbidden)
                response = await client.get(ENDPOINT, params=parameters(hour))
            assert response.status_code == 422, response.text
            assert response.json()["code"] == "INVALID_INPUT"
            assert set(response.json()) == {"detail", "code"}
            assert len(portal.calls) == contacts
            assert_private_read(response)

    asyncio.run(run())
