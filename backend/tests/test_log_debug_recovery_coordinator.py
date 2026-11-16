"""Finite recovery passes through real storage, native admission and synthetic HTTP."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.monitoring.logs.log_debug_recovery_coordinator import LogDebugRecoveryCoordinator
from app.operations.records import Actor
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_recovery_checks as checks
from tests.test_log_debug_recovery_models import CONFIGURATION, settings
from tests.test_log_debug_restorer import environment
from tests.test_log_debug_storage import ALICE, counts, runtime


@asynccontextmanager
async def coordinator(database, clock, ticks, current, peer):
    async def advancing(request):
        # Each real mock exchange occurs later than the preceding durable completion.
        clock.at += timedelta(milliseconds=1)
        ticks[0] += 0.001
        return await peer(request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(advancing)) as http:
        yield (
            LogDebugRecoveryCoordinator(
                database, http, asyncio.Semaphore(2), lambda: current[0], clock=clock
            ),
            http,
        )


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_due_recovery_after_restart_and_browser_signout_uses_separate_authority_once(
    isolated_operation_storage, source
):
    async def run():
        async with environment(isolated_operation_storage, source, create_claim=False) as values:
            _, _, _, ticks, current, browser, peer, _, record, _, _, _, _ = values
            assert not browser.live
        current[0] = settings(log_debug_enabled=False, log_debug_grants=[])
        async with runtime(isolated_operation_storage) as (database, store, clock):
            clock.at = record.restore_due_at + timedelta(seconds=1)
            async with coordinator(database, clock, ticks, current, peer) as (service, _):
                result = await service.run_once()
                assert (result.examined, result.reported, result.restored, result.check_failed) == (
                    1,
                    1,
                    1,
                    0,
                )
                restored = await store.owned(ALICE, record.id, confirm=lambda: None)
                assert restored.state == "restored" and restored.username == ALICE.username
                assert (await counts(database))[1] == 0 and len(peer.posts) == 1
                async with database.transaction() as session:
                    audit = (await session.execute(select(events))).all()
                    assert any(
                        row.stage == "baseline_confirmed" and row.executor == CONFIGURATION["username"]
                        for row in audit
                    )
                contacts = len(peer.contacts)
                assert (await service.run_once()).examined == 0
                assert len(peer.contacts) == contacts and len(peer.posts) == 1

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize("change", ["baseline", "level", "preserved_settings"])
def test_fresh_baseline_or_external_drift_never_sends_a_restore(isolated_operation_storage, source, change):
    async def run():
        async with environment(isolated_operation_storage, source, create_claim=False) as values:
            database, store, clock, ticks, current, _, peer, _, record, _, _, _, _ = values
            if change == "baseline":
                peer.body["settings"]["logLevel"] = record.baseline.previous_level
            elif change == "level":
                peer.body["settings"]["logLevel"] = "INFO"
            else:
                peer.body["settings"]["maxLogFileAge"] = 1
            async with coordinator(database, clock, ticks, current, peer) as (service, _):
                result = await service.run_once()
            assert result.examined == 1 and result.reported == 0 and not peer.posts
            saved = await store.owned(ALICE, record.id, confirm=lambda: None)
            assert saved.state == ("restored" if change == "baseline" else "conflict")
            assert result.restored == int(change == "baseline") and result.conflicts == int(
                change != "baseline"
            )
            assert (await counts(database))[1] == int(change != "baseline")

    asyncio.run(run())


@pytest.mark.parametrize("change", ["missing_recovery", "changed_portal"])
def test_missing_or_changed_runtime_setup_does_no_selection_or_native_work(
    isolated_operation_storage, change
):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, _, clock, ticks, current, _, peer, _, _, _, _, _, _ = values
            async with coordinator(database, clock, ticks, current, peer) as (service, _):
                current[0] = (
                    settings(log_debug_recovery=None)
                    if change == "missing_recovery"
                    else current[0].model_copy(update={"portal_url": "https://other.example/portal"})
                )
                peer.contacts.clear()

                async def unexpected(*args, **kwargs):
                    raise AssertionError("Disabled recovery must not enumerate private duties.")

                service._checks.due = unexpected
                result = await service.run_once()
            assert not result.configured and result.examined == 0 and not peer.contacts
            assert (await counts(database))[1] == 1
            async with database.transaction() as session:
                assert (await session.execute(select(func.count()).select_from(checks))).scalar_one() == 0

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_current_native_authority_refusal_blocks_without_a_verified_executor_audit(
    isolated_operation_storage, source
):
    async def run():
        async with environment(isolated_operation_storage, source, create_claim=False) as values:
            database, _, clock, ticks, current, _, peer, _, record, _, _, _, _ = values
            peer.principal["role"] = "org_user"
            async with coordinator(database, clock, ticks, current, peer) as (service, _):
                result = await service.run_once()
                contacts = len(peer.contacts)
                assert (await service.run_once()).examined == 0 and len(peer.contacts) == contacts
            assert result.check_failed == 1 and not peer.posts and (await counts(database))[1] == 1
            async with database.transaction() as session:
                progress = (await session.execute(select(checks))).one()
                assert progress.action_id == record.id and progress.block_reason == "authority_unverified"
                audit = (
                    await session.execute(select(events).where(events.c.stage == "restore_manual_required"))
                ).one()
                assert audit.executor is None

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["unknown", "reported_still_fine"])
def test_uncertain_or_unconfirmed_restore_is_not_sent_again(isolated_operation_storage, outcome):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, store, clock, ticks, current, _, peer, _, record, _, _, _, _ = values

            async def reply(*args):
                return httpx.Response(503 if outcome == "unknown" else 200, json={"status": "success"})

            peer.on_post = reply
            async with coordinator(database, clock, ticks, current, peer) as (service, _):
                result = await service.run_once()
                assert result.unresolved == 1 and result.restored == result.check_failed == 0
                assert result.reported == int(outcome == "reported_still_fine")
                assert (await counts(database))[1] == 1 and len(peer.posts) == 1
                saved = await store.owned(ALICE, record.id, confirm=lambda: None)
                assert saved.state == ("restore_recheck" if outcome == "unknown" else "active")
                contacts = len(peer.contacts)
                assert (await service.run_once()).examined == 0
                assert len(peer.contacts) == contacts and len(peer.posts) == 1

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_restart_after_reported_restore_performs_only_a_fresh_recheck(isolated_operation_storage, source):
    async def run():
        async with environment(isolated_operation_storage, source) as values:
            _, store, _, ticks, current, _, peer, _, claim, capture, admission, restorer, _ = values
            await restorer.restore(claim, capture, admission)
            saved = await store.owned(ALICE, claim.record.id, confirm=lambda: None)
            peer.posts.clear()
        async with runtime(isolated_operation_storage) as (database, store, clock):
            clock.at = saved.updated_at + timedelta(seconds=1)
            async with coordinator(database, clock, ticks, current, peer) as (service, _):
                result = await service.run_once()
            assert (result.examined, result.reported, result.restored) == (1, 0, 1)
            assert not peer.posts and (await counts(database))[1] == 0

    asyncio.run(run())


def test_two_database_compositions_preflight_then_only_one_claims_and_posts(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, _, clock, ticks, current, _, peer, _, _, _, _, _, _ = values
            async with runtime(isolated_operation_storage) as (second_database, _, _):
                async with coordinator(database, clock, ticks, current, peer) as (first, http):
                    second = LogDebugRecoveryCoordinator(
                        second_database, http, asyncio.Semaphore(2), lambda: current[0], clock=clock
                    )
                    ready = asyncio.Event()
                    arrived = 0
                    for service in (first, second):
                        claim = service._recovery.claim

                        def guarded(original):
                            async def both(*args, **kwargs):
                                nonlocal arrived
                                arrived += 1
                                if arrived == 2:
                                    ready.set()
                                async with asyncio.timeout(5):
                                    await ready.wait()
                                return await original(*args, **kwargs)

                            return both

                        service._recovery.claim = guarded(claim)
                    async with asyncio.timeout(15):
                        results = await asyncio.gather(first.run_once(), second.run_once())
            assert (
                sum(result.reported for result in results) == sum(result.restored for result in results) == 1
            )
            assert len(peer.posts) == 1 and (await counts(database))[1] == 0

    asyncio.run(run())


def test_cancelled_pass_after_native_intent_preserves_unknown_duty_and_does_not_replay(
    isolated_operation_storage,
):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, store, clock, ticks, current, _, peer, _, record, _, _, _, _ = values
            started = asyncio.Event()

            async def waiting(*args):
                started.set()
                await asyncio.Event().wait()

            peer.on_post = waiting
            async with coordinator(database, clock, ticks, current, peer) as (service, _):
                task = asyncio.create_task(service.run_once())
                try:
                    async with asyncio.timeout(5):
                        await started.wait()
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                    saved = await store.owned(
                        Actor(record.portal, record.username), record.id, confirm=lambda: None
                    )
                    assert saved.state == "restore_recheck" and (await counts(database))[1] == 1
                    assert (await service.run_once()).examined == 0 and len(peer.posts) == 1
                finally:
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_failed_private_read_waits_for_durable_backoff_then_can_restore(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, _, clock, ticks, current, _, peer, _, _, _, _, _, _ = values
            failed = False

            async def advancing(request):
                nonlocal failed
                clock.at += timedelta(milliseconds=1)
                ticks[0] += 0.001
                if not failed and request.url.path.endswith("/logs/settings"):
                    failed = True
                    raise httpx.ConnectError("private connection detail", request=request)
                return await peer(request)

            async with httpx.AsyncClient(transport=httpx.MockTransport(advancing)) as http:
                service = LogDebugRecoveryCoordinator(
                    database, http, asyncio.Semaphore(2), lambda: current[0], clock=clock
                )
                assert (await service.run_once()).check_failed == 1 and not peer.posts
                async with database.transaction() as session:
                    progress = (await session.execute(select(checks))).one()
                    assert progress.failure_count == 1 and progress.block_reason is None
                    assert progress.next_check_at == progress.updated_at + timedelta(seconds=60)
                contacts = len(peer.contacts)
                assert (await service.run_once()).examined == 0 and len(peer.contacts) == contacts
                clock.at = progress.next_check_at
                ticks[0] += 60
                result = await service.run_once()
                assert result.restored == result.reported == 1 and len(peer.posts) == 1

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["preflight", "native_restore"])
def test_duty_deadline_records_backoff_before_intent_or_unknown_after_intent(
    isolated_operation_storage, monkeypatch, stage
):
    monkeypatch.setattr(LogDebugRecoveryCoordinator, "ITEM_SECONDS", 0.5)

    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, store, clock, ticks, current, _, peer, _, record, _, _, _, _ = values

            async def advancing(request):
                clock.at += timedelta(milliseconds=1)
                ticks[0] += 0.001
                if stage == "preflight" and request.url.path.endswith("/logs/settings"):
                    await asyncio.Event().wait()
                return await peer(request)

            async def stalled_post(*args):
                await asyncio.Event().wait()

            if stage == "native_restore":
                peer.on_post = stalled_post
            async with httpx.AsyncClient(transport=httpx.MockTransport(advancing)) as http:
                service = LogDebugRecoveryCoordinator(
                    database, http, asyncio.Semaphore(2), lambda: current[0], clock=clock
                )
                async with asyncio.timeout(3):
                    result = await service.run_once()
            saved = await store.owned(ALICE, record.id, confirm=lambda: None)
            if stage == "preflight":
                assert result.check_failed == 1 and result.unresolved == 0 and not peer.posts
                assert saved == record
                async with database.transaction() as session:
                    progress = (await session.execute(select(checks))).one()
                    assert progress.failure_count == 1 and progress.block_reason is None
                    assert progress.next_check_at == progress.updated_at + timedelta(seconds=60)
            else:
                assert result.unresolved == 1 and result.check_failed == 0 and len(peer.posts) == 1
                assert saved.state == "restore_recheck"
                async with database.transaction() as session:
                    assert (
                        "restore_unknown" in (await session.execute(select(events.c.stage))).scalars().all()
                    )
            assert (await counts(database))[1] == 1

    asyncio.run(run())
