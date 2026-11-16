"""Fresh native evidence, conflicts and terminal lock release in real migrated storage."""

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.monitoring.logs.log_debug_identity import LogDebugSourceSnapshot
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import StorageUnavailable
from app.storage.schema import log_debug_events as events
from tests.test_log_debug_storage import ALICE, AT, DIRECTORY, SESSION, confirm, counts, inspection, runtime


async def pending(store, clock, outcome="reported"):
    capture = inspection()
    preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
    await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
    receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
    record = await store.record_dispatch(receipt, outcome)
    clock.at += timedelta(seconds=1)
    return record, capture


def observed(capture, at=AT + timedelta(seconds=1), **changes):
    return replace(capture, baseline=capture.baseline.model_copy(update=changes), checked_at=at)


@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_only_fresh_matching_fine_is_active_and_never_extends_deadline(isolated_operation_storage, outcome):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock, outcome)
            clock.at += timedelta(minutes=16)
            evidence = await store.reconcile(
                ALICE, record.id, record.version, observed(capture, clock.at, level="FINE"), confirm=confirm
            )
            assert evidence.record.state == "active" and evidence.comparison.current_level == "FINE"
            assert evidence.checked_at == clock.at and evidence.record.restore_due_at == record.restore_due_at
            assert evidence.record.restore_due_at < clock.at and await counts(database) == (1, 1, 4)
            with pytest.raises(OperationsError):
                await store.begin_dispatch(ALICE, record.id, SESSION, capture, confirm=confirm)
            assert (await store.owned(ALICE, record.id, confirm=confirm)) == evidence.record

    asyncio.run(run())


def test_original_settings_confirmation_releases_target_atomically_and_survives_restart(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock)
            result = await store.reconcile(
                ALICE, record.id, record.version, observed(capture), confirm=confirm
            )
            assert result.record.state == "restored" and result.comparison.current_level == "OFF"
            assert await counts(database) == (1, 0, 4)
            async with database.transaction() as sql:
                assert "baseline_confirmed" in (await sql.execute(select(events.c.stage))).scalars().all()
        async with runtime(isolated_operation_storage) as (database, store, _):
            assert (await store.owned(ALICE, record.id, confirm=confirm)).state == "restored"
            newer = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            await store.reserve(ALICE, newer.id, SESSION, capture, confirm=confirm)
            assert await counts(database) == (2, 1, 5)

    asyncio.run(run())


@pytest.mark.parametrize("drift", ["level", "directory", "retention", "source", "organization"])
def test_external_drift_is_conflict_never_releases_or_overwrites_and_fresh_baseline_resolves(
    isolated_operation_storage, drift
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock)
            current = observed(capture, level="FINE")
            if drift == "level":
                current = observed(capture, level="DEBUG")
            elif drift == "directory":
                current = observed(capture, level="FINE", log_dir=DIRECTORY + "-external")
            elif drift == "retention":
                current = observed(capture, level="FINE", max_log_file_age_days=9)
            elif drift == "source":
                current = replace(inspection("hosting"), checked_at=clock.at)
            else:
                current = replace(
                    current,
                    identity=LogDebugSourceSnapshot(
                        **{**capture.identity.model_dump(), "identity_digest": "b" * 64}
                    ),
                )
            result = await store.reconcile(ALICE, record.id, record.version, current, confirm=confirm)
            assert result.record.state == "conflict" and await counts(database) == (1, 1, 4)
            assert (
                result.comparison.current_level is None
                if drift in ("source", "organization")
                else result.comparison.current_level == current.baseline.level
            )
            newer = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            with pytest.raises(OperationsError) as busy:
                await store.reserve(ALICE, newer.id, SESSION, capture, confirm=confirm)
            assert busy.value.code == "LOG_DEBUG_TARGET_BUSY"
            clock.at += timedelta(seconds=1)
            restored = await store.reconcile(
                ALICE, record.id, result.record.version, observed(capture, clock.at), confirm=confirm
            )
            assert restored.record.state == "restored" and await counts(database) == (2, 0, 5)

    asyncio.run(run())


@pytest.mark.parametrize(
    "when", [AT - timedelta(seconds=1), AT, AT + timedelta(seconds=2), AT.replace(tzinfo=None), None]
)
def test_stale_future_naive_or_missing_read_time_cannot_release_lock(isolated_operation_storage, when):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock)
            with pytest.raises(OperationsError) as error:
                await store.reconcile(
                    ALICE, record.id, record.version, replace(capture, checked_at=when), confirm=confirm
                )
            assert error.value.code == "LOG_DEBUG_RECHECK_STALE" and await counts(database) == (1, 1, 3)

    asyncio.run(run())


def test_old_capture_and_inflight_dispatch_are_not_terminal_proof(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            record = await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            with pytest.raises(OperationsError):
                await store.reconcile(ALICE, preview.id, receipt.dispatch_version, capture, confirm=confirm)
            record = await store.record_dispatch(receipt, "unknown")
            clock.at += timedelta(seconds=91)
            with pytest.raises(OperationsError):
                await store.reconcile(ALICE, record.id, record.version, capture, confirm=confirm)
            assert await counts(database) == (1, 1, 3)

    asyncio.run(run())


def test_other_actor_and_stale_version_cannot_reconcile(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock)
            for actor, version in (
                (Actor(ALICE.portal, "Alice"), record.version),
                (ALICE, record.version - 1),
                (ALICE, True),
            ):
                with pytest.raises(OperationsError):
                    await store.reconcile(actor, record.id, version, capture, confirm=confirm)
            assert await counts(database) == (1, 1, 3)

    asyncio.run(run())


def test_two_compositions_cannot_accept_competing_rechecks_for_one_version(isolated_operation_storage):
    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, clock),
            runtime(isolated_operation_storage) as (_, second, other_clock),
        ):
            record, capture = await pending(first, clock)
            other_clock.at = clock.at
            results = await asyncio.gather(
                first.reconcile(ALICE, record.id, record.version, observed(capture), confirm=confirm),
                second.reconcile(
                    ALICE, record.id, record.version, observed(capture, level="FINE"), confirm=confirm
                ),
                return_exceptions=True,
            )
            assert sum(isinstance(result, OperationsError) for result in results) == 1
            current = await first.owned(ALICE, record.id, confirm=confirm)
            assert current.version == record.version + 1 and (await counts(database))[2] == 4
            assert (await counts(database))[1] == (0 if current.state == "restored" else 1)

    asyncio.run(run())


def test_audit_failure_or_admission_revocation_rolls_back_terminal_state_and_release(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock)
            capture = observed(capture)
            calls = 0

            def revoked():
                nonlocal calls
                calls += 1
                if calls == 3:
                    raise OperationsError(403, "REVOKED", "Synthetic admission revoked.")

            with pytest.raises(OperationsError):
                await store.reconcile(ALICE, record.id, record.version, capture, confirm=revoked)
            assert await counts(database) == (1, 1, 3)
            assert (await store.owned(ALICE, record.id, confirm=confirm)) == record
            async with database._engine.begin() as sql:
                await sql.exec_driver_sql(
                    "CREATE TRIGGER refuse_recheck BEFORE INSERT ON log_debug_events BEGIN SELECT RAISE(ABORT, 'synthetic refusal'); END"
                )
            with pytest.raises(StorageUnavailable):
                await store.reconcile(ALICE, record.id, record.version, capture, confirm=confirm)
            assert await database.open() and await counts(database) == (1, 1, 3)
            assert (await store.owned(ALICE, record.id, confirm=confirm)) == record

    asyncio.run(run())


def test_cancellation_drains_terminal_unit_before_propagating(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock)
            capture = observed(capture)
            entered, release = asyncio.Event(), asyncio.Event()
            original = store._repository.reconcile

            async def held(*args):
                result = await original(*args)
                entered.set()
                await release.wait()
                return result

            store._repository.reconcile = held
            task = asyncio.create_task(
                store.reconcile(ALICE, record.id, record.version, capture, confirm=confirm)
            )
            try:
                async with asyncio.timeout(5):
                    await entered.wait()
                task.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert (await store.owned(ALICE, record.id, confirm=confirm)).state == "restored"
                assert await counts(database) == (1, 0, 4)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_already_fine_is_not_a_temporary_change_preview(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            with pytest.raises(OperationsError) as error:
                await store.create_preview(
                    ALICE, SESSION, observed(inspection(), level="FINE"), confirm=confirm
                )
            assert error.value.code == "LOG_DEBUG_ALREADY_FINE" and await counts(database) == (0, 0, 0)

    asyncio.run(run())


def test_unknown_dispatch_stays_unresolved_past_deadline_and_after_late_remote_apply(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock, "unknown")
            clock.at += timedelta(minutes=16)
            baseline = await store.reconcile(
                ALICE, record.id, record.version, observed(capture, clock.at), confirm=confirm
            )
            assert baseline.record.state == "needs_recheck" and not baseline.comparison.dispatch_settled
            assert baseline.comparison.current_level == "OFF" and await counts(database) == (1, 1, 4)
            # The remote request can still apply after a client timeout/cancel and old-level GET.
            clock.at += timedelta(seconds=1)
            late = await store.reconcile(
                ALICE,
                record.id,
                baseline.record.version,
                observed(capture, clock.at, level="FINE"),
                confirm=confirm,
            )
            assert late.record.state == "active" and not late.comparison.dispatch_settled
            assert late.record.restore_due_at == record.restore_due_at and await counts(database) == (1, 1, 5)
            # Even an externally restored baseline cannot prove the unsettled request has ended.
            clock.at += timedelta(seconds=1)
            still_pending = await store.reconcile(
                ALICE, record.id, late.record.version, observed(capture, clock.at), confirm=confirm
            )
            assert still_pending.record.state == "needs_recheck" and await counts(database) == (1, 1, 6)

    asyncio.run(run())


def test_fresh_read_expires_while_waiting_for_sql_admission(isolated_operation_storage, monkeypatch):
    async def run():
        from app.monitoring.logs import log_debug_repository
        from app.operations.job_store import lock_admission

        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await pending(store, clock)
            current = observed(capture, clock.at)
            entered = asyncio.Event()
            original = log_debug_repository.lock_admission

            async def announced(session):
                entered.set()
                await original(session)

            monkeypatch.setattr(log_debug_repository, "lock_admission", announced)
            async with database.transaction() as blocker:
                await lock_admission(blocker)
                task = asyncio.create_task(
                    store.reconcile(ALICE, record.id, record.version, current, confirm=confirm)
                )
                try:
                    async with asyncio.timeout(5):
                        await entered.wait()
                    clock.at += timedelta(seconds=91)
                except BaseException:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    raise
            try:
                with pytest.raises(OperationsError) as error:
                    await task
                assert error.value.code == "LOG_DEBUG_RECHECK_STALE" and await counts(database) == (1, 1, 3)
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
