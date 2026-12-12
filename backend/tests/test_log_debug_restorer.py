"""Actual fixed restore transport and durable recovery intent against synthetic native peers."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_debug_native_authority import NativeLogDebugAuthorityService
from app.monitoring.logs.log_debug_recovery_identity import BackendLogDebugRecoveryIdentity
from app.monitoring.logs.log_debug_recovery_store import LogDebugRecoveryStore
from app.monitoring.logs.log_debug_restorer import NativeLogDebugRestorer
from app.monitoring.logs.log_debug_writer import NativeLogDebugWriter
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.operations.policy import OperationsError
from app.storage.database import StorageUnavailable
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_recovery as recoveries
from tests.test_inventory_client import (
    NOW,
    PORTAL,
    PORTAL_TOKEN,
    REFERER,
    SERVER_TOKEN,
    Session,
    Upstream,
    inventory,
    issued,
)
from tests.test_log_debug_native_authority import AuthorityPeer
from tests.test_log_debug_recovery_models import CONFIGURATION, RECOVERY_TOKEN, settings
from tests.test_log_debug_storage import ALICE, SESSION, counts, runtime
from tests.test_log_debug_writer import ADMIN
from tests.test_monitoring_sources import CONFIGURED


class LoggingPeer(AuthorityPeer):
    def __init__(self):
        super().__init__()
        self.expected_portal_token = PORTAL_TOKEN
        self.posts = []
        self.on_post = None

    async def __call__(self, request):
        if request.url.path.endswith("generateToken"):
            self.contacts.append(request)
            assert parse_qs(request.content.decode()) == {
                "f": ["json"],
                "token": [self.expected_portal_token],
                "serverUrl": [CONFIGURED.public_url],
            }
            self.on_exchange()
            return httpx.Response(200, json=issued())
        if request.url.path.endswith("/logs/settings/edit"):
            self.contacts.append(request)
            fields = parse_qs(request.content.decode())
            self.posts.append(request)
            assert fields["token"] == [
                self.expected_portal_token if "/portaladmin/" in request.url.path else SERVER_TOKEN
            ]
            if self.on_post is not None:
                return await self.on_post(request, fields)
            self.body["settings"]["logLevel"] = fields["logLevel"][0]
            return httpx.Response(200, json={"status": "success"})
        return await super().__call__(request)


@asynccontextmanager
async def environment(storage, source="Portal", *, create_claim=True):
    async with runtime(storage) as (database, store, clock):
        ticks = [100.0]
        clock.monotonic = lambda: ticks[0]
        current, browser, peer = [settings()], Session(), LoggingPeer()
        gate = asyncio.Semaphore(1)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(peer), cookies={"private": "synthetic-cookie"}
        ) as http:
            original_client = InventoryClient(
                http, PORTAL, browser.lease, REFERER, gate, wall_clock=lambda: NOW
            )
            registry = TargetRegistry(current[0].inventory_targets)
            initial = await NativeLogSettingsService(
                original_client,
                registry,
                lambda: TargetRegistry(current[0].inventory_targets),
                browser.lease.confirm,
                clock=clock.now,
            ).read_baseline(source)
            original_admission = await NativeLogDebugAuthorityService(
                original_client,
                registry,
                lambda: TargetRegistry(current[0].inventory_targets),
                browser.lease.confirm,
                clock=clock.now,
                monotonic_clock=lambda: ticks[0],
            ).admit(ALICE, source)

            def original_confirm():
                browser.lease.confirm()
                original_admission.confirm(initial)

            preview = await store.create_preview(ALICE, SESSION, initial, confirm=original_confirm)
            await store.reserve(ALICE, preview.id, SESSION, initial, confirm=original_confirm)
            original_writer = NativeLogDebugWriter(
                original_client, store, ALICE, SESSION, original_confirm, clock=clock
            )
            await original_writer.apply(
                preview.id,
                initial,
                server_admin=original_admission.server_admin,
                server_token=original_admission.server_token,
            )
            record = await store.owned(ALICE, preview.id, confirm=browser.lease.confirm)
            browser.sign_out()
            clock.at = record.restore_due_at + timedelta(seconds=1)
            ticks[0] += 901
            peer.principal["username"] = CONFIGURATION["username"]
            peer.expected_portal_token = RECOVERY_TOKEN
            peer.posts.clear()
            peer.contacts.clear()
            actor, credential = BackendLogDebugRecoveryIdentity(
                current[0], lambda: current[0], clock=clock, monotonic_clock=lambda: ticks[0]
            ).credential(source, clock.now())
            recovery_client = InventoryClient(http, PORTAL, credential, REFERER, gate, wall_clock=lambda: NOW)
            native_settings = NativeLogSettingsService(
                recovery_client,
                registry,
                lambda: TargetRegistry(current[0].inventory_targets),
                credential.confirm,
                clock=clock.now,
            )
            capture = await native_settings.read_baseline(source)
            admission = await NativeLogDebugAuthorityService(
                recovery_client,
                registry,
                lambda: TargetRegistry(current[0].inventory_targets),
                credential.confirm,
                clock=clock.now,
                monotonic_clock=lambda: ticks[0],
            ).admit(actor, source)

            def admitted():
                credential.confirm()
                admission.confirm(capture)

            recovery_store = LogDebugRecoveryStore(database, clock=clock)
            claim = (
                await recovery_store.claim(record, "d" * 32, actor, confirm=admitted)
                if create_claim
                else record
            )
            restorer = NativeLogDebugRestorer(
                recovery_client, recovery_store, credential.confirm, clock=clock
            )
            yield (
                database,
                store,
                clock,
                ticks,
                current,
                browser,
                peer,
                recovery_store,
                claim,
                capture,
                admission,
                restorer,
                native_settings,
            )


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_restore_preserves_all_settings_and_audits_separate_executor_then_fresh_read_releases_lock(
    isolated_operation_storage, source
):
    async def run():
        async with environment(isolated_operation_storage, source) as (
            database,
            store,
            clock,
            _,
            _,
            browser,
            peer,
            _,
            claim,
            capture,
            admission,
            restorer,
            native_settings,
        ):

            async def reply(request, fields):
                current = await store.owned(ALICE, claim.record.id, confirm=lambda: None)
                assert current.state == "restoring"
                async with database.transaction() as session:
                    intent = (
                        await session.execute(select(events).where(events.c.stage == "restore_dispatching"))
                    ).one()
                    assert intent.executor == claim.executor.username and intent.executor != ALICE.username
                    assert (await session.execute(select(recoveries.c.state))).scalar_one() == "restoring"
                peer.body["settings"]["logLevel"] = fields["logLevel"][0]
                return httpx.Response(200, json={"status": "success"})

            peer.on_post = reply
            ack = await restorer.restore(claim, capture, admission)
            assert ack.outcome == "reported" and ack.http_status == 200 and not browser.live
            assert len(peer.posts) == 1
            request = peer.posts[0]
            assert str(request.url) == (
                PORTAL.endpoint("portaladmin", "logs", "settings", "edit")
                if source == "Portal"
                else CONFIGURED.admin.endpoint("logs", "settings", "edit")
            )
            assert (
                request.method == "POST"
                and not request.url.params
                and not request.headers.get("cookie")
                and "x-esri-authorization" not in request.headers
            )
            assert parse_qs(request.content.decode()) == {
                "f": ["json"],
                "token": [RECOVERY_TOKEN if source == "Portal" else SERVER_TOKEN],
                "logLevel": ["WARNING"],
                "logDir": [capture.baseline.log_dir],
                "maxLogFileAge": ["0"],
                **({"maxErrorReportsCount": ["0"]} if source != "Portal" else {}),
            }
            for value in (PORTAL_TOKEN, RECOVERY_TOKEN, SERVER_TOKEN, capture.baseline.log_dir):
                assert value not in ack.model_dump_json()
            record = await store.owned(ALICE, claim.record.id, confirm=lambda: None)
            assert record.state == "restore_recheck" and record.restore_due_at == claim.record.restore_due_at
            assert (await counts(database))[1] == 1  # Success acknowledgement alone is no release proof.
            clock.at += timedelta(seconds=1)
            fresh = await native_settings.read_baseline(source)
            result = await store.reconcile(ALICE, record.id, record.version, fresh, confirm=lambda: None)
            assert result.record.state == "restored" and (await counts(database))[1] == 0
            assert result.comparison.dispatch_settled
            with pytest.raises(OperationsError):
                await restorer.restore(claim, capture, admission)
            assert len(peer.posts) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"status": "error", "code": 403, "messages": ["private-native-text"]}),
        httpx.Response(200, json={"error": {"code": 500, "message": "private-native-text"}}),
        httpx.Response(200, json={"success": True}),
        httpx.Response(302, headers={"location": "https://attacker.example/redirect"}),
        httpx.Response(500, text="private-native-text"),
    ],
)
def test_unsafe_restore_response_retains_duty_without_retry_or_private_errors(
    isolated_operation_storage, response
):
    async def run():
        async with environment(isolated_operation_storage) as (
            database,
            store,
            _,
            _,
            _,
            _,
            peer,
            _,
            claim,
            capture,
            admission,
            restorer,
            _,
        ):

            async def reply(*args):
                return response

            peer.on_post = reply
            with pytest.raises(OperationsError) as error:
                await restorer.restore(claim, capture, admission)
            assert (
                error.value.code == "LOG_DEBUG_RESTORE_RECHECK_REQUIRED"
                and "private-native-text" not in str(error.value)
            )
            record = await store.owned(ALICE, claim.record.id, confirm=lambda: None)
            assert record.state == "restore_recheck" and (await counts(database))[1] == 1
            async with database.transaction() as session:
                assert "restore_unknown" in (await session.execute(select(events.c.stage))).scalars().all()
            with pytest.raises(OperationsError):
                await restorer.restore(claim, capture, admission)
            assert len(peer.posts) == 1

    asyncio.run(run())


@pytest.mark.parametrize("drift", ["executor", "source", "level", "directory", "retention"])
def test_wrong_executor_or_changed_inspection_sends_nothing(isolated_operation_storage, drift):
    async def run():
        async with environment(isolated_operation_storage) as (
            database,
            _,
            _,
            _,
            _,
            _,
            peer,
            _,
            claim,
            capture,
            admission,
            restorer,
            _,
        ):
            if drift == "executor":
                admission = replace(admission, actor=ALICE)
            elif drift == "source":
                capture = replace(
                    capture, identity=capture.identity.model_copy(update={"identity_digest": "b" * 64})
                )
            else:
                changes = (
                    {"level": "DEBUG"}
                    if drift == "level"
                    else {"log_dir": capture.baseline.log_dir + "-changed"}
                    if drift == "directory"
                    else {"max_log_file_age_days": 7}
                )
                capture = replace(capture, baseline=capture.baseline.model_copy(update=changes))
            with pytest.raises(OperationsError):
                await restorer.restore(claim, capture, admission)
            assert not peer.posts
            async with database.transaction() as session:
                assert (await session.execute(select(recoveries.c.state))).scalar_one() == "claimed"

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize("timing", ["storage_delay", "cancellation_yield"])
def test_expired_final_send_window_after_commit_contacts_nothing_and_retains_unknown_intent(
    isolated_operation_storage, source, timing
):
    async def run():
        async with environment(isolated_operation_storage, source) as (
            database,
            store,
            clock,
            ticks,
            _,
            _,
            peer,
            recovery_store,
            claim,
            capture,
            admission,
            restorer,
            native_settings,
        ):
            begin = recovery_store.begin_restore

            async def delayed(*args, **kwargs):
                receipt = await begin(*args, **kwargs)

                def elapsed():
                    ticks[0] += restorer.FINAL_SEND_SECONDS
                    clock.at += timedelta(seconds=restorer.FINAL_SEND_SECONDS)

                if timing == "storage_delay":
                    elapsed()
                else:
                    asyncio.get_running_loop().call_soon(elapsed)
                return receipt

            recovery_store.begin_restore = delayed
            with pytest.raises(OperationsError) as error:
                await restorer.restore(claim, capture, admission)
            assert error.value.code == "LOG_DEBUG_RESTORE_SEND_EXPIRED" and not peer.posts
            record = await store.owned(ALICE, claim.record.id, confirm=lambda: None)
            assert record.state == "restore_recheck" and (await counts(database))[1] == 1
            # Even observing the original level cannot settle an uncertain restore;
            # a late old restore could still disable a newly opened logging window.
            peer.body["settings"]["logLevel"] = claim.record.baseline.previous_level
            clock.at += timedelta(seconds=1)
            fresh = await native_settings.read_baseline(source)
            result = await store.reconcile(ALICE, record.id, record.version, fresh, confirm=lambda: None)
            assert result.record.state != "restored" and not result.comparison.dispatch_settled
            assert (await counts(database))[1] == 1

    asyncio.run(run())


def test_storage_failure_before_intent_sends_no_restore(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage) as (
            _,
            _,
            _,
            _,
            _,
            _,
            peer,
            recovery_store,
            claim,
            capture,
            admission,
            restorer,
            _,
        ):

            async def unavailable(*args, **kwargs):
                raise StorageUnavailable()

            recovery_store.begin_restore = unavailable
            with pytest.raises(StorageUnavailable):
                await restorer.restore(claim, capture, admission)
            assert not peer.posts

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_same_portal_different_credential_cannot_use_verified_recovery_admission(
    isolated_operation_storage, source
):
    async def run():
        async with environment(isolated_operation_storage, source) as values:
            database, _, _, _, _, _, peer, recovery_store, claim, capture, admission, _, _ = values
            other = Session()
            peer.contacts.clear()
            async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
                client = InventoryClient(
                    http, PORTAL, other.lease, REFERER, asyncio.Semaphore(1), wall_clock=lambda: NOW
                )
                restorer = NativeLogDebugRestorer(client, recovery_store, other.lease.confirm)
                with pytest.raises(OperationsError) as error:
                    await restorer.restore(claim, capture, admission)
                assert error.value.code == "LOG_DEBUG_NATIVE_AUTHORITY_UNVERIFIED"
            assert not peer.contacts
            async with database.transaction() as session:
                assert (await session.execute(select(recoveries.c.state))).scalar_one() == "claimed"

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_reported_response_after_final_send_window_is_still_audited(isolated_operation_storage, source):
    async def run():
        async with environment(isolated_operation_storage, source) as values:
            database, store, clock, ticks, _, _, peer, _, claim, capture, admission, restorer, _ = values

            async def reply(request, fields):
                ticks[0] += restorer.FINAL_SEND_SECONDS + 0.1
                clock.at += timedelta(seconds=restorer.FINAL_SEND_SECONDS + 0.1)
                peer.body["settings"]["logLevel"] = fields["logLevel"][0]
                return httpx.Response(200, json={"status": "success"})

            peer.on_post = reply
            assert (await restorer.restore(claim, capture, admission)).outcome == "reported"
            record = await store.owned(ALICE, claim.record.id, confirm=lambda: None)
            assert record.state == "restore_recheck" and (await counts(database))[1] == 1
            async with database.transaction() as session:
                assert "restore_reported" in (await session.execute(select(events.c.stage))).scalars().all()
            assert len(peer.posts) == 1

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize(
    "kind", ["async_function", "async_callable", "coroutine_result", "future_result", "invalid_result"]
)
def test_async_or_awaitable_final_confirmation_is_refused_before_native_send(source, kind):
    async def run():
        calls = []

        async def asynchronous():
            calls.append("guard-ran")

        class AsyncCallable:
            async def __call__(self):
                calls.append("guard-ran")

        def returned():
            if kind == "coroutine_result":
                return asynchronous()
            if kind == "future_result":
                return asyncio.get_running_loop().create_future()
            return "invalid"

        async def intent():
            calls.append("intent")
            return (
                asynchronous
                if kind == "async_function"
                else AsyncCallable()
                if kind == "async_callable"
                else returned
            )

        upstream, session = (
            Upstream(lambda request: httpx.Response(200, json={"status": "success"})),
            Session(),
        )
        fields = {"logLevel": "WARNING", "logDir": "D:/synthetic/logs", "maxLogFileAge": 0}
        async with inventory(upstream, session) as (client, recorder):
            with pytest.raises(ValueError, match="synchronous final confirmation"):
                if source == "Portal":
                    await client.portal_log_settings_edit(fields, before_dispatch=intent)
                else:
                    await client.server_log_settings_edit(
                        ADMIN,
                        SecretStr(SERVER_TOKEN),
                        {**fields, "maxErrorReportsCount": 0},
                        before_dispatch=intent,
                    )
        assert calls == ["intent"] and not upstream.requests
        assert not recorder.steps[0].span.exchange_started

    asyncio.run(run())


def test_cancelled_restore_audits_unknown_even_after_recovery_configuration_removal(
    isolated_operation_storage,
):
    async def run():
        async with environment(isolated_operation_storage) as (
            database,
            store,
            _,
            _,
            current,
            _,
            peer,
            _,
            claim,
            capture,
            admission,
            restorer,
            _,
        ):
            started = asyncio.Event()

            async def waiting(*args):
                started.set()
                await asyncio.Event().wait()

            peer.on_post = waiting
            task = asyncio.create_task(restorer.restore(claim, capture, admission))
            try:
                async with asyncio.timeout(5):
                    await started.wait()
                current[0] = settings(log_debug_recovery=None)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                record = await store.owned(ALICE, claim.record.id, confirm=lambda: None)
                assert record.state == "restore_recheck" and (await counts(database))[1] == 1
                async with database.transaction() as session:
                    assert (
                        "restore_unknown" in (await session.execute(select(events.c.stage))).scalars().all()
                    )
                assert len(peer.posts) == 1
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
