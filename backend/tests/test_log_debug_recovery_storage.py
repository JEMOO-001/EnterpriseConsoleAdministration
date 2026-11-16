"""Recovery claims/intents against real migrated temporary SQLite; no native writes."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import delete, event, func, select, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.monitoring.logs.log_debug_baseline import LogDebugBaseline
from app.monitoring.logs.log_debug_identity import LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_debug_recovery_records import LogDebugRecoveryClaim, LogDebugRestoreReceipt
from app.monitoring.logs.log_debug_recovery_store import (
    MAX_RECOVERY_CLAIMS,
    RECOVERY_LEASE_SECONDS,
    LogDebugRecoveryStore,
)
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import StorageUnavailable
from app.storage.migrations import SchemaMigrator
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks
from app.storage.schema import log_debug_recovery as recovery
from app.storage.schema import metadata
from tests.test_log_debug_storage import ALICE, AT, PRIVATE, SESSION, confirm, inspection, runtime

EXECUTOR = Actor(ALICE.portal, "restore-admin")
OWNER = "1" * 32
OTHER_OWNER = "2" * 32


@asynccontextmanager
async def prepared(path, *, source="Portal", outcome="reported"):
    async with runtime(path) as (database, original, clock):
        capture = inspection(source)
        preview = await original.create_preview(ALICE, SESSION, capture, confirm=confirm)
        await original.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
        receipt = await original.begin_dispatch(ALICE, preview.id, SESSION, capture, confirm=confirm)
        clock.at = AT + timedelta(seconds=1)
        record = await original.record_dispatch(receipt, outcome)
        clock.at = record.restore_due_at
        yield database, original, LogDebugRecoveryStore(database, clock=clock), clock, record


def fresh(record, clock, *, level="FINE", changes=None):
    captured = inspection(record.source)
    baseline = LogDebugBaseline.from_native(
        record.source, {**captured.baseline.native_fields(level), **(changes or {})}
    )
    return replace(captured, baseline=baseline, checked_at=clock.at)


async def intent(store, record, clock):
    claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
    return claim, await store.begin_restore(claim, fresh(record, clock), confirm=confirm)


async def rows(database):
    async with database.transaction() as session:
        return (
            (await session.execute(select(recovery))).all(),
            (await session.execute(select(events))).all(),
            (await session.execute(select(func.count()).select_from(locks))).scalar_one(),
        )


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_private_claim_intent_and_late_audit_preserve_owner_lock_deadline_and_survive_reopen(
    isolated_operation_storage, source, outcome
):
    async def run():
        async with prepared(isolated_operation_storage, source=source) as (
            database,
            original,
            store,
            clock,
            record,
        ):
            claim, receipt = await intent(store, record, clock)
            assert isinstance(receipt, LogDebugRestoreReceipt)
            assert claim.record == record and claim.owner == OWNER and claim.generation == 1
            assert claim.executor == EXECUTOR and claim.lease_until == clock.at + timedelta(
                seconds=RECOVERY_LEASE_SECONDS
            )
            assert receipt.actor == ALICE and receipt.executor == EXECUTOR
            assert receipt.committed_at == clock.at and receipt.lease_until == claim.lease_until
            assert receipt.dispatch_version == record.version + 1
            assert claim.model_dump_json() == receipt.model_dump_json() == "{}"
            assert all(
                value not in repr(claim) + repr(receipt)
                for value in (SESSION, PRIVATE, ALICE.username, EXECUTOR.username)
            )
            restoring = await original.owned(ALICE, record.id, confirm=confirm)
            assert restoring.state == "restoring" and restoring.restore_due_at == record.restore_due_at
            clock.at = claim.lease_until + timedelta(minutes=5)
            result = await store.record_restore(receipt, outcome)
            assert result.state == "restore_recheck" and result.username == ALICE.username
            assert result.restore_due_at == record.restore_due_at
            claims, audit, locked = await rows(database)
            assert locked == 1 and claims[0].state == "restore_recheck"
            assert [row.stage for row in audit if row.executor is not None] == [
                "restore_claimed",
                "restore_dispatching",
                "restore_" + outcome,
            ]
            assert all(row.executor == EXECUTOR.username for row in audit if row.stage.startswith("restore_"))
            with pytest.raises(OperationsError):
                await store.record_restore(receipt, outcome)
        async with runtime(isolated_operation_storage) as (database, original, clock):
            assert await original.owned(ALICE, record.id, confirm=confirm) == result
            clock.at = receipt.lease_until + timedelta(days=1)
            recovered = LogDebugRecoveryStore(database, clock=clock)
            with pytest.raises(OperationsError):
                await recovered.claim(result, OTHER_OWNER, EXECUTOR, confirm=confirm)
            assert (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["claim", "begin", "finish"])
def test_backward_clock_does_not_revive_or_complete_a_recovery_claim(isolated_operation_storage, phase):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            receipt = None
            if phase == "finish":
                receipt = await store.begin_restore(claim, fresh(record, clock), confirm=confirm)
            clock.at -= timedelta(seconds=1)
            with pytest.raises(OperationsError) as error:
                if phase == "claim":
                    await store.claim(record, OTHER_OWNER, EXECUTOR, confirm=confirm)
                elif phase == "begin":
                    await store.begin_restore(claim, fresh(record, clock), confirm=confirm)
                else:
                    await store.record_restore(receipt, "reported")
            assert error.value.code == "LOG_DEBUG_CLOCK_CHANGED"
            assert (await original.owned(ALICE, record.id, confirm=confirm)).state == (
                "restoring" if phase == "finish" else "needs_recheck"
            )
            assert (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["begin", "finish"])
def test_missing_physical_lock_refuses_recovery_without_erasing_the_action(isolated_operation_storage, phase):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            receipt = None
            if phase == "finish":
                receipt = await store.begin_restore(claim, fresh(record, clock), confirm=confirm)
            async with database.transaction() as session:
                await session.execute(delete(locks))  # Synthetic corruption only.
            with pytest.raises(StorageUnavailable):
                if phase == "begin":
                    await store.begin_restore(claim, fresh(record, clock), confirm=confirm)
                else:
                    await store.record_restore(receipt, "reported")
            assert (await original.owned(ALICE, record.id, confirm=confirm)).state == (
                "restoring" if phase == "finish" else "needs_recheck"
            )
            assert (await rows(database))[0][0].state == ("restoring" if phase == "finish" else "claimed")

    asyncio.run(run())


@pytest.mark.parametrize("field", ["physical_key", "committed_at"])
def test_completion_is_bound_to_physical_target_and_exact_committed_intent(isolated_operation_storage, field):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, store, clock, record):
            _, receipt = await intent(store, record, clock)
            forged = LogDebugRestoreReceipt.model_validate(
                {
                    **receipt.__dict__,
                    field: "f" * 64
                    if field == "physical_key"
                    else receipt.committed_at + timedelta(seconds=1),
                }
            )
            with pytest.raises(OperationsError):
                await store.record_restore(forged, "reported")
            assert (await rows(database))[0][0].state == "restoring" and (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "change", [{"generation": 0}, {"owner": PRIVATE}, {"executor": "\x00invalid"}, {"state": "unknown"}]
)
def test_corrupt_stored_recovery_facts_refuse_reads_and_keep_the_duty(isolated_operation_storage, change):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, store, clock, record):
            claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            async with database.transaction() as session:
                await session.execute(
                    update(recovery).where(recovery.c.action_id == record.id).values(**change)
                )
            with pytest.raises(StorageUnavailable) as error:
                await store.begin_restore(claim, fresh(record, clock), confirm=confirm)
            assert PRIVATE not in str(error.value) and (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize("check", [3, 4])
def test_revoked_recovery_admission_withholds_intent_receipt_before_or_after_commit(
    isolated_operation_storage, check
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            calls = 0

            def revoked():
                nonlocal calls
                calls += 1
                if calls == check:
                    raise OperationsError(403, "TEST_REVOKED", "Recovery admission ended.")

            with pytest.raises(OperationsError):
                await store.begin_restore(claim, fresh(record, clock), confirm=revoked)
            current = await original.owned(ALICE, record.id, confirm=confirm)
            assert current.state == ("needs_recheck" if check == 3 else "restoring")
            assert len((await rows(database))[1]) == (4 if check == 3 else 5)
            assert (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["refused", "unknown"])
def test_original_refusal_or_uncertainty_never_admits_an_automatic_restoration(
    isolated_operation_storage, outcome
):
    async def run():
        async with prepared(isolated_operation_storage, outcome=outcome) as (database, _, store, _, record):
            with pytest.raises(OperationsError) as error:
                await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_RECOVERY_DISPATCH_UNSETTLED"
            claims, audit, locked = await rows(database)
            assert claims == [] and len(audit) == 3 and locked == 1

    asyncio.run(run())


def test_deadline_and_conflict_must_not_be_bypassed(isolated_operation_storage):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            clock.at -= timedelta(seconds=1)
            with pytest.raises(OperationsError) as error:
                await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_RECOVERY_NOT_DUE"
            conflict = await original.reconcile(
                ALICE,
                record.id,
                record.version,
                fresh(record, clock, level="WARNING"),
                confirm=confirm,
            )
            clock.at = record.restore_due_at
            with pytest.raises(OperationsError):
                await store.claim(conflict.record, OWNER, EXECUTOR, confirm=confirm)
            assert (await rows(database))[0] == [] and (await rows(database))[2] == 1

    asyncio.run(run())


def test_competing_compositions_commit_one_claim_and_expired_generations_are_bounded(
    isolated_operation_storage,
):
    async def run():
        async with (
            prepared(isolated_operation_storage) as (database, _, first, clock, record),
            runtime(isolated_operation_storage) as (other_database, _, other_clock),
        ):
            other_clock.at = clock.at
            second = LogDebugRecoveryStore(other_database, clock=other_clock)
            results = await asyncio.gather(
                first.claim(record, OWNER, EXECUTOR, confirm=confirm),
                second.claim(record, OTHER_OWNER, EXECUTOR, confirm=confirm),
                return_exceptions=True,
            )
            claims = [value for value in results if isinstance(value, LogDebugRecoveryClaim)]
            assert len(claims) == 1
            assert len([value for value in results if isinstance(value, OperationsError)]) == 1
            stale = claims[0]
            for generation in range(2, MAX_RECOVERY_CLAIMS + 1):
                clock.at = stale.lease_until
                latest = await first.claim(record, OWNER, EXECUTOR, confirm=confirm)
                assert latest.generation == generation
                with pytest.raises(OperationsError):
                    await first.begin_restore(stale, fresh(record, clock), confirm=confirm)
                stale = latest
            clock.at = stale.lease_until
            with pytest.raises(OperationsError) as error:
                await first.claim(record, OWNER, EXECUTOR, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_RECOVERY_CLAIM_LIMIT"
            assert (await rows(database))[0][0].generation == MAX_RECOVERY_CLAIMS
            assert (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["begin", "finish"])
@pytest.mark.parametrize(
    "field", ["owner", "generation", "executor", "lease_until", "version", "original_owner"]
)
def test_claim_and_receipt_cannot_change_worker_executor_original_owner_or_version(
    isolated_operation_storage, phase, field
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            capability = claim
            if phase == "finish":
                capability = await store.begin_restore(claim, fresh(record, clock), confirm=confirm)
            values = {**capability.__dict__}
            if field == "owner":
                values[field] = OTHER_OWNER
            elif field == "generation":
                values[field] = 2
            elif field == "executor":
                values[field] = Actor(ALICE.portal, "different-admin")
            elif field == "lease_until":
                values[field] += timedelta(seconds=1)
            elif phase == "begin":
                values["record"] = LogDebugRecord.model_validate(
                    {
                        **record.__dict__,
                        **({"version": record.version + 1} if field == "version" else {"username": "bob"}),
                    }
                )
            else:
                values["dispatch_version" if field == "version" else "actor"] = (
                    capability.dispatch_version + 1 if field == "version" else Actor(ALICE.portal, "bob")
                )
            forged = type(capability).model_validate(values)
            with pytest.raises(OperationsError):
                if phase == "begin":
                    await store.begin_restore(forged, fresh(record, clock), confirm=confirm)
                else:
                    await store.record_restore(forged, "reported")
            assert (await original.owned(ALICE, record.id, confirm=confirm)).state == (
                "needs_recheck" if phase == "begin" else "restoring"
            )
            assert (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    ["same_time", "old", "future", "naive", "identity", "level", "directory", "retention", "report_count"],
)
def test_native_inspection_must_be_fresh_exact_fine_and_preserve_every_setting(
    isolated_operation_storage, change
):
    async def run():
        async with prepared(isolated_operation_storage, source="hosting") as (
            database,
            _,
            store,
            clock,
            record,
        ):
            claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            capture = fresh(record, clock)
            if change in ("same_time", "old", "future", "naive"):
                capture = replace(
                    capture,
                    checked_at={
                        "same_time": record.updated_at,
                        "old": clock.at - timedelta(seconds=91),
                        "future": clock.at + timedelta(seconds=1),
                        "naive": clock.at.replace(tzinfo=None),
                    }[change],
                )
            elif change == "identity":
                capture = replace(
                    capture,
                    identity=LogDebugSourceSnapshot.model_validate(
                        {
                            **capture.identity.model_dump(),
                            "identity_digest": "f" * 64,
                        }
                    ),
                )
            else:
                capture = fresh(
                    record,
                    clock,
                    changes={
                        "level": {"logLevel": "WARNING"},
                        "directory": {"logDir": "D:\\OtherLogs"},
                        "retention": {"maxLogFileAge": 1},
                        "report_count": {"maxErrorReportsCount": 1},
                    }[change],
                )
            with pytest.raises(OperationsError):
                await store.begin_restore(claim, capture, confirm=confirm)
            claims, audit, locked = await rows(database)
            assert claims[0].state == "claimed" and len(audit) == 4 and locked == 1

    asyncio.run(run())


def test_claim_expiring_during_real_sql_admission_cannot_commit_intent(
    isolated_operation_storage, monkeypatch
):
    import app.monitoring.logs.log_debug_recovery_store as module

    async def run():
        async with (
            prepared(isolated_operation_storage) as (database, _, store, clock, record),
            runtime(isolated_operation_storage) as (other_database, _, other_clock),
        ):
            claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            other_clock.at = clock.at
            second = LogDebugRecoveryStore(other_database, clock=other_clock)
            waiting, original_lock = asyncio.Event(), module.lock_admission

            async def announced(session):
                waiting.set()
                await original_lock(session)

            task = None
            try:
                async with database.transaction() as session:
                    await original_lock(session)
                    monkeypatch.setattr(module, "lock_admission", announced)
                    task = asyncio.create_task(
                        second.begin_restore(claim, fresh(record, clock), confirm=confirm)
                    )
                    async with asyncio.timeout(3):
                        await waiting.wait()
                    other_clock.at = claim.lease_until
                with pytest.raises(OperationsError) as error:
                    await task
                assert error.value.code == "LOG_DEBUG_RECOVERY_CLAIM_EXPIRED"
                assert (await rows(database))[0][0].state == "claimed"
                assert (await rows(database))[2] == 1
            finally:
                if task is not None:
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["claim", "begin", "finish"])
def test_failed_audit_rolls_back_claim_intent_or_completion(isolated_operation_storage, phase):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            claim = receipt = None
            if phase != "claim":
                claim = await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            if phase == "finish":
                receipt = await store.begin_restore(claim, fresh(record, clock), confirm=confirm)

            def refuse_audit(connection, cursor, statement, parameters, context, many):
                if statement.startswith("INSERT INTO log_debug_events"):
                    raise OperationalError(statement, parameters, RuntimeError("Synthetic audit refusal."))

            engine = database._engine.sync_engine
            event.listen(engine, "before_cursor_execute", refuse_audit)
            try:
                with pytest.raises(StorageUnavailable):
                    if phase == "claim":
                        await store.claim(record, OWNER, EXECUTOR, confirm=confirm)
                    elif phase == "begin":
                        await store.begin_restore(claim, fresh(record, clock), confirm=confirm)
                    else:
                        await store.record_restore(receipt, "reported")
            finally:
                event.remove(engine, "before_cursor_execute", refuse_audit)
            assert await database.open()
            current = await original.owned(ALICE, record.id, confirm=confirm)
            assert current.state == ("restoring" if phase == "finish" else "needs_recheck")
            claims, audit, locked = await rows(database)
            assert len(audit) == {"claim": 3, "begin": 4, "finish": 5}[phase] and locked == 1
            assert (claims[0].state if claims else None) == {
                "claim": None,
                "begin": "claimed",
                "finish": "restoring",
            }[phase]

    asyncio.run(run())


def test_completion_is_audit_only_after_revocation_and_cancellation_drains_owned_write(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            active = True

            def admitted():
                if not active:
                    raise OperationsError(403, "TEST_REVOKED", "Recovery admission ended.")

            claim = await store.claim(record, OWNER, EXECUTOR, confirm=admitted)
            receipt = await store.begin_restore(claim, fresh(record, clock), confirm=admitted)
            active = False
            clock.at = claim.lease_until + timedelta(days=1)
            entered, release = asyncio.Event(), asyncio.Event()
            original_write = store._record_restore

            async def held(*args):
                result = await original_write(*args)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(store, "_record_restore", held)
            task = asyncio.create_task(store.record_restore(receipt, "unknown"))
            try:
                async with asyncio.timeout(3):
                    await entered.wait()
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                current = await original.owned(ALICE, record.id, confirm=confirm)
                assert current.state == "restore_recheck" and (await rows(database))[2] == 1
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_lock_release_requires_both_dispatches_settled_and_fresh_original_baseline(
    isolated_operation_storage, outcome
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            _, receipt = await intent(store, record, clock)
            restoring = await original.owned(ALICE, record.id, confirm=confirm)
            clock.at += timedelta(seconds=1)
            with pytest.raises(OperationsError):
                await original.reconcile(
                    ALICE, record.id, restoring.version, fresh(record, clock, level="OFF"), confirm=confirm
                )
            completed = await store.record_restore(receipt, outcome)
            clock.at += timedelta(seconds=1)
            checked = await original.reconcile(
                ALICE,
                record.id,
                completed.version,
                fresh(record, clock, level="OFF"),
                confirm=confirm,
            )
            claims, _, locked = await rows(database)
            assert checked.record.state == ("needs_recheck" if outcome == "unknown" else "restored")
            assert locked == (1 if outcome == "unknown" else 0)
            assert claims[0].state == ("blocked" if outcome == "unknown" else "complete")
            if outcome == "unknown":
                clock.at += timedelta(days=1)
                again = await original.reconcile(
                    ALICE,
                    record.id,
                    checked.record.version,
                    fresh(record, clock, level="OFF"),
                    confirm=confirm,
                )
                assert again.record.state == "needs_recheck" and (await rows(database))[2] == 1

    asyncio.run(run())


@pytest.mark.parametrize("drift", [False, True])
def test_reported_restoration_still_fine_or_conflicted_never_creates_a_second_attempt(
    isolated_operation_storage, drift
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            _, receipt = await intent(store, record, clock)
            result = await store.record_restore(receipt, "reported")
            clock.at += timedelta(seconds=1)
            checked = await original.reconcile(
                ALICE,
                record.id,
                result.version,
                fresh(record, clock, changes={"maxLogFileAge": 1} if drift else None),
                confirm=confirm,
            )
            assert checked.record.state == ("conflict" if drift else "active")
            clock.at = receipt.lease_until + timedelta(days=1)
            with pytest.raises(OperationsError):
                await store.claim(checked.record, OTHER_OWNER, EXECUTOR, confirm=confirm)
            assert (await rows(database))[0][0].state == "blocked" and (await rows(database))[2] == 1

    asyncio.run(run())


def test_migration_refuses_unresolved_recovery_and_preserves_completed_prior_rows_on_reupgrade(
    isolated_operation_storage,
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, store, clock, record):
            _, receipt = await intent(store, record, clock)
            migrator = SchemaMigrator()
            with pytest.raises(RuntimeError, match="Resolve every temporary logging obligation"):
                async with database._engine.begin() as connection:
                    await connection.run_sync(
                        lambda sync: migrator.downgrade(sync, "0007_log_debug_obligations")
                    )
            completed = await store.record_restore(receipt, "reported")
            clock.at += timedelta(seconds=1)
            restored = await original.reconcile(
                ALICE,
                record.id,
                completed.version,
                fresh(record, clock, level="OFF"),
                confirm=confirm,
            )
            async with database._engine.begin() as connection:
                await connection.run_sync(lambda sync: migrator.downgrade(sync, "0007_log_debug_obligations"))
                assert (await connection.execute(select(func.count()).select_from(actions))).scalar_one() == 1
                await connection.run_sync(lambda sync: migrator.upgrade(sync))
                assert (
                    await connection.run_sync(
                        lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
                    )
                    == []
                )
            assert await original.owned(ALICE, record.id, confirm=confirm) == restored.record
            assert (await rows(database))[0] == [] and (await rows(database))[2] == 0

    asyncio.run(run())


def test_recovery_downgrade_checks_shared_admission_before_claims_and_refuses_offline(monkeypatch):
    module = SchemaMigrator()._scripts.get_revision("0008_log_debug_recovery").module
    statements, dropped = [], []

    class RecordingBind:
        def execute(self, statement):
            statements.append(statement)
            return SimpleNamespace(scalar_one=lambda: "work")

        def scalar(self, statement):
            statements.append(statement)
            return int("log_debug_recovery" in str(statement))

    monkeypatch.setattr(module.op, "get_context", lambda: SimpleNamespace(as_sql=False))
    monkeypatch.setattr(module.op, "get_bind", lambda: RecordingBind())
    monkeypatch.setattr(module.op, "drop_table", dropped.append)
    with pytest.raises(RuntimeError, match="Resolve every temporary logging obligation"):
        module.downgrade()
    assert len(statements) == 4 and dropped == []
    compiled = str(statements[0].compile(dialect=postgresql.dialect()))
    assert "admission_gates" in compiled and "FOR UPDATE" in compiled
    monkeypatch.setattr(module.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    with pytest.raises(RuntimeError, match="inspected before an online downgrade"):
        module.downgrade()
    assert len(statements) == 4
