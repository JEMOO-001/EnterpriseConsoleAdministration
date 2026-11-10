"""Current fixed lifecycle read through real sessions, native boundaries and private traces."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import func, select

from app.main import create_app
from app.performance.service_lifecycle import ServiceLifecycleService
from app.storage.schema import performance_probe_results
from tests.operations_support import COOKIE, browser, ok, persisted_text, settings, sign_in, sign_out
from tests.test_performance_service_api import FEATURE, MAP, PRIVATE, SERVER, SERVER_TOKEN, query_calls
from tests.test_performance_service_api import peer as peer

ENDPOINT = "/api/performance/service-lifecycle"
SELF = "sharing/rest/portals/self"
REGISTRATIONS = "sharing/rest/portals/org1/servers"
ADMIN = "/server/admin/services/Synthetic/PrivateRoads.MapServer"
LIFECYCLE = ADMIN + "/lifecycleinfos"
MILLISECONDS = 1_700_000_000_001


@asynccontextmanager
async def lifecycle_console(probe=MAP):
    configured = settings(inventory_targets=[SERVER], service_probes=[probe], worker_enabled=False)
    app = create_app(configured)
    async with app.router.lifespan_context(app):
        yield SimpleNamespace(app=app, settings=configured)


def native_lifecycle(peer, probe=MAP):
    path = "/server/admin/services/" + "/".join(
        [*probe["service_path"][:-1], probe["service_path"][-1] + "." + probe["service_kind"]]
    )
    peer.overrides[path] = lambda request: ok(
        {
            "serviceName": probe["service_path"][-1],
            "type": probe["service_kind"],
            "capabilities": "",
            "private": PRIVATE,
        }
    )
    peer.overrides[path + "/lifecycleinfos"] = lambda request: ok(
        {
            "lifecycleinfos": [
                {"type": "started", "timestamp": MILLISECONDS, "message": PRIVATE},
                {"type": "created", "timestamp": 0, "user": PRIVATE},
            ],
            "lastmodified": MILLISECONDS + 1,
            "private": PRIVATE,
        }
    )
    return path, path + "/lifecycleinfos"


def assert_private(response):
    assert response.headers["cache-control"] == "no-store"
    for value in (
        PRIVATE,
        SERVER_TOKEN,
        "synthetic-token-alice",
        SERVER.public_url,
        SERVER.admin_url,
        "PrivateRoads",
    ):
        assert value not in response.text


async def probe_count(app):
    async with app.state.operations.database.transaction() as sql:
        return await sql.scalar(select(func.count()).select_from(performance_probe_results))


def test_feature_extension_is_refused_before_any_native_contact_without_admin_target_guessing(peer):
    async def run():
        async with lifecycle_console(FEATURE) as env, browser(env.app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"probe": FEATURE["key"]})
            assert response.status_code == 503, response.text
            assert response.json()["code"] == "SERVICE_LIFECYCLE_UNSUPPORTED_KIND"
            assert len(peer.calls) == before and "events" not in response.json()
            assert not query_calls(peer) and await probe_count(env.app) == 0
            assert_private(response)

    asyncio.run(run())


def test_fixed_current_service_read_uses_native_admission_and_safe_trace_without_query_or_probe_storage(
    peer, isolated_operation_storage
):
    probe = MAP
    admin, lifecycle = native_lifecycle(peer, probe)

    async def run():
        async with lifecycle_console(probe) as env, browser(env.app) as client, browser(env.app) as other:
            await sign_in(client)
            await sign_in(other, "bob")
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"probe": probe["key"]})
            assert response.status_code == 200, response.text
            body = response.json()
            assert set(body) == {
                "probe",
                "source",
                "checked_at",
                "events",
                "last_modified_at",
                "timestamp_basis",
                "history_coverage",
                "physical_continuity",
                "interpretation",
            }
            assert body["probe"] == probe["key"] and body["source"] == "gis"
            assert body["timestamp_basis"] == "native_unix_milliseconds"
            assert body["history_coverage"] == body["physical_continuity"] == "not_established"
            assert [event["type"] for event in body["events"]] == ["started", "created"]
            assert datetime.fromisoformat(body["events"][0]["reported_at"]) == datetime(
                1970, 1, 1, tzinfo=UTC
            ) + timedelta(milliseconds=MILLISECONDS)
            assert body["events"][1]["reported_at"] == "1970-01-01T00:00:00Z"
            assert datetime.fromisoformat(body["last_modified_at"]) == datetime(
                1970, 1, 1, tzinfo=UTC
            ) + timedelta(milliseconds=MILLISECONDS + 1)
            assert len(body["interpretation"]) == 4
            attempted = peer.calls[before:]
            assert [request.url.path for request in attempted] == [
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
                "/portal/sharing/rest/generateToken",
                admin,
                lifecycle,
                admin,
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
            ]
            for request in attempted:
                assert not request.headers.get("cookie") and "authorization" not in request.headers
                assert "token" not in request.url.params and "password" not in request.url.params
                if request.url.path in (admin, lifecycle):
                    assert request.method == "GET" and dict(request.url.params) == {"f": "json"}
                    assert request.headers["X-Esri-Authorization"] == f"Bearer {SERVER_TOKEN}"
                    assert not request.content
            exchange = attempted[2]
            assert exchange.method == "POST"
            assert parse_qs(exchange.content.decode()) == {
                "f": ["json"],
                "token": ["synthetic-token-alice"],
                "serverUrl": [SERVER.public_url],
            }
            assert not query_calls(peer) and await probe_count(env.app) == 0
            trace_id = response.headers["x-console-trace-id"]
            trace = await client.get("/api/traces/" + trace_id)
            assert trace.status_code == 200 and trace.json()["trace"]["status"] == "succeeded", trace.text
            assert trace.json()["trace"]["operation"] == "performance.service_lifecycle"
            assert len(trace.json()["steps"]) == 8
            assert (await other.get("/api/traces/" + trace_id)).status_code == 404
            assert_private(response)
            assert_private(trace)
            text = persisted_text(isolated_operation_storage)
            assert all(
                value not in text
                for value in (PRIVATE, SERVER_TOKEN, "synthetic-token-alice", "PrivateRoads")
            )

    asyncio.run(run())


@pytest.mark.parametrize("invalid", ["missing", "unknown", "duplicate", "extra", "url", "array"])
def test_probe_selector_is_literal_bounded_and_unambiguous_before_native_contact(peer, invalid):
    native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            params = {"probe": MAP["key"]}
            if invalid == "missing":
                params = {}
            elif invalid == "unknown":
                params["probe"] = "unconfigured"
            elif invalid == "duplicate":
                params = [*params.items(), ("probe", MAP["key"])]
            elif invalid == "extra":
                params["destination"] = "https://outside.invalid/" + PRIVATE
            elif invalid == "url":
                params["probe"] = "https://outside.invalid/" + PRIVATE
            else:
                params["probe"] = "[roads-count]"
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT", response.text
            assert len(peer.calls) == before and "events" not in response.json()
            assert_private(response)
            assert not query_calls(peer) and await probe_count(env.app) == 0

    asyncio.run(run())


@pytest.mark.parametrize("state", ["anonymous", "forged", "expired"])
def test_signed_in_current_reader_is_required_without_cli_or_collector_fallback(peer, monkeypatch, state):
    native_lifecycle(peer)

    async def run():
        async with (
            lifecycle_console() as env,
            browser(env.app, "forged-lifecycle-cookie" if state == "forged" else None) as client,
        ):
            if state == "expired":
                await sign_in(client)
                store = env.app.state.auth_service._store
                record = store.find(client.cookies[COOKIE])
                monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"probe": MAP["key"]})
            assert response.status_code == (403 if state == "anonymous" else 401), response.text
            assert len(peer.calls) == before and "events" not in response.json()
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize(
    "denial", ["registration", "wrong_admin", "duplicate_registration", "exchange", "name", "type"]
)
def test_current_registration_token_and_service_identity_precede_lifecycle_read(peer, denial):
    native_lifecycle(peer)
    if denial in ("registration", "wrong_admin", "duplicate_registration"):
        rows = [{"id": "registered-gis", "url": SERVER.public_url, "adminUrl": SERVER.admin_url}]
        if denial == "registration":
            rows = []
        elif denial == "wrong_admin":
            rows[0]["adminUrl"] = "https://outside.invalid/" + PRIVATE
        else:
            rows *= 2
        peer.overrides[REGISTRATIONS] = lambda request: ok({"servers": rows})
    elif denial == "exchange":
        original = peer.overrides["sharing/rest/generateToken"]
        peer.overrides["sharing/rest/generateToken"] = lambda request: (
            ok({"token": SERVER_TOKEN, "expires": 1, "ssl": True})
            if "serverUrl" in parse_qs(request.content.decode())
            else original(request)
        )
    else:
        peer.overrides[ADMIN] = lambda request: ok(
            {
                "serviceName": "Other" if denial == "name" else "PrivateRoads",
                "type": "FeatureServer" if denial == "type" else "MapServer",
            }
        )

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": MAP["key"]})
            expected_code = (
                "SERVICE_LIFECYCLE_UNAVAILABLE"
                if denial == "exchange"
                else "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED"
            )
            assert response.status_code == 503 and response.json()["code"] == expected_code, response.text
            assert not any(request.url.path == LIFECYCLE for request in peer.calls)
            assert not query_calls(peer) and await probe_count(env.app) == 0
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["malformed", "server_token_rejected", "redirect"])
def test_lifecycle_failure_withholds_raw_native_data_without_replay_or_ending_portal_session(peer, outcome):
    native_lifecycle(peer)
    peer.overrides[LIFECYCLE] = lambda request: (
        httpx.Response(302, headers={"Location": "https://outside.invalid/" + PRIVATE})
        if outcome == "redirect"
        else ok(
            {"error": {"code": 498, "message": PRIVATE}}
            if outcome == "server_token_rejected"
            else {"lifecycleinfos": [{"type": PRIVATE, "timestamp": 0}]}
        )
    )

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": MAP["key"]})
            assert (
                response.status_code == 503 and response.json()["code"] == "SERVICE_LIFECYCLE_UNAVAILABLE"
            ), response.text
            assert len([request for request in peer.calls if request.url.path == LIFECYCLE]) == 1
            assert all(request.url.host in ("example.test", "gis.example") for request in peer.calls)
            assert (await client.get("/api/auth/session")).json()["state"] == "authenticated"
            assert "events" not in response.json() and not query_calls(peer)
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize("change", ["name", "type", "organization", "registration"])
def test_final_native_identity_drift_withholds_already_read_events(peer, change):
    native_lifecycle(peer)
    path = ADMIN if change in ("name", "type") else SELF if change == "organization" else REGISTRATIONS
    original = peer.overrides[path]
    calls = 0

    def changed(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return original(request)
        if change == "organization":
            return ok({"id": "different-org", "private": PRIVATE})
        if change == "registration":
            return ok(
                {
                    "servers": [
                        {
                            "id": "different-registration",
                            "url": SERVER.public_url,
                            "adminUrl": SERVER.admin_url,
                        }
                    ]
                }
            )
        return ok(
            {
                "serviceName": "Other" if change == "name" else "PrivateRoads",
                "type": "FeatureServer" if change == "type" else "MapServer",
            }
        )

    peer.overrides[path] = changed

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": MAP["key"]})
            assert (
                response.status_code == 503
                and response.json()["code"] == "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED"
            ), response.text
            assert len([request for request in peer.calls if request.url.path == LIFECYCLE]) == 1
            assert "events" not in response.json() and not query_calls(peer)
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize("change", ["probe", "endpoint"])
def test_current_configuration_change_after_native_read_withholds_events(peer, change):
    native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            original = peer.overrides[LIFECYCLE]

            def changed(request):
                if change == "probe":
                    env.settings.service_probes = [
                        env.settings.service_probes[0].model_copy(
                            update={"service_path": ("Other", "Service")}
                        )
                    ]
                else:
                    env.settings.inventory_targets = [
                        SERVER.model_copy(update={"admin_url": "https://replacement.invalid/admin"})
                    ]
                return original(request)

            peer.overrides[LIFECYCLE] = changed
            response = await client.get(ENDPOINT, params={"probe": MAP["key"]})
            assert (
                response.status_code == 409
                and response.json()["code"] == "SERVICE_LIFECYCLE_CONFIGURATION_CHANGED"
            ), response.text
            assert "events" not in response.json() and not query_calls(peer)
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["sign_out", "expiry"])
def test_session_ending_during_native_read_withholds_lifecycle_events(peer, monkeypatch, ending):
    native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            reached, release = asyncio.Event(), asyncio.Event()
            original = peer.overrides[LIFECYCLE]

            async def held(request):
                reached.set()
                await release.wait()
                return original(request)

            peer.overrides[LIFECYCLE] = held
            task = asyncio.create_task(client.get(ENDPOINT, params={"probe": MAP["key"]}))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    if ending == "sign_out":
                        await sign_out(client)
                    else:
                        store = env.app.state.auth_service._store
                        now = store._clock()
                        monkeypatch.setattr(store, "_clock", lambda: now + store.IDLE_SECONDS + 1)
                    release.set()
                    response = await task
                assert response.status_code == 401 and "events" not in response.json(), response.text
                assert not query_calls(peer)
                assert_private(response)
                assert env.app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_whole_read_deadline_cancels_native_wait_without_retry(peer, monkeypatch):
    native_lifecycle(peer)
    monkeypatch.setattr(ServiceLifecycleService, "DEADLINE_SECONDS", 1.0)

    async def stalled(request):
        await asyncio.Event().wait()

    peer.overrides[LIFECYCLE] = stalled

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": MAP["key"]})
            assert response.status_code == 504 and response.json()["code"] == "SERVICE_LIFECYCLE_TIMEOUT", (
                response.text
            )
            assert len([request for request in peer.calls if request.url.path == LIFECYCLE]) == 1
            assert "events" not in response.json() and not query_calls(peer)
            assert_private(response)
            assert env.app.state.operations.database._engine.pool.checkedout() == 0

    asyncio.run(run())


def test_cancellation_propagates_and_releases_native_gate_and_trace_storage(peer):
    native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            reached = asyncio.Event()

            async def stalled(request):
                reached.set()
                await asyncio.Event().wait()

            peer.overrides[LIFECYCLE] = stalled
            task = asyncio.create_task(client.get(ENDPOINT, params={"probe": MAP["key"]}))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                assert not query_calls(peer)
                assert env.app.state.connections._request_gate._value == 4
                assert env.app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
