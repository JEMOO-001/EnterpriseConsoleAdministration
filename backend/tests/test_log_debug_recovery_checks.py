"""Finite due selection and durable check budgets against isolated migrated SQLite."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import delete, event, func, select, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_identity import LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_debug_recovery_checks import (
    LogDebugRecoveryCheckProgress,
    LogDebugRecoveryChecks,
    LogDebugRecoveryCursor,
)
from app.monitoring.logs.log_debug_recovery_store import LogDebugRecoveryStore
from app.monitoring.sources import ServerAdmissionWitness
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import StorageUnavailable
from app.storage.migrations import SchemaMigrator
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks
from app.storage.schema import log_debug_recovery as recovery
from app.storage.schema import log_debug_recovery_checks as checks
from app.storage.schema import metadata
from tests.test_log_debug_recovery_storage import EXECUTOR, OWNER, fresh, intent, prepared
from tests.test_log_debug_storage import ALICE, AT, PRIVATE, SESSION, confirm, inspection, runtime


async def snapshot(database):
    async with database.transaction() as session:
        return tuple(
            [
                (await session.execute(select(table))).all()
                for table in (actions, locks, recovery, checks, events)
            ]
        )


async def action(store, clock, index, *, portal=ALICE.portal, username="alice", outcome="reported"):
    """Distinct synthetic native sites within one tenant; no native contacts."""
    actor = Actor(portal, username)
    capture = inspection("hosting")
    capture = replace(
        capture,
        checked_at=clock.at,
        identity=LogDebugSourceSnapshot.for_server(
            TrustedTarget(portal),
            ServerAdmissionWitness(
                "hosting",
                "synthetic-org",
                str(index),
                f"https://gateway.example/site{index}",
                f"https://gis.example/site{index}/admin",
            ),
        ),
    )
    preview = await store.create_preview(actor, SESSION, capture, confirm=confirm)
    await store.reserve(actor, preview.id, SESSION, capture, confirm=confirm)
    receipt = await store.begin_dispatch(actor, preview.id, SESSION, capture, confirm=confirm)
    return await store.record_dispatch(receipt, outcome)


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_backoff_and_manual_limit_survive_reopen_without_changing_duty_claim_or_lock(
    isolated_operation_storage, source
):
    async def run():
        async with prepared(isolated_operation_storage, source=source) as (
            database,
            original,
            recovery_store,
            clock,
            record,
        ):
            store = LogDebugRecoveryChecks(database, clock=clock)
            before = await snapshot(database)
            first = await store.record_check_failure(record, "timeout")
            assert isinstance(first, LogDebugRecoveryCheckProgress)
            assert first.failure_count == 1 and first.next_check_at == clock.at + timedelta(seconds=60)
            assert first.block_reason is None
            assert (await store.due(ALICE.portal, cutoff=clock.at)).items == ()
            with pytest.raises(OperationsError) as error:
                await recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_RECOVERY_CHECK_BACKOFF"
            after = await snapshot(database)
            assert after[:3] == before[:3]
            assert [(row.stage, row.executor) for row in after[4][len(before[4]) :]] == [
                ("restore_check_failed", None)
            ]
        async with runtime(isolated_operation_storage) as (database, original, clock):
            clock.at = first.next_check_at
            store = LogDebugRecoveryChecks(database, clock=clock)
            assert (await store.due(ALICE.portal, cutoff=clock.at)).items[0].record == record
            second = await store.record_check_failure(record, "unavailable")
            assert second.failure_count == 2 and second.next_check_at == clock.at + timedelta(seconds=120)
            clock.at = second.next_check_at
            third = await store.record_check_failure(record, "timeout")
            assert (
                third.failure_count == 3
                and third.next_check_at is None
                and third.block_reason == "attempt_limit"
            )
            clock.at += timedelta(days=1)
            assert (await store.due(ALICE.portal, cutoff=clock.at)).items == ()
            with pytest.raises(OperationsError) as error:
                await LogDebugRecoveryStore(database, clock=clock).claim(
                    record, OWNER, EXECUTOR, confirm=confirm
                )
            assert error.value.code == "LOG_DEBUG_RECOVERY_CHECK_BLOCKED"
            assert await original.owned(ALICE, record.id, confirm=confirm) == record
            rows = await snapshot(database)
            assert len(rows[1]) == 1 and rows[2] == []
            assert [row.stage for row in rows[4] if row.stage.startswith("restore_")] == [
                "restore_check_failed",
                "restore_check_failed",
                "restore_check_failed",
                "restore_manual_required",
            ]
            assert all(row.executor is None for row in rows[4])

    asyncio.run(run())


@pytest.mark.parametrize("reason", ["configuration_rejected", "authority_unverified", "invalid_settings"])
def test_nontransient_failure_blocks_immediately_without_claiming_an_executor(
    isolated_operation_storage, reason
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, recovery_store, clock, record):
            store = LogDebugRecoveryChecks(database, clock=clock)
            result = await store.record_check_failure(record, reason)
            assert (
                result.failure_count == 1 and result.next_check_at is None and result.block_reason == reason
            )
            with pytest.raises(OperationsError):
                await store.record_check_failure(record, "timeout")
            with pytest.raises(OperationsError):
                await recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            rows = await snapshot(database)
            assert rows[2] == [] and len(rows[1]) == 1
            assert [(row.stage, row.executor) for row in rows[4][-2:]] == [
                ("restore_check_failed", None),
                ("restore_manual_required", None),
            ]
            assert PRIVATE not in repr(result) + result.model_dump_json()

    asyncio.run(run())


def test_due_keyset_has_stable_equal_deadlines_current_tenant_and_cutoff(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, original, clock):
            records = [
                await action(original, clock, index, username="bob" if index % 2 else "alice")
                for index in range(7)
            ]
            await action(original, clock, 20, portal="https://other.example/portal")
            await action(original, clock, 21, outcome="unknown")
            await action(original, clock, 22, outcome="refused")
            clock.at += timedelta(seconds=1)
            later = await action(original, clock, 23)
            cutoff = records[0].restore_due_at
            clock.at = later.restore_due_at
            store = LogDebugRecoveryChecks(database, clock=clock)
            ordered = sorted(records, key=lambda value: value.id)
            first = await store.due(ALICE.portal, cutoff=cutoff)
            assert [item.record.id for item in first.items] == [record.id for record in ordered[:4]]
            assert all(item.mode == "restore" for item in first.items)
            assert first.next_cursor.cutoff == cutoff and first.next_cursor.action_id == ordered[3].id
            # A processed earlier row disappears; offset pagination would skip later work.
            async with database.transaction() as session:
                await session.execute(
                    update(actions).where(actions.c.id == ordered[0].id).values(state="conflict")
                )
            second = await store.due(ALICE.portal, cutoff=cutoff, after=first.next_cursor)
            assert [item.record.id for item in second.items] == [record.id for record in ordered[4:]]
            assert second.next_cursor is None
            assert len((await store.due("https://other.example/portal", cutoff=cutoff)).items) == 1
            assert later.id not in [item.record.id for item in first.items + second.items]
            with pytest.raises(OperationsError):
                await store.due(ALICE.portal, cutoff=clock.at, after=first.next_cursor)
            assert PRIVATE not in repr(first) + first.model_dump_json()

    asyncio.run(run())


@pytest.mark.parametrize(
    "variant",
    [
        "reserved",
        "dispatching",
        "conflict",
        "restored",
        "current_claim",
        "expired_claim",
        "exhausted_claim",
        "restore_pending",
        "restore_reported",
        "restore_refused",
        "restore_unknown",
        "blocked_restore",
    ],
)
def test_due_only_returns_admissible_preintent_or_settled_read_only_recheck(
    isolated_operation_storage, variant
):
    async def run():
        async with prepared(isolated_operation_storage) as (
            database,
            original,
            recovery_store,
            clock,
            record,
        ):
            store = LogDebugRecoveryChecks(database, clock=clock)
            if variant in ("reserved", "dispatching", "conflict", "restored"):
                async with database.transaction() as session:
                    await session.execute(
                        update(actions).where(actions.c.id == record.id).values(state=variant)
                    )
            elif "claim" in variant:
                claim = await recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm)
                if variant != "current_claim":
                    clock.at = claim.lease_until
                if variant == "exhausted_claim":
                    for _ in range(2):
                        claim = await recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm)
                        clock.at = claim.lease_until
            else:
                _, receipt = await intent(recovery_store, record, clock)
                if variant != "restore_pending":
                    result = await recovery_store.record_restore(
                        receipt,
                        variant.removeprefix("restore_") if variant != "blocked_restore" else "reported",
                    )
                    if variant == "blocked_restore":
                        clock.at += timedelta(seconds=1)
                        await original.reconcile(
                            ALICE, record.id, result.version, fresh(record, clock), confirm=confirm
                        )
            page = await store.due(ALICE.portal, cutoff=clock.at)
            expected = variant in ("expired_claim", "restore_reported", "restore_refused")
            assert bool(page.items) is expected
            if expected:
                assert page.items[0].mode == ("restore" if variant == "expired_claim" else "recheck")
            assert len((await snapshot(database))[1]) == 1

    asyncio.run(run())


@pytest.mark.parametrize("field", ["username", "portal", "version", "physical_key"])
def test_failure_requires_exact_original_actor_version_and_physical_record(isolated_operation_storage, field):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, _, clock, record):
            values = {**record.__dict__}
            if field == "physical_key":
                values["identity"] = LogDebugSourceSnapshot.model_validate(
                    {**record.identity.__dict__, "physical_key": "f" * 64}
                )
            else:
                values[field] = {
                    "username": "bob",
                    "portal": "https://other.example/portal",
                    "version": record.version + 1,
                }[field]
            forged = LogDebugRecord.model_validate(values)
            before = await snapshot(database)
            with pytest.raises(OperationsError):
                await LogDebugRecoveryChecks(database, clock=clock).record_check_failure(forged, "timeout")
            assert await snapshot(database) == before

    asyncio.run(run())


def test_failure_refuses_missing_lock_current_claim_and_pending_restore(isolated_operation_storage):
    async def run():
        async with prepared(isolated_operation_storage) as (
            database,
            original,
            recovery_store,
            clock,
            record,
        ):
            store = LogDebugRecoveryChecks(database, clock=clock)
            claim = await recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            with pytest.raises(OperationsError):
                await store.record_check_failure(record, "timeout")
            receipt = await recovery_store.begin_restore(claim, fresh(record, clock), confirm=confirm)
            current = await original.owned(ALICE, record.id, confirm=confirm)
            with pytest.raises(OperationsError):
                await store.record_check_failure(current, "timeout")
            completed = await recovery_store.record_restore(receipt, "reported")
            async with database.transaction() as session:
                await session.execute(delete(locks))
            with pytest.raises(StorageUnavailable):
                await store.record_check_failure(completed, "timeout")
            assert (await snapshot(database))[3] == []

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_settled_restore_recheck_failure_keeps_lock_and_refreshes_budget_without_replaying(
    isolated_operation_storage, outcome
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, recovery_store, clock, record):
            checker = LogDebugRecoveryChecks(database, clock=clock)
            first = await checker.record_check_failure(record, "timeout")
            clock.at = first.next_check_at
            _, receipt = await intent(recovery_store, record, clock)
            completed = await recovery_store.record_restore(receipt, outcome)
            before = await snapshot(database)
            if outcome == "unknown":
                with pytest.raises(OperationsError):
                    await checker.record_check_failure(completed, "unavailable")
                assert await snapshot(database) == before
            else:
                second = await checker.record_check_failure(completed, "unavailable")
                assert second.failure_count == 2 and second.action_version == completed.version
                assert (await snapshot(database))[:3] == before[:3]
                assert (await checker.due(ALICE.portal, cutoff=clock.at)).items == ()
                clock.at = second.next_check_at
                page = await checker.due(ALICE.portal, cutoff=clock.at)
                assert len(page.items) == 1 and page.items[0].mode == "recheck"
                with pytest.raises(OperationsError):
                    await recovery_store.claim(completed, OWNER, EXECUTOR, confirm=confirm)
            assert len((await snapshot(database))[1]) == 1

    asyncio.run(run())


def test_backward_clock_cannot_record_failure_or_admit_due_work(isolated_operation_storage):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, recovery_store, clock, record):
            checker = LogDebugRecoveryChecks(database, clock=clock)
            first = await checker.record_check_failure(record, "timeout")
            before = await snapshot(database)
            clock.at = first.updated_at - timedelta(seconds=1)
            with pytest.raises(OperationsError) as error:
                await checker.record_check_failure(record, "timeout")
            assert error.value.code == "LOG_DEBUG_CLOCK_CHANGED"
            with pytest.raises(OperationsError):
                await recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            with pytest.raises(OperationsError):
                await checker.due(ALICE.portal, cutoff=first.updated_at)
            assert await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "field,value",
    [
        ("failure_count", -1),
        ("failure_count", 3),
        ("block_reason", "arbitrary"),
        ("action_version", 999),
        ("next_check_at", AT),
    ],
)
def test_claim_refuses_corrupt_check_projection(isolated_operation_storage, field, value):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, recovery_store, clock, record):
            store = LogDebugRecoveryChecks(database, clock=clock)
            first = await store.record_check_failure(record, "timeout")
            clock.at = first.next_check_at
            async with database.transaction() as session:
                await session.execute(
                    update(checks).where(checks.c.action_id == record.id).values({field: value})
                )
            with pytest.raises(StorageUnavailable):
                await recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm)
            assert (await snapshot(database))[2] == []

    asyncio.run(run())


def test_stale_projection_cannot_rebase_to_a_new_action_version_at_claim(isolated_operation_storage):
    async def run():
        async with prepared(isolated_operation_storage) as (
            database,
            original,
            recovery_store,
            clock,
            record,
        ):
            store = LogDebugRecoveryChecks(database, clock=clock)
            first = await store.record_check_failure(record, "timeout")
            clock.at = first.next_check_at
            result = await recovery_store.recheck(record, fresh(record, clock), EXECUTOR, confirm=confirm)
            with pytest.raises(OperationsError) as error:
                await recovery_store.claim(result.record, OWNER, EXECUTOR, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_RECOVERY_CHECK_CHANGED"
            assert (await store.due(ALICE.portal, cutoff=clock.at)).items == ()
            rows = await snapshot(database)
            assert rows[3][0].failure_count == 1 and rows[3][0].action_version == record.version
            assert rows[2] == [] and len(rows[1]) == 1

    asyncio.run(run())


def test_failure_and_claim_competing_in_independent_compositions_have_one_winner(isolated_operation_storage):
    async def run():
        async with (
            prepared(isolated_operation_storage) as (database, _, recovery_store, clock, record),
            runtime(isolated_operation_storage) as (other, _, other_clock),
        ):
            other_clock.at = clock.at
            checker = LogDebugRecoveryChecks(other, clock=other_clock)
            results = await asyncio.gather(
                checker.record_check_failure(record, "timeout"),
                recovery_store.claim(record, OWNER, EXECUTOR, confirm=confirm),
                return_exceptions=True,
            )
            assert sum(isinstance(value, OperationsError) for value in results) == 1
            rows = await snapshot(database)
            assert len(rows[2]) + len(rows[3]) == 1 and len(rows[1]) == 1
            assert rows[0][0].version == record.version

    asyncio.run(run())


def test_gate_wait_samples_failure_time_after_admission(isolated_operation_storage, monkeypatch):
    import app.monitoring.logs.log_debug_recovery_checks as module

    async def run():
        async with (
            prepared(isolated_operation_storage) as (database, _, _, clock, record),
            runtime(isolated_operation_storage) as (other, _, other_clock),
        ):
            first = await LogDebugRecoveryChecks(database, clock=clock).record_check_failure(
                record, "timeout"
            )
            other_clock.at = first.next_check_at - timedelta(seconds=1)
            checker = LogDebugRecoveryChecks(other, clock=other_clock)
            entered, original_gate = asyncio.Event(), module.lock_admission

            async def announced(session):
                entered.set()
                await original_gate(session)

            task = None
            try:
                async with database.transaction() as session:
                    await original_gate(session)
                    monkeypatch.setattr(module, "lock_admission", announced)
                    task = asyncio.create_task(checker.record_check_failure(record, "unavailable"))
                    async with asyncio.timeout(3):
                        await entered.wait()
                    other_clock.at = first.next_check_at + timedelta(seconds=20)
                result = await task
                assert (
                    result.updated_at == other_clock.at
                    and result.next_check_at == other_clock.at + timedelta(seconds=120)
                )
            finally:
                if task is not None:
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["initial", "update", "manual"])
def test_audit_failure_rolls_back_budget_and_preserves_original_duty(isolated_operation_storage, phase):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, _, clock, record):
            store = LogDebugRecoveryChecks(database, clock=clock)
            for _ in range({"initial": 0, "update": 1, "manual": 2}[phase]):
                progress = await store.record_check_failure(record, "timeout")
                clock.at = progress.next_check_at
            before = await snapshot(database)

            def refuse(connection, cursor, statement, parameters, context, many):
                if statement.startswith("INSERT INTO log_debug_events"):
                    raise OperationalError(statement, parameters, RuntimeError("Synthetic audit refusal."))

            engine = database._engine.sync_engine
            event.listen(engine, "before_cursor_execute", refuse)
            try:
                with pytest.raises(StorageUnavailable):
                    await store.record_check_failure(record, "timeout")
            finally:
                event.remove(engine, "before_cursor_execute", refuse)
            assert await database.open()
            assert await snapshot(database) == before

    asyncio.run(run())


def test_cancellation_drains_failure_write_without_erasing_its_committed_budget(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, _, clock, record):
            entered, release = asyncio.Event(), asyncio.Event()
            original_execute = AsyncSession.execute

            async def held(session, statement, *args, **kwargs):
                result = await original_execute(session, statement, *args, **kwargs)
                if getattr(statement, "is_insert", False) and statement.table.name == "log_debug_events":
                    entered.set()
                    await release.wait()
                return result

            monkeypatch.setattr(AsyncSession, "execute", held)
            task = asyncio.create_task(
                LogDebugRecoveryChecks(database, clock=clock).record_check_failure(record, "timeout")
            )
            try:
                async with asyncio.timeout(3):
                    await entered.wait()
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                rows = await snapshot(database)
                assert rows[3][0].failure_count == 1 and rows[4][-1].stage == "restore_check_failed"
                assert len(rows[1]) == 1 and rows[0][0].version == record.version
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["baseline", "conflict", "restore_recheck"])
def test_recovery_recheck_audits_verified_executor_under_original_ownership_and_keeps_budget(
    isolated_operation_storage, mode
):
    async def run():
        async with prepared(isolated_operation_storage) as (
            database,
            original,
            recovery_store,
            clock,
            record,
        ):
            checker = LogDebugRecoveryChecks(database, clock=clock)
            progress = await checker.record_check_failure(record, "timeout")
            clock.at = progress.next_check_at
            if mode == "restore_recheck":
                _, receipt = await intent(recovery_store, record, clock)
                record = await recovery_store.record_restore(receipt, "reported")
                clock.at += timedelta(seconds=1)
            capture = fresh(
                record, clock, level="OFF", changes={"maxLogFileAge": 1} if mode == "conflict" else None
            )
            result = await recovery_store.recheck(record, capture, EXECUTOR, confirm=confirm)
            assert result.record.username == ALICE.username and result.record.state == (
                "conflict" if mode == "conflict" else "restored"
            )
            assert result.record.restore_due_at == record.restore_due_at
            rows = await snapshot(database)
            assert rows[4][-1].executor == EXECUTOR.username
            assert rows[3][0].failure_count == progress.failure_count
            assert rows[3][0].action_version == progress.action_version
            assert len(rows[1]) == int(mode == "conflict")
            assert await original.owned(ALICE, record.id, confirm=confirm) == result.record

    asyncio.run(run())


@pytest.mark.parametrize("case", ["foreign_executor", "stale_record", "revoked"])
def test_recovery_recheck_refuses_other_tenant_stale_record_and_revoked_admission(
    isolated_operation_storage, case
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, store, clock, record):
            executor, expected, calls = EXECUTOR, record, 0
            if case == "foreign_executor":
                executor = Actor("https://other.example/portal", EXECUTOR.username)
            if case == "stale_record":
                expected = LogDebugRecord.model_validate({**record.__dict__, "version": record.version + 1})

            def admitted():
                nonlocal calls
                calls += 1
                if case == "revoked" and calls == 3:
                    raise OperationsError(403, "TEST_REVOKED", "Recovery admission ended.")

            before = await snapshot(database)
            with pytest.raises(OperationsError):
                await store.recheck(expected, fresh(record, clock, level="OFF"), executor, confirm=admitted)
            assert await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "query", ["naive", "future", "too_many", "zero", "bool", "other_cutoff", "invalid_portal"]
)
def test_due_refuses_invalid_or_future_queries(isolated_operation_storage, query):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, _, clock, record):
            portal, cutoff, limit, after = ALICE.portal, clock.at, 4, None
            if query == "naive":
                cutoff = cutoff.replace(tzinfo=None)
            elif query == "future":
                cutoff += timedelta(seconds=1)
            elif query in ("too_many", "zero", "bool"):
                limit = {"too_many": 5, "zero": 0, "bool": True}[query]
            elif query == "invalid_portal":
                portal = "https://portal.example/portal/"
            else:
                after = LogDebugRecoveryCursor(
                    cutoff=cutoff + timedelta(seconds=1), due_at=record.restore_due_at, action_id=record.id
                )
            with pytest.raises(OperationsError):
                await LogDebugRecoveryChecks(database, clock=clock).due(
                    portal, cutoff=cutoff, limit=limit, after=after
                )
            assert (await snapshot(database))[3] == []

    asyncio.run(run())


def test_check_migration_refuses_unresolved_duty_and_preserves_audit_on_reupgrade(isolated_operation_storage):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, recovery_store, clock, record):
            progress = await LogDebugRecoveryChecks(database, clock=clock).record_check_failure(
                record, "timeout"
            )
            migrator = SchemaMigrator()
            with pytest.raises(RuntimeError, match="Resolve every temporary logging obligation"):
                async with database._engine.begin() as connection:
                    await connection.run_sync(
                        lambda sync: migrator.downgrade(sync, "0008_log_debug_recovery")
                    )
            clock.at = progress.next_check_at
            result = await recovery_store.recheck(
                record, fresh(record, clock, level="OFF"), EXECUTOR, confirm=confirm
            )
            async with database._engine.begin() as connection:
                await connection.run_sync(lambda sync: migrator.downgrade(sync, "0008_log_debug_recovery"))
                assert (await connection.execute(select(func.count()).select_from(events))).scalar_one() == 5
                await connection.run_sync(lambda sync: migrator.upgrade(sync))
                assert (
                    await connection.run_sync(
                        lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
                    )
                    == []
                )
            rows = await snapshot(database)
            assert rows[3] == [] and rows[0][0].version == result.record.version

    asyncio.run(run())


def test_check_downgrade_locks_admission_before_duty_inspection_and_refuses_offline(monkeypatch):
    module = SchemaMigrator()._scripts.get_revision("0009_log_debug_recovery_checks").module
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
    assert "FOR UPDATE" in str(statements[0].compile(dialect=postgresql.dialect()))
    monkeypatch.setattr(module.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    with pytest.raises(RuntimeError, match="inspected before an online downgrade"):
        module.downgrade()
    assert len(statements) == 4
