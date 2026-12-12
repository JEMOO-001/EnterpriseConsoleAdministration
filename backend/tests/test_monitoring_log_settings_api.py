"""Actual protected settings route, scoped transport, private traces and cancellation."""

import asyncio
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

import pytest
from sqlalchemy import func, select

from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.monitoring.storage import CollectionRepository
from app.operations.policy import OperationsError
from app.operations.traces import RequestRecorder
from app.storage.schema import monitoring_collections, traces
from tests.operations_support import browser, console, ok, persisted_text, sign_in, sign_out
from tests.test_monitoring_api import SERVER
from tests.test_monitoring_api import portal as portal

ENDPOINT = "/api/monitoring/log-settings"
PORTAL_SETTINGS = "portaladmin/logs/settings"
SERVER_SETTINGS = "/server/admin/logs/settings"
PRIVATE = "PRIVATE_LOG_SETTINGS_NATIVE_DIRECTORY_SUBJECT_SENTINEL"


def settings_body():
    return {
        "settings": {
            "logLevel": "OFF",
            "maxLogFileAge": 0,
            "maxErrorReportsCount": 0,
            "logDir": "D:/" + PRIVATE,
            "machine": PRIVATE,
            "secret": PRIVATE,
        },
        "raw": PRIVATE,
    }


def serve_settings(peer):
    peer.overrides[PORTAL_SETTINGS] = peer.overrides[SERVER_SETTINGS] = lambda _: ok(settings_body())


def pool_clear(app):
    assert app.state.operations.database._engine.pool.checkedout() == 0


async def arrived(event):
    async with asyncio.timeout(5):
        await event.wait()


@pytest.mark.parametrize("source,steps", [("Portal", 3), ("gis", 6)])
def test_actual_current_settings_are_transient_native_private_and_owned_trace_evidence(
    portal, monkeypatch, isolated_operation_storage, source, steps
):
    async def no_history(*args, **kwargs):
        raise AssertionError("Current settings do not access retained log history.")

    monkeypatch.setattr(CollectionRepository, "latest", no_history)
    monkeypatch.setattr(CollectionRepository, "save", no_history)

    async def run():
        async with (
            console(inventory_targets=[SERVER]) as app,
            browser(app) as client,
            browser(app) as foreign,
        ):
            await sign_in(client)
            await sign_in(foreign, "bob")
            serve_settings(portal)
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params={"source": source})
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store", (
                response.text
            )
            body = response.json()
            assert body["source"] == source and body["outcome"] == "read"
            assert body["log_level"] == {"state": "reported", "value": "OFF"}
            assert body["max_log_file_age_days"] == {"state": "reported", "value": 0}
            assert body["max_error_reports_count"] == (
                {"state": "not_applicable", "value": None}
                if source == "Portal"
                else {"state": "reported", "value": 0}
            )
            assert len(portal.calls) == before + steps
            native_path = PORTAL_SETTINGS if source == "Portal" else SERVER_SETTINGS
            [request] = portal.sent(native_path)
            assert request.method == "GET" and dict(request.url.params) == {"f": "json"}
            assert "cookie" not in request.headers
            credential = "synthetic-token-alice" if source == "Portal" else "separate-server-credential"
            assert request.headers["X-Esri-Authorization"] == "Bearer " + credential
            if source == "gis":
                exchanges = [r for r in portal.calls[before:] if r.method == "POST"]
                assert len(exchanges) == 1
                assert parse_qs(exchanges[0].content.decode())["serverUrl"] == [SERVER.public_url]
                assert portal.calls[-1].url.path.endswith("/servers")
            trace_id = response.headers["x-console-trace-id"]
            detail = await client.get("/api/traces/" + trace_id)
            assert detail.status_code == 200
            trace = detail.json()
            assert trace["trace"]["operation"] == "monitoring.log_settings"
            assert len(trace["steps"]) == steps
            assert any(
                step["name"]
                == "Read current " + ("Portal" if source == "Portal" else "Server") + " logging settings"
                for step in trace["steps"]
            )
            assert (await foreign.get("/api/traces/" + trace_id)).status_code == 404
            public = response.text + detail.text + persisted_text(isolated_operation_storage)
            assert all(
                private not in public
                for private in (
                    PRIVATE,
                    "synthetic-token-alice",
                    "separate-server-credential",
                    "org1",
                    "server1",
                    SERVER.public_url,
                    SERVER.admin_url,
                )
            )
            async with app.state.operations.database.transaction() as session:
                assert await session.scalar(select(func.count()).select_from(monitoring_collections)) == 0
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize(
    "case", ["anonymous", "unknown", "console", "iis", "duplicate", "extra", "url", "absent"]
)
def test_invalid_selection_is_refused_before_any_native_contact(portal, case):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            if case != "anonymous":
                await sign_in(client)
            params = {
                "anonymous": {"source": "Portal"},
                "unknown": {"source": "unconfigured"},
                "console": {"source": "Console"},
                "iis": {"source": "IIS:" + "a" * 40},
                "duplicate": [("source", "Portal"), ("source", "gis")],
                "extra": {"source": "Portal", "logDir": PRIVATE},
                "url": {"source": "https://attacker.test/" + PRIVATE},
                "absent": {},
            }[case]
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == (403 if case == "anonymous" else 422), response.text
            assert (
                len(portal.calls) == before
                and "log_level" not in response.json()
                and PRIVATE not in response.text
            )
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("source,native", [("Portal", PORTAL_SETTINGS), ("gis", SERVER_SETTINGS)])
@pytest.mark.parametrize(
    "body",
    [
        {"settings": {}},
        {"settings": {"logLevel": PRIVATE, "maxLogFileAge": True, "maxErrorReportsCount": "0"}},
        {"settings": None},
        {"error": {"code": 403, "message": PRIVATE, "details": [PRIVATE]}},
    ],
)
def test_native_missing_invalid_and_permission_observations_preserve_unknown_without_raw_payload(
    portal, source, native, body
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            portal.overrides[native] = lambda _: ok(body)
            response = await client.get(ENDPOINT, params={"source": source})
            assert response.status_code == 200, response.text
            report = response.json()
            assert report["log_level"]["value"] is None and report["max_log_file_age_days"]["value"] is None
            expected = (
                "missing"
                if body == {"settings": {}}
                else "invalid"
                if isinstance(body.get("settings"), dict)
                else "missing"
            )
            assert report["log_level"]["state"] == expected
            assert report["outcome"] == ("read" if isinstance(body.get("settings"), dict) else "unavailable")
            assert all(observation["health"] == "unknown" for observation in report["observations"])
            assert PRIVATE not in response.text
            assert (await client.get("/api/auth/session")).json()["state"] == "authenticated"
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize(
    "source,native,status", [("Portal", PORTAL_SETTINGS, 401), ("gis", SERVER_SETTINGS, 200)]
)
def test_native_token_rejection_ends_only_the_actual_owning_portal_credential(portal, source, native, status):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            portal.overrides[native] = lambda _: ok({"error": {"code": 498, "message": PRIVATE}})
            response = await client.get(ENDPOINT, params={"source": source})
            assert response.status_code == status, response.text
            assert PRIVATE not in response.text
            if source == "gis":
                assert response.json()["outcome"] == "unavailable"
                assert (await client.get("/api/auth/session")).json()["state"] == "authenticated"
            else:
                assert "log_level" not in response.json()
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize(
    "source,identity", [("Portal", "organization"), ("gis", "organization"), ("gis", "registration")]
)
def test_same_endpoint_identity_changes_during_settings_read_withhold_entire_result(portal, source, identity):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            serve_settings(portal)
            native = PORTAL_SETTINGS if source == "Portal" else SERVER_SETTINGS

            def change(request):
                if identity == "organization":
                    portal.overrides["sharing/rest/portals/self"] = lambda _: ok({"id": "replacement-org"})
                    portal.overrides["sharing/rest/portals/replacement-org/servers"] = lambda _: ok(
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
                                    "id": "replacement-registration",
                                    "url": SERVER.public_url,
                                    "adminUrl": SERVER.admin_url,
                                }
                            ]
                        }
                    )
                return ok(settings_body())

            portal.overrides[native] = change
            response = await client.get(ENDPOINT, params={"source": source})
            assert (
                response.status_code == 503 and response.json()["code"] == "LOG_SETTINGS_SOURCE_NOT_VERIFIED"
            ), response.text
            assert "log_level" not in response.json()
            detail = (await client.get("/api/traces/" + response.headers["x-console-trace-id"])).json()
            async with app.state.operations.database.transaction() as session:
                [record] = (await session.execute(select(traces))).all()
                assert record.error_class == "SOURCE_UNVERIFIED"
            assert detail["trace"]["status"] == "failed" and PRIVATE not in response.text + str(detail)
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("case", ["retarget", "unrelated"])
def test_actual_current_factory_retarget_after_shared_admission_has_no_exchange_and_exact_span_class(
    portal, monkeypatch, case
):
    spans = []
    original_request = RequestRecorder.request

    @asynccontextmanager
    async def observed(recorder, *args, **kwargs):
        async with original_request(recorder, *args, **kwargs) as span:
            spans.append(span)
            yield span

    monkeypatch.setattr(RequestRecorder, "request", observed)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            gate = app.state.connections._request_gate
            permits = gate._value
            for _ in range(permits):
                await gate.acquire()
            waiting = asyncio.Event()
            original_acquire = gate.acquire

            async def queued():
                waiting.set()
                return await original_acquire()

            gate.acquire = queued
            before = len(portal.calls)
            task = asyncio.create_task(client.get(ENDPOINT, params={"source": "gis"}))
            released = False
            try:
                await arrived(waiting)
                if case == "retarget":
                    replacement = SERVER.model_copy(
                        update={"admin_url": "https://gis.example/replacement/admin"}
                    )
                    app.state.connections._inventory_registry = TargetRegistry([replacement])
                else:

                    def unrelated(*args, **kwargs):
                        raise OperationsError(
                            503, "UNRELATED_SETTINGS_REFUSAL", "A different operation was refused."
                        )

                    monkeypatch.setattr(NativeLogSettingsService, "_guard", unrelated)
                for _ in range(permits):
                    gate.release()
                released = True
                response = await task
                code = (
                    "LOG_SETTINGS_SOURCE_NOT_VERIFIED" if case == "retarget" else "UNRELATED_SETTINGS_REFUSAL"
                )
                assert response.status_code == 503 and response.json()["code"] == code, response.text
                assert len(portal.calls) == before
                [span] = spans
                assert not span.exchange_started and span.http_status is None and span.arcgis_code is None
                detail = (await client.get("/api/traces/" + response.headers["x-console-trace-id"])).json()
                [step] = detail["steps"]
                expected = "SOURCE_UNVERIFIED" if case == "retarget" else "CONSOLE_INTERNAL"
                assert step["error_class"] == expected
                async with app.state.operations.database.transaction() as session:
                    [record] = (await session.execute(select(traces))).all()
                    assert record.error_class == expected
                pool_clear(app)
            finally:
                if not released:
                    for _ in range(permits):
                        gate.release()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["settings", "final_identity"])
@pytest.mark.parametrize("ending", ["sign_out", "expiry", "cancel"])
def test_actual_request_session_end_and_cancellation_release_shared_gate_and_storage_pool(
    portal, phase, ending
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            serve_settings(portal)
            reached, release = asyncio.Event(), asyncio.Event()
            original = (
                portal.overrides[PORTAL_SETTINGS]
                if phase == "settings"
                else portal.overrides["sharing/rest/portals/self"]
            )
            count = 0

            async def hold(request):
                nonlocal count
                count += 1
                if phase == "settings" or count == 2:
                    reached.set()
                    await release.wait()
                return original(request)

            portal.overrides[PORTAL_SETTINGS if phase == "settings" else "sharing/rest/portals/self"] = hold
            task = asyncio.create_task(client.get(ENDPOINT, params={"source": "Portal"}))
            try:
                await arrived(reached)
                if ending == "sign_out":
                    await sign_out(client)
                elif ending == "expiry":
                    store = app.state.auth_service._store
                    now = store._clock()
                    store._clock = lambda: now + store.IDLE_SECONDS + 1
                else:
                    task.cancel()
                if ending != "cancel":
                    release.set()
                if ending == "cancel":
                    with pytest.raises(asyncio.CancelledError):
                        await task
                else:
                    response = await task
                    assert response.status_code == 401 and "log_level" not in response.json()
                assert app.state.connections._request_gate._value == 8
                pool_clear(app)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_overall_deadline_reaches_final_identity_and_returns_exact_timeout_trace(portal, monkeypatch):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            serve_settings(portal)
            monkeypatch.setattr(NativeLogSettingsService, "DEADLINE_SECONDS", 1.0)
            original, calls = portal.overrides["sharing/rest/portals/self"], 0

            async def final_hold(request):
                nonlocal calls
                calls += 1
                if calls == 2:
                    await asyncio.Event().wait()
                return original(request)

            portal.overrides["sharing/rest/portals/self"] = final_hold
            response = await client.get(ENDPOINT, params={"source": "Portal"})
            assert (
                calls == 2
                and response.status_code == 504
                and response.json()["code"] == "LOG_SETTINGS_TIMEOUT"
            ), response.text
            assert "log_level" not in response.json()
            async with app.state.operations.database.transaction() as session:
                [record] = (await session.execute(select(traces))).all()
                assert record.error_class == "TIMEOUT"
            assert app.state.connections._request_gate._value == 8
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["sign_out", "expiry"])
def test_session_end_while_final_identity_is_held_until_overall_deadline_precedes_timeout(
    portal, monkeypatch, ending
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            serve_settings(portal)
            monkeypatch.setattr(NativeLogSettingsService, "DEADLINE_SECONDS", 1.0)
            reached, release = asyncio.Event(), asyncio.Event()
            original, calls = portal.overrides["sharing/rest/portals/self"], 0

            async def final_hold(request):
                nonlocal calls
                calls += 1
                if calls == 2:
                    reached.set()
                    await release.wait()
                return original(request)

            portal.overrides["sharing/rest/portals/self"] = final_hold
            task = asyncio.create_task(client.get(ENDPOINT, params={"source": "Portal"}))
            try:
                await arrived(reached)
                if ending == "sign_out":
                    await sign_out(client)
                else:
                    store = app.state.auth_service._store
                    now = store._clock()
                    store._clock = lambda: now + store.IDLE_SECONDS + 1
                # Keep the final source response held: the overall deadline must confirm
                # the original session before choosing its fixed timeout outcome.
                async with asyncio.timeout(5):
                    response = await task
                assert calls == 2 and response.status_code == 401, response.text
                assert "log_level" not in response.json() and "LOG_SETTINGS_TIMEOUT" not in response.text
                async with app.state.operations.database.transaction() as session:
                    [record] = (await session.execute(select(traces))).all()
                    assert record.error_class == "SESSION_ENDED"
                assert app.state.connections._request_gate._value == 8
                pool_clear(app)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
