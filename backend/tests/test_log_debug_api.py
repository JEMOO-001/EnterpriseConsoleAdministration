"""Actual browser routes, runtime and native logging workflow against synthetic peers."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import func, select

from app.auth.limiter import LoginRateLimiter
from app.auth.store import SessionStore
from app.clients.portal_auth import PortalAuthClient
from app.main import create_app
from app.monitoring.logs.log_debug_api_models import LogDebugActionStatus, LogDebugPreviewResponse
from app.operations.runtime import operations_runtime
from app.storage.location import DatabaseLocation
from app.storage.schema import traces
from tests.operations_support import (
    COOKIE,
    PASSWORD,
    browser,
    csrf,
    mutation,
    persisted_text,
    post,
    route_outbound,
    sign_in,
    sign_out,
)
from tests.test_inventory_client import PORTAL, PORTAL_TOKEN, SERVER_TOKEN
from tests.test_log_debug_recovery_models import RECOVERY_TOKEN, settings
from tests.test_log_debug_service import GovernedPeer, ready
from tests.test_log_debug_storage import DIRECTORY, PRIVATE, TestClock, counts

ENDPOINT = "/api/monitoring/log-debug"
OTHER_TOKEN = "synthetic-other-browser-token"
RECOVERY = (
    "Read the saved logging action and recheck its evidence. Do not repeat the native edit; "
    "an interrupted request may already have reached the source."
)


class BrowserNativePeer(GovernedPeer):
    """Add real login exchanges to the original/recovery native service peer."""

    async def __call__(self, request):
        form = parse_qs(request.content.decode()) if request.method == "POST" else {}
        if request.url.path.endswith("generateToken") and "password" in form:
            self.contacts.append(request)
            assert form["password"] == [PASSWORD]
            assert not request.headers.get("cookie")
            return httpx.Response(
                200,
                json={
                    "token": PORTAL_TOKEN if form["username"] == ["alice"] else OTHER_TOKEN,
                    "expires": int((self.clock.now().timestamp() + 3600) * 1000),
                    "ssl": True,
                },
            )
        if (
            request.url.path.endswith("/community/self")
            and request.headers.get("x-esri-authorization") == "Bearer " + OTHER_TOKEN
        ):
            self.contacts.append(request)
            return httpx.Response(
                200,
                json={
                    "username": "bob",
                    "fullName": "Bob",
                    "role": "org_admin",
                    "disabled": False,
                    "orgId": self.organization,
                },
            )
        return await super().__call__(request)


@asynccontextmanager
async def console(monkeypatch, path, *, enabled=True):
    clock, ticks = TestClock(), [100.0]
    clock.monotonic = lambda: ticks[0]
    peer = BrowserNativePeer(clock, ticks)
    configured = settings(
        worker_enabled=False,
        log_debug_enabled=enabled,
        log_debug_recovery_worker_enabled=enabled,
        log_debug_grants=[
            {"portal_url": PORTAL.base_url, "username": "alice", "source": source}
            for source in ("Portal", "hosting")
        ]
        if enabled
        else [],
        portal_token="synthetic-cli-only-sentinel",
    )

    @asynccontextmanager
    async def timed_runtime(*args, **kwargs):
        async with operations_runtime(
            *args, **kwargs, clock=clock, location=DatabaseLocation.sqlite_file(path)
        ) as operations:
            yield operations

    def auth_client(http, portal, origin):
        return PortalAuthClient(http, portal, origin, lambda: clock.now().timestamp())

    # Only leaf clocks, storage location and outbound transport are synthetic.
    # Routes, authentication, operation composition, worker and governed services remain real.
    monkeypatch.setattr("app.main.operations_runtime", timed_runtime)
    monkeypatch.setattr("app.main.PortalAuthClient", auth_client)
    monkeypatch.setattr(
        "app.main.SessionStore", lambda: SessionStore(clock.monotonic, lambda: clock.now().timestamp())
    )
    monkeypatch.setattr("app.main.LoginRateLimiter", lambda: LoginRateLimiter(clock.monotonic))
    route_outbound(monkeypatch, peer)
    app = create_app(configured)
    async with app.router.lifespan_context(app):
        if enabled:
            await ready(app.state.operations.log_debug_recovery)
        yield SimpleNamespace(app=app, peer=peer, settings=configured, clock=clock, ticks=ticks)


async def trace_count(app):
    async with app.state.operations.database.transaction() as sql:
        return await sql.scalar(select(func.count()).select_from(traces))


def private_free(text, *, session_ref=None):
    values = [DIRECTORY, PRIVATE, PORTAL_TOKEN, SERVER_TOKEN, RECOVERY_TOKEN, OTHER_TOKEN, PASSWORD]
    if session_ref is not None:
        values.append(session_ref)
    assert all(value not in text for value in values)


async def traced(client, response, operation):
    trace_id = response.headers["x-console-trace-id"]
    detail = await client.get("/api/traces/" + trace_id)
    assert detail.status_code == 200 and detail.headers["cache-control"] == "no-store", detail.text
    body = detail.json()
    assert body["trace"]["operation"] == operation
    private_free(response.text + detail.text)
    return body


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_actual_preview_apply_and_recheck_are_strict_private_and_owner_traced(
    monkeypatch,
    isolated_operation_storage,
    source,
):
    async def run():
        async with (
            console(monkeypatch, isolated_operation_storage) as env,
            browser(env.app) as client,
            browser(env.app) as foreign,
        ):
            await sign_in(client)
            await sign_in(foreign, "bob")
            env.peer.contacts.clear()
            preview = await post(client, ENDPOINT + "/previews", {"source": source})
            assert preview.status_code == 201 and preview.headers["cache-control"] == "no-store", preview.text
            body = LogDebugPreviewResponse.model_validate_json(preview.content)
            assert set(preview.json()) == set(LogDebugPreviewResponse.model_fields)
            assert body.source == source and body.previous_level == "OFF" and body.window_seconds == 900
            assert body.max_log_file_age_days == 0 and body.directory_preserved and body.restoration_required
            assert body.max_error_reports_count == (None if source == "Portal" else 0)
            assert not env.peer.posts
            detail = await traced(client, preview, "monitoring.log_debug_preview")
            assert detail["trace"]["status"] == "succeeded"
            assert (
                await foreign.get("/api/traces/" + preview.headers["x-console-trace-id"])
            ).status_code == 404
            applied = await post(client, ENDPOINT + "/" + body.id + "/apply", {})
            assert applied.status_code == 200, applied.text
            action = LogDebugActionStatus.model_validate_json(applied.content)
            assert set(applied.json()) == set(LogDebugActionStatus.model_fields)
            assert (
                action.state == "active"
                and action.original_attempt == "reported"
                and action.current_level == "FINE"
            )
            assert action.restoration_attempt == "not_started" and not action.manual_required
            assert len(env.peer.posts) == 1
            assert parse_qs(env.peer.posts[0].content.decode()) == {
                "f": ["json"],
                "token": [PORTAL_TOKEN if source == "Portal" else SERVER_TOKEN],
                "logLevel": ["FINE"],
                "logDir": [DIRECTORY],
                "maxLogFileAge": ["0"],
                **({} if source == "Portal" else {"maxErrorReportsCount": ["0"]}),
            }
            detail = await traced(client, applied, "monitoring.log_debug_apply")
            endpoint = (
                "portaladmin/logs/settings/edit" if source == "Portal" else "serveradmin/logs/settings/edit"
            )
            [edit] = [step for step in detail["steps"] if step["endpoint"] == endpoint]
            assert (
                edit["name"]
                == "Apply fixed temporary "
                + ("Portal" if source == "Portal" else "Server")
                + " logging settings"
            )
            assert edit["method"] == "POST" and edit["status"] == "ok" and edit["retries"] == 0
            response = await post(client, ENDPOINT + "/" + body.id + "/recheck", {})
            assert response.status_code == 200 and response.json()["current_level"] == "FINE", response.text
            assert response.json()["evidence_at"] >= applied.json()["evidence_at"]
            await traced(client, response, "monitoring.log_debug_recheck")
            assert len(env.peer.posts) == 1
            env.peer.contacts.clear()
            before = await trace_count(env.app)
            record = env.app.state.auth_service._store.find(client.cookies.get(COOKIE))
            saved = await client.get(ENDPOINT + "/" + body.id)
            assert saved.status_code == 200 and saved.headers["cache-control"] == "no-store", saved.text
            assert "x-console-trace-id" not in saved.headers and not env.peer.contacts
            assert await trace_count(env.app) == before
            private_free(preview.text + applied.text + response.text + saved.text, session_ref=record.key)
            private_free(persisted_text(isolated_operation_storage))
            assert (await counts(env.app.state.operations.database))[1] == 1

    asyncio.run(run())


def test_default_disabled_logging_never_contacts_native_or_uses_cli_fallback(
    monkeypatch, isolated_operation_storage
):
    async def run():
        async with (
            console(monkeypatch, isolated_operation_storage, enabled=False) as env,
            browser(env.app) as client,
        ):
            await sign_in(client)
            env.peer.contacts.clear()
            response = await post(client, ENDPOINT + "/previews", {"source": "Portal"})
            assert response.status_code == 403 and response.json()["code"] == "LOG_DEBUG_DISABLED", (
                response.text
            )
            assert not env.peer.contacts and await counts(env.app.state.operations.database) == (0, 0, 0)
            detail = await traced(client, response, "monitoring.log_debug_preview")
            assert not detail["steps"] and detail["trace"]["status"] == "failed"
            assert env.app.state.operations.log_debug_recovery.status.state == "disabled"

    asyncio.run(run())


@pytest.mark.parametrize(
    "case", ["anonymous_read", "anonymous_change", "origin", "missing_origin", "csrf", "read_origin"]
)
def test_auth_origin_and_csrf_refuse_before_feature_trace_or_native_contact(
    monkeypatch,
    isolated_operation_storage,
    case,
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            if not case.startswith("anonymous"):
                await sign_in(client)
            token = await csrf(client)
            env.peer.contacts.clear()
            if case == "anonymous_read":
                response = await client.get(ENDPOINT + "/" + "a" * 32)
            elif case == "read_origin":
                response = await client.get(
                    ENDPOINT + "/" + "a" * 32, headers={"Origin": "https://other.example"}
                )
            else:
                headers = mutation(token)
                if case == "origin":
                    headers["Origin"] = "https://other.example"
                elif case == "missing_origin":
                    headers.pop("Origin")
                elif case == "csrf":
                    headers.pop("X-CSRF-Token")
                response = await client.post(
                    ENDPOINT + "/previews", json={"source": "Portal"}, headers=headers
                )
            assert response.status_code == 403 and "x-console-trace-id" not in response.headers, response.text
            assert not env.peer.contacts and await trace_count(env.app) == 0
            assert await counts(env.app.state.operations.database) == (0, 0, 0)
            private_free(response.text)

    asyncio.run(run())


@pytest.mark.parametrize(
    "case,expected",
    [
        ("missing", 422),
        ("extra", 422),
        ("type", 422),
        ("url", 422),
        ("array", 422),
        ("malformed", 422),
        ("large", 413),
        ("media", 415),
        ("query", 422),
        ("apply_extra", 422),
        ("recheck_extra", 422),
        ("status_query", 422),
        ("bad_id", 404),
    ],
)
def test_route_input_is_bounded_literal_and_rejects_overrides_before_native_contact(
    monkeypatch,
    isolated_operation_storage,
    case,
    expected,
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            token = await csrf(client)
            env.peer.contacts.clear()
            path, body = ENDPOINT + "/previews", {"source": "Portal"}
            if case == "status_query":
                response = await client.get(ENDPOINT + "/" + "a" * 32 + "?source=Portal")
            else:
                options = {"headers": mutation(token)}
                if case in ("malformed", "large", "media"):
                    options["content"] = (
                        "{" if case == "malformed" else "x" * 8193 if case == "large" else "{}"
                    )
                    options["headers"]["Content-Type"] = (
                        "text/plain" if case == "media" else "application/json"
                    )
                else:
                    if case in ("missing", "extra", "type", "url", "array"):
                        body = {
                            "missing": {},
                            "extra": {"source": "Portal", "logDir": PRIVATE},
                            "type": {"source": True},
                            "url": {"source": "https://other.example/" + PRIVATE},
                            "array": [{"source": "Portal"}],
                        }[case]
                    elif case == "query":
                        path += "?source=Portal&source=hosting"
                    elif case in ("apply_extra", "recheck_extra", "bad_id"):
                        action = "recheck" if case == "recheck_extra" else "apply"
                        path = ENDPOINT + "/" + ("invalid" if case == "bad_id" else "a" * 32) + "/" + action
                        body = {} if case == "bad_id" else {"source": "hosting"}
                    options["json"] = body
                response = await client.post(path, **options)
            assert response.status_code == expected, response.text
            assert not env.peer.contacts and await counts(env.app.state.operations.database) == (0, 0, 0)
            private_free(response.text + persisted_text(isolated_operation_storage))

    asyncio.run(run())


def test_owner_status_survives_disable_and_relogin_but_original_session_and_idor_are_fenced(
    monkeypatch,
    isolated_operation_storage,
):
    async def run():
        async with (
            console(monkeypatch, isolated_operation_storage) as env,
            browser(env.app) as client,
            browser(env.app) as foreign,
        ):
            await sign_in(client)
            await sign_in(foreign, "bob")
            preview = await post(client, ENDPOINT + "/previews", {"source": "Portal"})
            assert preview.status_code == 201, preview.text
            action_id = preview.json()["id"]
            await sign_out(client)
            await sign_in(client)
            env.settings.log_debug_enabled = False
            env.settings.log_debug_grants = []
            env.peer.contacts.clear()
            before = await trace_count(env.app)
            saved = await client.get(ENDPOINT + "/" + action_id)
            assert saved.status_code == 200 and saved.json()["state"] == "preview", saved.text
            assert "x-console-trace-id" not in saved.headers and await trace_count(env.app) == before
            assert (await foreign.get(ENDPOINT + "/" + action_id)).status_code == 404
            assert (await foreign.get(ENDPOINT + "/" + "f" * 32)).status_code == 404
            for session in (client, foreign):
                for action in ("apply", "recheck"):
                    result = await post(session, ENDPOINT + "/" + action_id + "/" + action, {})
                    assert result.status_code == 404 and result.json()["code"] == "NOT_FOUND", result.text
            assert not env.peer.contacts and await counts(env.app.state.operations.database) == (1, 0, 0)

    asyncio.run(run())


def test_status_polling_does_not_extend_idle_session_and_expiry_never_falls_back(
    monkeypatch,
    isolated_operation_storage,
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            preview = await post(client, ENDPOINT + "/previews", {"source": "Portal"})
            assert preview.status_code == 201, preview.text
            action_id = preview.json()["id"]
            record = env.app.state.auth_service._store.find(client.cookies.get(COOKIE))
            last_seen = record.last_seen
            env.peer.contacts.clear()
            before = await trace_count(env.app)
            env.ticks[0] = last_seen + 899
            env.clock.at += timedelta(seconds=899)
            saved = await client.get(ENDPOINT + "/" + action_id)
            assert saved.status_code == 200 and record.last_seen == last_seen, saved.text
            assert "x-console-trace-id" not in saved.headers and await trace_count(env.app) == before
            env.ticks[0] = last_seen + 900
            env.clock.at += timedelta(seconds=1)
            expired = await client.get(ENDPOINT + "/" + action_id)
            assert expired.status_code == 401 and "x-console-trace-id" not in expired.headers, expired.text
            assert not env.peer.contacts and await trace_count(env.app) == before
            assert await counts(env.app.state.operations.database) == (1, 0, 0)

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_unknown_apply_trace_guidance_preserves_saved_uncertainty_and_prohibits_replay(
    monkeypatch,
    isolated_operation_storage,
    source,
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            preview = await post(client, ENDPOINT + "/previews", {"source": source})
            assert preview.status_code == 201, preview.text
            action_id = preview.json()["id"]

            async def timed_out(request, form):
                raise httpx.ReadTimeout(PRIVATE, request=request)

            env.peer.on_post = timed_out
            applied = await post(client, ENDPOINT + "/" + action_id + "/apply", {})
            assert applied.status_code == 504, applied.text
            detail = await traced(client, applied, "monitoring.log_debug_apply")
            endpoint = (
                "portaladmin/logs/settings/edit" if source == "Portal" else "serveradmin/logs/settings/edit"
            )
            [edit] = [step for step in detail["steps"] if step["endpoint"] == endpoint]
            assert edit["status"] == "failed" and edit["recovery"] == RECOVERY
            assert (
                edit["name"]
                == "Apply fixed temporary "
                + ("Portal" if source == "Portal" else "Server")
                + " logging settings"
            )
            assert any(RECOVERY in note for note in detail["notes"])
            assert any("completed HTTP exchange does not prove" in note for note in detail["notes"])
            assert "read-only work is safe to run again" not in str(detail)
            env.peer.contacts.clear()
            before = await trace_count(env.app)
            saved = await client.get(ENDPOINT + "/" + action_id)
            assert saved.status_code == 200, saved.text
            action = LogDebugActionStatus.model_validate_json(saved.content)
            assert (
                action.original_attempt == "unknown"
                and action.manual_required
                and action.state == "needs_recheck"
            )
            assert action.current_level is None and not env.peer.contacts
            assert "x-console-trace-id" not in saved.headers and await trace_count(env.app) == before
            replay = await post(client, ENDPOINT + "/" + action_id + "/apply", {})
            assert replay.status_code == 409 and not env.peer.contacts, replay.text
            env.peer.on_post = None
            checked = await post(client, ENDPOINT + "/" + action_id + "/recheck", {})
            assert checked.status_code == 200, checked.text
            report = checked.json()
            assert report["state"] == "needs_recheck" and report["evidence_code"] == "baseline_unsettled"
            assert (
                report["current_level"] == "OFF"
                and report["original_attempt"] == "unknown"
                and report["manual_required"]
            )
            assert len(env.peer.posts) == 1 and (await counts(env.app.state.operations.database))[1] == 1
            private_free(
                applied.text + saved.text + checked.text + persisted_text(isolated_operation_storage)
            )

    asyncio.run(run())
