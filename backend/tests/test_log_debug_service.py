"""Governed service with real browser leases, migrated SQLite and synthetic native HTTP."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr

from app.auth.store import SessionStore
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError
from app.monitoring.logs.log_debug_recovery_checks import LogDebugRecoveryChecks
from app.monitoring.logs.log_debug_recovery_worker import LogDebugRecoveryWorker
from app.monitoring.logs.log_debug_service_factory import LogDebugServiceFactory
from app.operations.policy import OperationsError
from tests.test_inventory_client import PORTAL, PORTAL_TOKEN, SERVER_TOKEN
from tests.test_log_debug_recovery_checks import snapshot
from tests.test_log_debug_recovery_models import CONFIGURATION, RECOVERY_TOKEN, settings
from tests.test_log_debug_storage import DIRECTORY, PRIVATE, counts, runtime
from tests.test_monitoring_sources import CONFIGURED, REGISTRATION


class GovernedPeer:
    def __init__(self, clock, ticks):
        self.clock, self.ticks = clock, ticks
        self.organization = "synthetic-org"
        self.registration = "synthetic-registration"
        self.roles = {PORTAL_TOKEN: "org_admin", RECOVERY_TOKEN: "org_admin"}
        self.contacts, self.posts = [], []
        self.on_request = lambda request: None
        self.on_post = None
        self.native = {
            source: {"logLevel": "OFF", "logDir": DIRECTORY, "maxLogFileAge": 0, "maxErrorReportsCount": 0}
            for source in ("Portal", "hosting")
        }

    async def __call__(self, request):
        self.clock.at += timedelta(milliseconds=1)
        self.ticks[0] += 0.001
        self.contacts.append(request)
        self.on_request(request)
        form = parse_qs(request.content.decode()) if request.method == "POST" else {}
        credential = form.get("token", [None])[0] or request.headers.get(
            "x-esri-authorization", ""
        ).removeprefix("Bearer ")
        assert not request.headers.get("cookie")
        if request.url.path.endswith("/community/self"):
            assert credential in (PORTAL_TOKEN, RECOVERY_TOKEN)
            body = {
                "username": "alice" if credential == PORTAL_TOKEN else CONFIGURATION["username"],
                "disabled": False,
                "role": self.roles[credential],
                "orgId": self.organization,
            }
        elif request.url.path.endswith("/portals/self"):
            body = {"id": self.organization}
        elif request.url.path.endswith("/servers"):
            body = {"servers": [{**REGISTRATION, "id": self.registration}]}
        elif request.url.path.endswith("/rest/info"):
            assert not credential
            body = {"owningSystemUrl": PORTAL.base_url}
        elif request.url.path.endswith("generateToken"):
            assert form == {"f": ["json"], "token": [credential], "serverUrl": [CONFIGURED.public_url]}
            assert credential in (PORTAL_TOKEN, RECOVERY_TOKEN)
            body = {
                "token": SERVER_TOKEN,
                "expires": int((self.clock.now().timestamp() + 3600) * 1000),
                "ssl": True,
            }
        else:
            source = "Portal" if "/portaladmin/" in request.url.path else "hosting"
            if request.url.path.endswith("/logs/settings/edit"):
                assert request.method == "POST"
                assert credential == (PORTAL_TOKEN if source == "Portal" else SERVER_TOKEN)
                assert not request.headers.get("x-esri-authorization") and not request.url.params
                self.posts.append(request)
                if self.on_post is not None:
                    return await self.on_post(request, form)
                self.native[source]["logLevel"] = form["logLevel"][0]
                body = {"status": "success"}
            else:
                assert request.url.path.endswith("/logs/settings")
                body = {"settings": self.native[source].copy()}
        return httpx.Response(200, json=body)


async def ready(worker):
    # Generous: on a loaded CI runner the worker's first check can take longer than a few seconds.
    async with asyncio.timeout(30):
        while True:
            try:
                worker.require_ready()
            except OperationsError:
                await asyncio.sleep(0)
            else:
                return


@asynccontextmanager
async def environment(path):
    async with runtime(path) as (database, _, clock):
        ticks = [100.0]
        clock.monotonic = lambda: ticks[0]
        current = [
            settings(
                log_debug_enabled=True,
                log_debug_recovery_worker_enabled=True,
                log_debug_grants=[
                    {"portal_url": PORTAL.base_url, "username": "alice", "source": source}
                    for source in ("Portal", "hosting")
                ],
            )
        ]
        sessions = SessionStore(lambda: ticks[0], lambda: clock.now().timestamp())

        def login(previous=None, username="alice"):
            if previous is None:
                _, pending = sessions.issue()
            else:
                _, pending = sessions.replace(previous)
            _, record = sessions.establish(
                pending,
                PortalIdentity(username, username, "org_admin", "synthetic-org"),
                SecretStr(PORTAL_TOKEN),
                clock.now().timestamp() + 3600,
            )
            return record, sessions.lease(record)

        record, lease = login()
        peer = GovernedPeer(clock, ticks)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(peer), cookies={"private": PRIVATE}
        ) as http:
            gate = asyncio.Semaphore(2)
            worker = LogDebugRecoveryWorker(database, http, gate, lambda: current[0], clock=clock)
            factory = LogDebugServiceFactory(database, http, gate, lambda: current[0], worker, clock=clock)
            try:
                await worker.start()
                await ready(worker)
                yield SimpleNamespace(
                    database=database,
                    clock=clock,
                    ticks=ticks,
                    current=current,
                    sessions=sessions,
                    record=record,
                    lease=lease,
                    peer=peer,
                    worker=worker,
                    factory=factory,
                    service=factory.for_session(lease),
                    login=login,
                )
            finally:
                await worker.stop()


def safe(result, env):
    rendered = result.model_dump_json() + repr(result)
    assert all(
        value not in rendered
        for value in (
            DIRECTORY,
            PRIVATE,
            PORTAL_TOKEN,
            SERVER_TOKEN,
            RECOVERY_TOKEN,
            env.record.key,
            "identity_digest",
            "log_dir_digest",
            "session_ref",
            PORTAL.base_url,
            env.peer.registration,
        )
    )


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_preview_apply_recheck_and_owner_status_use_real_fields_and_separate_authority(
    isolated_operation_storage,
    source,
):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview(source)
            assert preview.previous_level == "OFF" and preview.window_seconds == 900
            assert preview.max_log_file_age_days == 0
            assert preview.max_error_reports_count == (None if source == "Portal" else 0)
            assert preview.expires_at - preview.created_at == timedelta(seconds=120)
            assert not env.peer.posts and await counts(env.database) == (1, 0, 0)
            safe(preview, env)
            applied = await env.service.apply(preview.id)
            assert applied.state == "active" and applied.current_level == "FINE"
            assert applied.original_attempt == "reported" and not applied.manual_required
            assert applied.restoration_attempt == "not_started" and await counts(env.database) == (1, 1, 4)
            assert len(env.peer.posts) == 1
            assert parse_qs(env.peer.posts[0].content.decode()) == {
                "f": ["json"],
                "token": [PORTAL_TOKEN if source == "Portal" else SERVER_TOKEN],
                "logLevel": ["FINE"],
                "logDir": [DIRECTORY],
                "maxLogFileAge": ["0"],
                **({} if source == "Portal" else {"maxErrorReportsCount": ["0"]}),
            }
            checked = await env.service.recheck(preview.id)
            assert checked.current_level == "FINE" and checked.original_attempt == "reported"
            assert len(env.peer.posts) == 1 and await counts(env.database) == (1, 1, 5)
            safe(applied, env)
            safe(checked, env)
            env.peer.contacts.clear()
            before = await snapshot(env.database)
            last_seen = env.record.last_seen
            env.current[0] = env.current[0].model_copy(
                update={"log_debug_enabled": False, "log_debug_grants": []}
            )
            saved = await env.service.status(preview.id)
            assert saved.original_attempt == "reported" and env.record.last_seen == last_seen
            assert not env.peer.contacts and await snapshot(env.database) == before
            with pytest.raises(OperationsError):
                await env.service.recheck(preview.id)
            assert not env.peer.contacts

    asyncio.run(run())


@pytest.mark.parametrize(
    "refusal", ["disabled", "grant", "source", "worker", "recovery", "shared", "expired", "session"]
)
def test_unadmitted_preview_has_zero_contacts_or_storage_changes(isolated_operation_storage, refusal):
    async def run():
        async with environment(isolated_operation_storage) as env:
            source = "Portal"
            if refusal == "worker":
                await env.worker.stop()
            elif refusal == "session":
                env.lease.reject()
            elif refusal == "source":
                source = "unconfigured"
            else:
                changes = {
                    "disabled": {"log_debug_enabled": False},
                    "grant": {"log_debug_grants": []},
                    "recovery": {"log_debug_recovery": None},
                    "shared": {
                        "log_debug_recovery": env.current[0].log_debug_recovery.model_copy(
                            update={"token": SecretStr(PORTAL_TOKEN)}
                        )
                    },
                    "expired": {
                        "log_debug_recovery": env.current[0].log_debug_recovery.model_copy(
                            update={"expires_at": env.clock.now()}
                        )
                    },
                }[refusal]
                env.current[0] = env.current[0].model_copy(update=changes)
            env.peer.contacts.clear()
            before = await snapshot(env.database)
            with pytest.raises((OperationsError, PortalAuthenticationError)):
                await env.service.preview(source)
            assert not env.peer.contacts and await snapshot(env.database) == before

    asyncio.run(run())


@pytest.mark.parametrize("identity", ["original", "recovery"])
def test_native_default_administrator_is_verified_for_both_accounts_before_preview(
    isolated_operation_storage,
    identity,
):
    async def run():
        async with environment(isolated_operation_storage) as env:
            env.peer.roles[PORTAL_TOKEN if identity == "original" else RECOVERY_TOKEN] = "org_user"
            with pytest.raises(OperationsError):
                await env.service.preview("Portal")
            assert not env.peer.posts and await counts(env.database) == (0, 0, 0)

    asyncio.run(run())


@pytest.mark.parametrize("context", ["anonymous", "tenant"])
def test_factory_never_uses_anonymous_or_another_configured_tenant(isolated_operation_storage, context):
    async def run():
        async with environment(isolated_operation_storage) as env:
            lease = env.lease
            if context == "anonymous":
                _, record = env.sessions.issue()
                lease = env.sessions.lease(record)
            else:
                env.current[0] = env.current[0].model_copy(
                    update={"portal_url": "https://other.example/portal"}
                )
            before = await snapshot(env.database)
            with pytest.raises((OperationsError, PortalAuthenticationError)):
                env.factory.for_session(lease)
            assert not env.peer.contacts and await snapshot(env.database) == before

    asyncio.run(run())


def test_relogin_can_read_owned_status_but_cannot_apply_or_recheck_original_session(
    isolated_operation_storage,
):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("Portal")
            _, new_lease = env.login(env.record)
            service = env.factory.for_session(new_lease)
            env.peer.contacts.clear()
            assert (await service.status(preview.id)).state == "preview"
            for action in (service.apply, service.recheck):
                with pytest.raises(OperationsError) as error:
                    await action(preview.id)
                assert error.value.code == "NOT_FOUND"
            _, other_lease = env.login(username="bob")
            with pytest.raises(OperationsError) as error:
                await env.factory.for_session(other_lease).status(preview.id)
            assert error.value.code == "NOT_FOUND" and not env.peer.contacts

    asyncio.run(run())


@pytest.mark.parametrize("change", ["expiry", "drift", "replay"])
def test_apply_refuses_expiry_snapshot_drift_and_replay_without_another_post(
    isolated_operation_storage, change
):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("Portal")
            if change == "expiry":
                env.clock.at = preview.expires_at
            elif change == "drift":
                env.peer.native["Portal"]["maxLogFileAge"] = 1
            else:
                await env.service.apply(preview.id)
            posts = len(env.peer.posts)
            before = await snapshot(env.database)
            with pytest.raises(OperationsError):
                await env.service.apply(preview.id)
            assert len(env.peer.posts) == posts and await snapshot(env.database) == before

    asyncio.run(run())


def test_unknown_write_and_original_baseline_recheck_keep_certainty_and_lock(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("Portal")

            async def failed(request, form):
                raise httpx.ReadTimeout(PRIVATE, request=request)

            env.peer.on_post = failed
            with pytest.raises(OperationsError) as error:
                await env.service.apply(preview.id)
            assert PRIVATE not in str(error.value)
            saved = await env.service.status(preview.id)
            assert (
                saved.original_attempt == "unknown" and saved.manual_required and saved.current_level is None
            )
            env.peer.on_post = None
            checked = await env.service.recheck(preview.id)
            assert checked.current_level == "OFF" and checked.evidence_code == "baseline_unsettled"
            assert (
                checked.state == "needs_recheck"
                and checked.original_attempt == "unknown"
                and checked.manual_required
            )
            assert (await counts(env.database))[1] == 1 and len(env.peer.posts) == 1
            safe(checked, env)

    asyncio.run(run())


def test_recovery_lifetime_covers_latest_preview_expiry_plus_window_and_headroom(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("Portal")
            await env.worker.stop()
            recovery = env.current[0].log_debug_recovery.model_copy(
                update={
                    "expires_at": preview.expires_at + timedelta(seconds=900 + 120),
                }
            )
            env.current[0] = env.current[0].model_copy(update={"log_debug_recovery": recovery})
            await env.worker.start()
            await ready(env.worker)
            env.peer.contacts.clear()
            before = await snapshot(env.database)
            with pytest.raises(OperationsError) as error:
                await env.service.apply(preview.id)
            assert error.value.code == "LOG_DEBUG_RECOVERY_UNAVAILABLE"
            assert not env.peer.contacts and await snapshot(env.database) == before

    asyncio.run(run())


@pytest.mark.parametrize("revocation", ["session", "grant", "recovery", "target"])
def test_revocation_after_real_reservation_prevents_intent_and_native_send(
    isolated_operation_storage,
    monkeypatch,
    revocation,
):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("hosting")
            reserve = env.service._actions.reserve

            async def revoke(*args, **kwargs):
                result = await reserve(*args, **kwargs)
                if revocation == "session":
                    env.lease.reject()
                elif revocation == "grant":
                    env.current[0] = env.current[0].model_copy(update={"log_debug_grants": []})
                elif revocation == "recovery":
                    recovery = env.current[0].log_debug_recovery.model_copy(
                        update={"token": SecretStr("rotated-recovery-sentinel")}
                    )
                    env.current[0] = env.current[0].model_copy(update={"log_debug_recovery": recovery})
                else:
                    target = CONFIGURED.model_copy(update={"admin_url": "https://changed.example/server"})
                    env.current[0] = env.current[0].model_copy(update={"inventory_targets": [target]})
                return result

            monkeypatch.setattr(env.service._actions, "reserve", revoke)
            with pytest.raises((OperationsError, PortalAuthenticationError)):
                await env.service.apply(preview.id)
            assert not env.peer.posts and await counts(env.database) == (1, 1, 1)

    asyncio.run(run())


@pytest.mark.parametrize("change", ["level", "identity"])
def test_explicit_recheck_reports_only_matching_target_level_and_saved_status_stays_conservative(
    isolated_operation_storage,
    change,
):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("Portal")
            await env.service.apply(preview.id)
            if change == "level":
                env.peer.native["Portal"]["logLevel"] = "INFO"
            else:
                env.peer.organization = "changed-org"
            checked = await env.service.recheck(preview.id)
            assert checked.state == "conflict" and checked.manual_required
            assert checked.current_level == ("INFO" if change == "level" else None)
            assert checked.evidence_code == ("level_conflict" if change == "level" else "source_conflict")
            saved = await env.service.status(preview.id)
            assert saved.current_level is None and saved.manual_required
            assert len(env.peer.posts) == 1 and (await counts(env.database))[1] == 1
            safe(checked, env)

    asyncio.run(run())


def test_interactive_recheck_after_check_failure_preserves_manual_scheduling_limitation(
    isolated_operation_storage,
):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("Portal")
            await env.service.apply(preview.id)
            record = await env.service._actions.owned(
                env.service._actor, preview.id, confirm=env.lease.confirm
            )
            env.clock.at = record.restore_due_at
            progress = await LogDebugRecoveryChecks(env.database, clock=env.clock).record_check_failure(
                record, "timeout"
            )
            assert progress.next_check_at is not None and progress.block_reason is None
            # A read needs neither a fresh worker tick nor recovery lifetime admission.
            checked = await env.service.recheck(preview.id)
            assert checked.state == "active" and checked.current_level == "FINE"
            assert checked.manual_required and checked.next_check_at is None
            assert checked.recovery_failure_count == 1 and checked.recovery_block_reason is None
            assert len(env.peer.posts) == 1 and (await counts(env.database))[1] == 1

    asyncio.run(run())


def test_cancelling_native_apply_drains_unknown_outcome_and_never_replays(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage) as env:
            preview = await env.service.preview("hosting")
            sent = asyncio.Event()

            async def stalled(request, form):
                sent.set()
                await asyncio.Event().wait()

            env.peer.on_post = stalled
            task = asyncio.create_task(env.service.apply(preview.id))
            try:
                async with asyncio.timeout(3):
                    await sent.wait()
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                saved = await env.service.status(preview.id)
                assert saved.original_attempt == "unknown" and saved.manual_required
                with pytest.raises(OperationsError):
                    await env.service.apply(preview.id)
                assert len(env.peer.posts) == 1 and (await counts(env.database))[1] == 1
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
