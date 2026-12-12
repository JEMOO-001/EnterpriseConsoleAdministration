"""Opt-in worker lifecycle with migrated temporary storage and synthetic native HTTP."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_identity import LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_recovery_checks import LogDebugRecoveryCursor
from app.monitoring.logs.log_debug_recovery_coordinator import LogDebugRecoveryPass
from app.monitoring.logs.log_debug_recovery_store import LogDebugRecoveryStore
from app.monitoring.logs.log_debug_recovery_worker import LogDebugRecoveryWorker
from app.monitoring.sources import ServerAdmissionWitness
from app.operations.policy import OperationsError
from app.operations.runtime import operations_runtime
from app.operations.worker import Worker
from app.storage.database import Database, StorageUnavailable
from app.storage.location import DatabaseLocation
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from tests.test_log_debug_abandonment import reserved
from tests.test_log_debug_recovery_checks import snapshot
from tests.test_log_debug_recovery_models import RECOVERY_TOKEN, settings
from tests.test_log_debug_restorer import environment
from tests.test_log_debug_storage import ALICE, AT, SESSION, confirm, counts, inspection, runtime


@asynccontextmanager
async def worker(database, clock, ticks, current, peer, *, gate=None, tick_seconds=30):
    async def advancing(request):
        clock.at += timedelta(milliseconds=1)
        ticks[0] += 0.001
        return await peer(request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(advancing)) as http:
        service = LogDebugRecoveryWorker(
            database,
            http,
            gate or asyncio.Semaphore(2),
            lambda: current[0],
            clock=clock,
            tick_seconds=tick_seconds,
        )
        try:
            yield service
        finally:
            await service.stop()


async def no_contact(request):
    raise AssertionError("This worker must not contact a native target.")


async def first_owned_pass(service):
    await service.start()
    async with asyncio.timeout(3):
        while service._ready is None:
            await asyncio.sleep(0)


def test_readiness_requires_an_owned_initialized_loop_instead_of_a_manual_status(
    isolated_operation_storage,
    monkeypatch,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                assert (await service.pump()).state == "waiting"
                assert service.status.last_pass is not None and service._task is None
                with pytest.raises(OperationsError) as error:
                    service.require_ready()
                assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_READY" and error.value.status == 503
                entered, release = asyncio.Event(), asyncio.Event()
                original_run = service._run

                async def blocked_loop():
                    entered.set()
                    await release.wait()
                    await original_run()

                monkeypatch.setattr(service, "_run", blocked_loop)
                await service.start()
                with pytest.raises(OperationsError):
                    service.require_ready()
                async with asyncio.timeout(3):
                    await entered.wait()
                    assert (await service.pump()).state == "waiting"
                    with pytest.raises(OperationsError):
                        service.require_ready()
                    release.set()
                    await first_owned_pass(service)
                assert service.require_ready() is None
            async with worker(database, clock, [0.0], current, no_contact) as service:
                await service.start()
                # start has created its task, which has not yet had a chance to check storage.
                assert service._task is not None and service.status.last_checked is None
                with pytest.raises(OperationsError) as error:
                    service.require_ready()
                assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_READY"
                await first_owned_pass(service)
                assert service.require_ready() is None
                assert service.status.last_pass.examined == 0
                entered, release = asyncio.Event(), asyncio.Event()
                original = service._actions.expired_reservations

                async def held(*args, **kwargs):
                    records = await original(*args, **kwargs)
                    entered.set()
                    await release.wait()
                    return records

                monkeypatch.setattr(service._actions, "expired_reservations", held)
                pending = asyncio.create_task(service.pump())
                try:
                    async with asyncio.timeout(3):
                        await entered.wait()
                        assert service.status.state == "running"
                        assert service.require_ready() is None
                        release.set()
                        await pending
                finally:
                    release.set()
                    if not pending.done():
                        pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize(
    "tick_seconds,age,ready",
    [(30, 60, True), (30, 60.001, False), (100, 200, True), (100, 200.001, False), (30, -0.001, False)],
)
def test_readiness_uses_an_aware_recent_success_with_the_configured_tick_window(
    isolated_operation_storage, tick_seconds, age, ready
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            ticks = [100.0]
            clock.monotonic = lambda: ticks[0]
            async with worker(
                database, clock, ticks, current, no_contact, tick_seconds=tick_seconds
            ) as service:
                await first_owned_pass(service)
                clock.at = service.status.last_checked + timedelta(seconds=age)
                ticks[0] += max(0, age)
                if ready:
                    assert service.require_ready() is None
                else:
                    with pytest.raises(OperationsError) as error:
                        service.require_ready()
                    assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_READY"

    asyncio.run(run())


@pytest.mark.parametrize(
    "change", ["elapsed_with_wall_correction", "stale_then_corrected", "backwards", "nan", "infinity"]
)
def test_monotonic_age_and_invalidated_evidence_cannot_be_bypassed_by_correcting_wall_time(
    isolated_operation_storage, change
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            ticks = [100.0]
            clock.monotonic = lambda: ticks[0]
            async with worker(database, clock, ticks, current, no_contact) as service:
                await first_owned_pass(service)
                checked = service._ready.checked_at
                if change == "elapsed_with_wall_correction":
                    ticks[0] += 61
                    clock.at = checked + timedelta(seconds=61)
                    # Correcting wall time hides the elapsed age from a wall-only fence.
                    clock.at = checked + timedelta(seconds=1)
                elif change == "stale_then_corrected":
                    clock.at = checked + timedelta(seconds=61)
                else:
                    ticks[0] = {"backwards": 99.0, "nan": float("nan"), "infinity": float("inf")}[change]
                with pytest.raises(OperationsError) as error:
                    service.require_ready()
                assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_READY" and service._ready is None
                clock.at = checked + timedelta(seconds=1)
                ticks[0] = 162.0 if change == "elapsed_with_wall_correction" else 101.0
                with pytest.raises(OperationsError) as error:
                    service.require_ready()
                assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_READY"
                await service.stop()
                await first_owned_pass(service)
                assert service.require_ready() is None

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["cancelling", "dead", "stopped", "failed", "naive"])
def test_an_observed_pass_does_not_override_task_liveness_failure_or_invalid_time(
    isolated_operation_storage, monkeypatch, phase
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                await first_owned_pass(service)
                if phase in ("cancelling", "dead"):
                    service._task.cancel()
                    if phase == "dead":
                        await asyncio.gather(service._task, return_exceptions=True)
                    assert service.status.state == "waiting"
                elif phase == "stopped":
                    await service.stop()
                elif phase == "failed":

                    async def unavailable(*args, **kwargs):
                        raise StorageUnavailable()

                    monkeypatch.setattr(service._actions, "expired_reservations", unavailable)
                    assert (await service.pump()).state == "storage_unavailable"
                else:
                    service._ready = replace(service._ready, checked_at=clock.at.replace(tzinfo=None))
                with pytest.raises(OperationsError) as error:
                    service.require_ready()
                assert error.value.code in ("LOG_DEBUG_RECOVERY_NOT_READY", "LOG_DEBUG_RECOVERY_UNAVAILABLE")

    asyncio.run(run())


def test_ready_loop_rechecks_current_worker_tenant_and_recovery_configuration_without_sql(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                await first_owned_pass(service)
                configured = current[0]

                def unexpected(*args, **kwargs):
                    raise AssertionError("Readiness must not perform SQL or native checks.")

                monkeypatch.setattr(database, "transaction", unexpected)
                current[0] = configured.model_copy(
                    update={"log_debug_enabled": False, "log_debug_grants": []}
                )
                assert service.require_ready() is None
                for change in (
                    {"log_debug_recovery_worker_enabled": False},
                    {"portal_url": "https://other.example/portal"},
                    {"log_debug_recovery": None},
                ):
                    current[0] = configured.model_copy(update=change)
                    with pytest.raises(OperationsError):
                        service.require_ready()
                current[0] = configured
                with pytest.raises(OperationsError):
                    service.require_ready()

    asyncio.run(run())


@pytest.mark.parametrize("change", ["stale", "rotated"])
def test_manual_pass_cannot_refresh_owned_evidence_or_admit_a_changed_recovery_configuration(
    isolated_operation_storage, change
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                await first_owned_pass(service)
                owned_at = service._ready.checked_at
                if change == "stale":
                    clock.at += timedelta(seconds=61)
                else:
                    configured = current[0].log_debug_recovery
                    current[0] = current[0].model_copy(
                        update={
                            "log_debug_recovery": configured.model_copy(
                                update={"expires_at": configured.expires_at + timedelta(minutes=1)}
                            )
                        }
                    )
                    with pytest.raises(OperationsError):
                        service.require_ready()
                    clock.at += timedelta(seconds=1)
                result = await service.pump()
                assert result.state == "waiting" and result.last_pass is not None
                assert result.last_checked > owned_at
                with pytest.raises(OperationsError) as error:
                    service.require_ready()
                assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_READY"
                # A genuinely new owned pass can establish evidence for the current configuration.
                await service.stop()
                await first_owned_pass(service)
                assert service.require_ready() is None
                assert service._ready.checked_at == clock.at
                assert service._ready.configuration == current[0].log_debug_recovery

    asyncio.run(run())


def test_recovery_rotation_during_an_owned_pass_withholds_readiness_until_a_coherent_pass(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                await first_owned_pass(service)
                await service.stop()
                original_select, original_pump = service._actions.expired_reservations, service.pump
                finished = asyncio.Event()

                async def rotated(*args, **kwargs):
                    configuration = current[0].log_debug_recovery
                    current[0] = current[0].model_copy(
                        update={
                            "log_debug_recovery": configuration.model_copy(
                                update={"expires_at": configuration.expires_at + timedelta(minutes=1)}
                            )
                        }
                    )
                    return await original_select(*args, **kwargs)

                async def observed():
                    result = await original_pump()
                    finished.set()
                    return result

                monkeypatch.setattr(service._actions, "expired_reservations", rotated)
                monkeypatch.setattr(service, "pump", observed)
                await service.start()
                async with asyncio.timeout(3):
                    await finished.wait()
                assert service.status.state == "waiting" and service.status.last_pass is not None
                with pytest.raises(OperationsError) as error:
                    service.require_ready()
                assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_READY" and service._ready is None
                await service.stop()
                monkeypatch.setattr(service._actions, "expired_reservations", original_select)
                await first_owned_pass(service)
                assert service.require_ready() is None

    asyncio.run(run())


def test_default_off_start_and_pump_create_no_task_sql_or_native_work(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings()]
            async with worker(database, clock, [0.0], current, no_contact) as service:

                def unexpected(*args, **kwargs):
                    raise AssertionError("Disabled recovery must not enter storage.")

                monkeypatch.setattr(database, "transaction", unexpected)
                await service.start()
                await service.start()
                assert service._task is None
                assert (await service.pump()).state == "disabled"
                assert service.status.last_pass is None and service.status.abandoned == 0
                with pytest.raises(OperationsError):
                    service.require_ready()

    asyncio.run(run())


def test_enabled_periodic_lifecycle_is_idempotent_and_serializes_explicit_pumps(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True, log_debug_recovery=None)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                entered, release = asyncio.Event(), asyncio.Event()
                calls, active, maximum = 0, 0, 0
                original = service._actions.expired_reservations

                async def held(*args, **kwargs):
                    nonlocal calls, active, maximum
                    calls += 1
                    active += 1
                    maximum = max(maximum, active)
                    try:
                        entered.set()
                        await release.wait()
                        return await original(*args, **kwargs)
                    finally:
                        active -= 1

                monkeypatch.setattr(service._actions, "expired_reservations", held)
                pending = None
                try:
                    await service.start()
                    owned = service._task
                    await service.start()
                    assert service._task is owned
                    async with asyncio.timeout(3):
                        await entered.wait()
                        pending = asyncio.create_task(service.pump())
                        await asyncio.sleep(0)
                        assert calls == 1 and not pending.done()
                        release.set()
                        assert (await pending).state == "recovery_unconfigured"
                    assert maximum == 1 and calls == 2
                    await service.stop()
                    await service.stop()
                    assert owned.done() and service._task is None and service.status.state == "stopped"
                finally:
                    release.set()
                    if pending is not None:
                        if not pending.done():
                            pending.cancel()
                        await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(run())


def test_unconfigured_recovery_still_cleans_four_expired_reservations_per_pass(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            for index in range(6):
                capture = inspection("hosting")
                identity = LogDebugSourceSnapshot.for_server(
                    TrustedTarget(ALICE.portal),
                    ServerAdmissionWitness(
                        "hosting",
                        "synthetic-org",
                        str(index),
                        f"https://gis.example/site{index}",
                        f"https://gis.example/site{index}/admin",
                    ),
                )
                capture = type(capture)(capture.baseline, identity, AT)
                preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
                await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            pending, capture = await reserved(store)
            receipt = await store.begin_dispatch(ALICE, pending.id, SESSION, capture, confirm=confirm)
            unknown = await store.record_dispatch(receipt, "unknown")
            clock.at = pending.expires_at
            current = [settings(log_debug_recovery_worker_enabled=True, log_debug_recovery=None)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                first = await service.pump()
                assert (
                    first.state == "recovery_unconfigured"
                    and first.abandoned == 4
                    and first.last_pass is None
                )
                assert (await counts(database))[1] == 3
                assert (await service.pump()).abandoned == 2 and (await counts(database))[1] == 1
                assert (await service.pump()).abandoned == 0
                assert await store.owned(ALICE, unknown.id, confirm=confirm) == unknown
                async with database.transaction() as sql:
                    states = (await sql.execute(select(actions.c.state))).scalars().all()
                    assert states.count("not_applied") == 6 and states.count("needs_recheck") == 1

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_restart_runs_local_cleanup_and_native_recovery_when_new_actions_are_disabled(
    isolated_operation_storage, source
):
    async def run():
        async with environment(isolated_operation_storage, source, create_claim=False) as values:
            _, _, _, ticks, current, browser, peer, _, record, _, _, _, _ = values
            assert not browser.live
        current[0] = settings(
            log_debug_recovery_worker_enabled=True, log_debug_enabled=False, log_debug_grants=[]
        )
        async with runtime(isolated_operation_storage) as (database, store, clock):
            # Use the other native target for a zero-intent reservation beside the original duty.
            cleanup, _ = await reserved(store, "hosting" if source == "Portal" else "Portal")
            clock.at = record.restore_due_at + timedelta(seconds=1)
            peer.contacts.clear()
            async with worker(database, clock, ticks, current, peer) as service:
                result = await service.pump()
                assert result.state == "waiting" and result.abandoned == 1
                assert (
                    result.last_pass.examined == result.last_pass.reported == result.last_pass.restored == 1
                )
                assert (await store.owned(ALICE, cleanup.id, confirm=confirm)).state == "not_applied"
                assert (await store.owned(ALICE, record.id, confirm=confirm)).state == "restored"
                assert (await counts(database))[1] == 0 and len(peer.posts) == 1
                contacts = len(peer.contacts)
                assert (await service.pump()).last_pass.examined == 0 and len(peer.contacts) == contacts
                rendered = repr(result) + result.model_dump_json()
                assert all(
                    value not in rendered
                    for value in (RECOVERY_TOKEN, record.id, cleanup.id, SESSION, "next_cursor")
                )
                with pytest.raises(ValueError):
                    result.abandoned = 4

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["storage", "unexpected"])
def test_fixed_cutoff_cursor_is_private_and_resets_after_page_completion_or_failure(
    isolated_operation_storage, failure
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            current = [settings(log_debug_recovery_worker_enabled=True)]
            cursor = LogDebugRecoveryCursor(cutoff=AT, due_at=AT, action_id="f" * 32)

            class Pages:
                def __init__(self):
                    self.received = []

                async def run_once(self, after):
                    self.received.append(after)
                    if len(self.received) == 1:
                        return LogDebugRecoveryPass(
                            configured=True,
                            examined=4,
                            reported=1,
                            restored=0,
                            unresolved=4,
                            next_cursor=cursor,
                        )
                    if len(self.received) == 2:
                        raise StorageUnavailable() if failure == "storage" else RuntimeError(RECOVERY_TOKEN)
                    return LogDebugRecoveryPass(configured=True)

            pages = Pages()
            async with worker(database, clock, [0.0], current, no_contact) as service:
                service._coordinator = pages
                first = await service.pump()
                assert first.last_pass.reported == 1 and first.last_pass.restored == 0
                assert "f" * 32 not in first.model_dump_json() and "cursor" not in first.model_dump_json()
                clock.at += timedelta(seconds=30)
                failed = await service.pump()
                assert failed.state == ("storage_unavailable" if failure == "storage" else "check_failed")
                assert RECOVERY_TOKEN not in failed.model_dump_json() + repr(failed)
                assert (await service.pump()).state == "waiting"
                assert (await service.pump()).state == "waiting"
                assert pages.received == [None, cursor, None, None]

    asyncio.run(run())


@pytest.mark.parametrize("change", ["disabled", "tenant"])
def test_current_flag_or_tenant_revocation_while_waiting_for_http_gate_withholds_contact(
    isolated_operation_storage, change
):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, store, clock, ticks, current, _, peer, _, record, _, _, _, _ = values
            current[0] = settings(log_debug_recovery_worker_enabled=True)
            enabled = current[0]
            peer.contacts.clear()
            before = await snapshot(database)

            class HeldGate(asyncio.Semaphore):
                def __init__(self):
                    super().__init__(0)
                    self.entered = asyncio.Event()

                async def acquire(self):
                    self.entered.set()
                    return await super().acquire()

            gate = HeldGate()
            async with worker(database, clock, ticks, current, peer, gate=gate) as service:
                task = asyncio.create_task(service.pump())
                try:
                    async with asyncio.timeout(3):
                        await gate.entered.wait()
                        current[0] = current[0].model_copy(
                            update={"log_debug_recovery_worker_enabled": False}
                            if change == "disabled"
                            else {"portal_url": "https://other.example/portal"}
                        )
                        gate.release()
                        result = await task
                    assert result.state == ("disabled" if change == "disabled" else "configuration_changed")
                    assert not peer.contacts and not peer.posts and (await counts(database))[1] == 1
                    assert await store.owned(ALICE, record.id, confirm=confirm) == record
                    assert await snapshot(database) == before
                    current[0] = enabled
                    resumed = await service.pump()
                    assert resumed.state == "waiting"
                    assert resumed.last_pass.restored == resumed.last_pass.reported == 1
                    assert len(peer.posts) == 1 and (await counts(database))[1] == 0
                finally:
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_flag_revocation_after_restore_intent_audits_unknown_without_a_native_post(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, store, clock, ticks, current, _, peer, _, record, _, _, _, _ = values
            current[0] = settings(log_debug_recovery_worker_enabled=True)
            enabled = current[0]
            peer.posts.clear()
            original = LogDebugRecoveryStore.begin_restore

            async def revoked_after_intent(self, *args, **kwargs):
                receipt = await original(self, *args, **kwargs)
                current[0] = enabled.model_copy(update={"log_debug_recovery_worker_enabled": False})
                return receipt

            monkeypatch.setattr(LogDebugRecoveryStore, "begin_restore", revoked_after_intent)
            async with worker(database, clock, ticks, current, peer) as service:
                result = await service.pump()
                assert result.state == "disabled" and not peer.posts
                saved = await store.owned(ALICE, record.id, confirm=confirm)
                assert saved.state == "restore_recheck" and (await counts(database))[1] == 1
                async with database.transaction() as sql:
                    stages = (await sql.execute(select(events.c.stage))).scalars().all()
                    assert stages.count("restore_dispatching") == stages.count("restore_unknown") == 1
                    assert "restore_check_failed" not in stages and "restore_manual_required" not in stages
                current[0] = enabled
                resumed = await service.pump()
                assert resumed.last_pass.examined == 0 and not peer.posts
                assert await store.owned(ALICE, record.id, confirm=confirm) == saved

    asyncio.run(run())


def test_stop_drains_queued_pumps_and_withholds_restart_until_all_stop_callers_finish(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            clock.at = record.expires_at
            current = [settings(log_debug_recovery_worker_enabled=True, log_debug_recovery=None)]
            async with worker(database, clock, [0.0], current, no_contact) as service:
                entered, cancelled, release, restarted = (asyncio.Event() for _ in range(4))
                original = service._actions.expired_reservations
                calls = 0

                async def held(*args, **kwargs):
                    nonlocal calls
                    result = await original(*args, **kwargs)
                    calls += 1
                    if calls == 1:
                        entered.set()
                        try:
                            await release.wait()
                        except asyncio.CancelledError:
                            cancelled.set()
                            await release.wait()
                            raise
                    else:
                        restarted.set()
                    return result

                monkeypatch.setattr(service._actions, "expired_reservations", held)
                active = asyncio.create_task(service.pump())
                queued = []
                late = []
                stopping = repeated = None
                try:
                    async with asyncio.timeout(3):
                        await entered.wait()
                        queued = [asyncio.create_task(service.pump()) for _ in range(3)]
                        await asyncio.sleep(0)
                        assert len(service._pump_tasks) == 4
                        stopping = asyncio.create_task(service.stop())
                        await cancelled.wait()
                        repeated = asyncio.create_task(service.stop())
                        await asyncio.sleep(0)
                        await service.start()
                        assert service._task is None and service._stop_callers == 2
                        results = await asyncio.gather(*queued, return_exceptions=True)
                        assert all(isinstance(result, asyncio.CancelledError) for result in results)
                        assert calls == 1
                        # Calls arriving after stop's snapshot must not join the held queue.
                        late = [asyncio.create_task(service.pump()) for _ in range(3)]
                        late_results = await asyncio.gather(*late)
                        assert all(result.state == "stopped" for result in late_results)
                        assert calls == 1
                        release.set()
                        await asyncio.gather(stopping, repeated)
                        assert active.done() and not service._pump_tasks and service._stop_callers == 0
                        await asyncio.gather(active, return_exceptions=True)
                        assert await store.owned(ALICE, record.id, confirm=confirm) == record
                        await service.start()
                        await restarted.wait()
                        # The restarted pass alone can complete the still-undispatched reservation.
                        while service.status.state == "running":
                            await asyncio.sleep(0)
                        assert calls == 2 and service.status.state == "recovery_unconfigured"
                        assert service.status.abandoned == 1
                        assert (await store.owned(ALICE, record.id, confirm=confirm)).state == "not_applied"
                        await service.stop()
                        assert service._task is None and not service._pump_tasks
                finally:
                    release.set()
                    for task in (active, *queued, *late, stopping, repeated):
                        if task is not None:
                            if not task.done():
                                task.cancel()
                            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["periodic", "manual"])
def test_stop_cancels_native_work_once_and_drains_outcome_even_when_stop_caller_is_cancelled(
    isolated_operation_storage, monkeypatch, mode
):
    async def run():
        async with environment(isolated_operation_storage, create_claim=False) as values:
            database, store, clock, ticks, current, _, peer, _, record, _, _, _, _ = values
            current[0] = settings(log_debug_recovery_worker_enabled=True)
            sent, recorded, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

            async def stalled(request, fields):
                sent.set()
                await asyncio.Event().wait()

            peer.on_post = stalled
            original = LogDebugRecoveryStore.record_restore

            async def held(self, receipt, outcome):
                result = await original(self, receipt, outcome)
                recorded.set()
                await release.wait()
                return result

            monkeypatch.setattr(LogDebugRecoveryStore, "record_restore", held)
            async with worker(database, clock, ticks, current, peer) as service:
                owned = stopping = repeated = None
                try:
                    if mode == "periodic":
                        await service.start()
                        owned = service._task
                    else:
                        owned = asyncio.create_task(service.pump())
                    async with asyncio.timeout(3):
                        await sent.wait()
                        stopping = asyncio.create_task(service.stop())
                        await recorded.wait()
                        stopping.cancel()
                        repeated = asyncio.create_task(service.stop())
                        await asyncio.sleep(0)
                        assert not stopping.done() and not owned.done()
                        release.set()
                        with pytest.raises(asyncio.CancelledError):
                            await stopping
                        await repeated
                    assert owned.done() and service.status.state == "stopped" and service._task is None
                    await asyncio.gather(owned, return_exceptions=True)
                    current_record = await store.owned(ALICE, record.id, confirm=confirm)
                    assert current_record.state == "restore_recheck" and (await counts(database))[1] == 1
                    async with database.transaction() as sql:
                        audit = (
                            (
                                await sql.execute(
                                    select(events.c.stage).where(events.c.stage.like("restore_%"))
                                )
                            )
                            .scalars()
                            .all()
                        )
                        assert audit.count("restore_dispatching") == audit.count("restore_unknown") == 1
                    assert len(peer.posts) == 1
                finally:
                    release.set()
                    for task in (stopping, repeated, owned):
                        if task is not None:
                            if not task.done():
                                task.cancel()
                            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("start_failure", [False, True])
def test_actual_runtime_default_off_and_failed_start_drain_recovery_then_jobs_then_database(
    isolated_operation_storage, monkeypatch, start_failure
):
    async def run():
        order = []
        original_start = LogDebugRecoveryWorker.start
        original_recovery_stop = LogDebugRecoveryWorker.stop
        original_jobs_stop = Worker.stop
        original_close = Database.close

        async def start(self):
            if start_failure:
                raise RuntimeError("Synthetic recovery startup failure.")
            await original_start(self)

        async def recovery_stop(self):
            await original_recovery_stop(self)
            assert (await self._database.status()).available
            order.append("recovery")

        async def jobs_stop(self):
            await original_jobs_stop(self)
            assert (await self._database.status()).available
            order.append("jobs")

        async def close(self):
            assert order == ["recovery", "jobs"]
            await original_close(self)
            order.append("database")

        monkeypatch.setattr(LogDebugRecoveryWorker, "start", start)
        monkeypatch.setattr(LogDebugRecoveryWorker, "stop", recovery_stop)
        monkeypatch.setattr(Worker, "stop", jobs_stop)
        monkeypatch.setattr(Database, "close", close)
        configured = settings(worker_enabled=False)

        async def enter(http):
            async with operations_runtime(
                configured,
                http,
                asyncio.Semaphore(1),
                location=DatabaseLocation.sqlite_file(isolated_operation_storage),
            ) as operations:
                assert not start_failure
                assert operations.log_debug_recovery.status.state == "disabled"
                assert operations.log_debug_recovery._task is None

        async with httpx.AsyncClient(transport=httpx.MockTransport(no_contact)) as http:
            if start_failure:
                with pytest.raises(RuntimeError, match="Synthetic recovery startup failure"):
                    await enter(http)
            else:
                await enter(http)
        assert order == ["recovery", "jobs", "database"]

    asyncio.run(run())
