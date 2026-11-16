"""Durable single-attempt intent and uncertain outcomes against real migrated SQLite."""

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import delete, select

from app.monitoring.logs.log_debug_identity import LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_records import LogDebugDispatchReceipt
from app.operations.policy import OperationsError
from app.storage.database import StorageUnavailable
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks
from tests.test_log_debug_storage import ALICE, AT, PRIVATE, SESSION, confirm, counts, inspection, runtime


async def reserved(store):
    capture = inspection()
    preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
    await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
    return preview, capture


@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_every_transport_outcome_requires_recheck_and_retains_original_lock_deadline(
    isolated_operation_storage, outcome
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            preview, capture = await reserved(store)
            receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert isinstance(receipt, LogDebugDispatchReceipt) and receipt.dispatch_version == 2
            assert SESSION not in receipt.model_dump_json() + repr(receipt)
            # Outcome audit remains possible after original admission/configuration ends.
            clock.at = AT + timedelta(minutes=16)
            result = await store.record_dispatch(receipt, outcome)
            assert result.state == "needs_recheck" and result.version == 3
            assert result.restore_due_at == AT + timedelta(minutes=15)
            assert await counts(database) == (1, 1, 3)
            async with database.transaction() as session:
                stages = (await session.execute(select(events.c.stage))).scalars().all()
                assert sorted(stages) == sorted(["reserved", "dispatching", outcome])
            with pytest.raises(OperationsError):
                await store.record_dispatch(receipt, outcome)
            with pytest.raises(OperationsError):
                await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
        async with runtime(isolated_operation_storage) as (database, store, _):
            reopened = await store.owned(ALICE, preview.id, confirm=confirm)
            assert reopened == result and await counts(database) == (1, 1, 3)

    asyncio.run(run())


def test_concurrent_compositions_can_commit_only_one_dispatch_intent(isolated_operation_storage):
    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, _),
            runtime(isolated_operation_storage) as (_, second, _),
        ):
            preview, capture = await reserved(first)
            results = await asyncio.gather(
                first.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm),
                second.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm),
                return_exceptions=True,
            )
            assert sum(isinstance(value, LogDebugDispatchReceipt) for value in results) == 1
            errors = [value for value in results if isinstance(value, OperationsError)]
            assert len(errors) == 1 and errors[0].code == "LOG_DEBUG_DISPATCH_ALREADY_CLAIMED"
            assert await counts(database) == (1, 1, 2)

    asyncio.run(run())


@pytest.mark.parametrize("delta", [120, 900])
def test_expired_reservation_cannot_begin_native_attempt(isolated_operation_storage, delta):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            preview, capture = await reserved(store)
            clock.at = AT + timedelta(seconds=delta)
            with pytest.raises(OperationsError) as error:
                await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_PREVIEW_EXPIRED"
            assert await counts(database) == (1, 1, 1)

    asyncio.run(run())


@pytest.mark.parametrize("check,expected", [(3, (1, 1, 1)), (4, (1, 1, 2))])
def test_revoked_admission_withholds_dispatch_receipt_before_or_after_commit(
    isolated_operation_storage, check, expected
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            calls = 0

            def revoked():
                nonlocal calls
                calls += 1
                if calls == check:
                    raise OperationsError(403, "TEST_REVOKED", "Original admission ended.")

            with pytest.raises(OperationsError) as error:
                await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=revoked)
            assert error.value.code == "TEST_REVOKED" and await counts(database) == expected

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["begin", "finish"])
def test_missing_physical_lock_refuses_transition_without_erasing_recovery_obligation(
    isolated_operation_storage, phase
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            receipt = None
            if phase == "finish":
                receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            async with database.transaction() as session:
                await session.execute(delete(locks))  # Synthetic corrupt storage only.
            with pytest.raises(StorageUnavailable):
                if receipt is None:
                    await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
                else:
                    await store.record_dispatch(receipt, "unknown")
            assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == (
                "reserved" if receipt is None else "dispatching"
            )
            assert await counts(database) == (1, 0, 1 if receipt is None else 2)

    asyncio.run(run())


@pytest.mark.parametrize(
    "change,code",
    [
        ({"username": "bob"}, "NOT_FOUND"),
        ({"session_ref": "b" * 64}, "NOT_FOUND"),
        ({"physical_key": "f" * 64}, "NOT_FOUND"),
        ({"dispatch_version": 3}, "LOG_DEBUG_DISPATCH_NOT_PENDING"),
    ],
)
def test_completion_receipt_is_bound_to_owner_session_target_and_dispatch_version(
    isolated_operation_storage, change, code
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            changed = LogDebugDispatchReceipt.model_validate({**receipt.__dict__, **change})
            with pytest.raises(OperationsError) as error:
                await store.record_dispatch(changed, "reported")
            assert error.value.code == code and await counts(database) == (1, 1, 2)

    asyncio.run(run())


def test_completion_audit_failure_rolls_back_state_and_keeps_dispatch_uncertain(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            async with database._engine.begin() as connection:
                await connection.exec_driver_sql(
                    "CREATE TRIGGER refuse_completion BEFORE INSERT ON log_debug_events BEGIN SELECT RAISE(ABORT, 'synthetic refusal'); END"
                )
            with pytest.raises(StorageUnavailable):
                await store.record_dispatch(receipt, "reported")
            assert await database.open()
            assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == "dispatching"
            assert await counts(database) == (1, 1, 2)

    asyncio.run(run())


def test_cancelled_completion_drains_audit_and_keeps_recovery_lock(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            entered, release = asyncio.Event(), asyncio.Event()
            original = store._repository.record_dispatch

            async def held(*args):
                result = await original(*args)
                entered.set()
                await release.wait()
                return result

            store._repository.record_dispatch = held
            task = asyncio.create_task(store.record_dispatch(receipt, "unknown"))
            try:
                async with asyncio.timeout(5):
                    await entered.wait()
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == "needs_recheck"
                assert await counts(database) == (1, 1, 3)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_unknown_upstream_outcome_text_is_never_stored(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            with pytest.raises(OperationsError) as error:
                await store.record_dispatch(receipt, PRIVATE)
            assert error.value.code == "LOG_DEBUG_INVALID_OUTCOME" and PRIVATE not in str(error.value)
            assert await counts(database) == (1, 1, 2)

    asyncio.run(run())


def test_fresh_identity_drift_refuses_dispatch_intent_and_preserves_reserved_obligation(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            fresh = replace(
                capture,
                identity=LogDebugSourceSnapshot.model_validate(
                    {**capture.identity.model_dump(), "identity_digest": "f" * 64}
                ),
            )
            with pytest.raises(OperationsError) as error:
                await store.begin_dispatch(ALICE, preview.id, SESSION, fresh, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_PREVIEW_DRIFT"
            assert await counts(database) == (1, 1, 1)
            assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == "reserved"

    asyncio.run(run())


def test_cancellation_after_dispatch_intent_commit_withholds_receipt_and_preserves_uncertainty(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            preview, capture = await reserved(store)
            entered, release = asyncio.Event(), asyncio.Event()
            original = store._repository.begin_dispatch

            async def held(*args):
                result = await original(*args)
                entered.set()
                await release.wait()
                return result

            store._repository.begin_dispatch = held
            task = asyncio.create_task(
                store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            )
            try:
                async with asyncio.timeout(5):
                    await entered.wait()
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == "dispatching"
                assert await counts(database) == (1, 1, 2)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["begin", "finish"])
def test_backward_clock_preserves_readable_dispatch_obligation(isolated_operation_storage, phase):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            preview, capture = await reserved(store)
            receipt = None
            if phase == "finish":
                receipt = await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
            clock.at = AT - timedelta(seconds=1)
            with pytest.raises(OperationsError) as error:
                if receipt is None:
                    await store.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
                else:
                    await store.record_dispatch(receipt, "unknown")
            assert error.value.code == "LOG_DEBUG_CLOCK_CHANGED"
            assert await counts(database) == (1, 1, 1 if receipt is None else 2)
            assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == (
                "reserved" if receipt is None else "dispatching"
            )

    asyncio.run(run())
