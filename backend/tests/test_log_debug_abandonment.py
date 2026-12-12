"""Expired, provably undispatched reservations in isolated migrated SQLite only."""

import asyncio
from datetime import timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import delete, event, insert, select, update
from sqlalchemy.exc import OperationalError

from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.operations.policy import OperationsError
from app.storage.database import StorageUnavailable
from app.storage.migrations import SchemaMigrator
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks
from app.storage.schema import log_debug_recovery as recovery
from app.storage.schema import log_debug_recovery_checks as checks
from app.storage.schema import metadata
from tests.test_log_debug_recovery_checks import snapshot
from tests.test_log_debug_recovery_storage import fresh, intent, prepared
from tests.test_log_debug_storage import ALICE, AT, PRIVATE, SESSION, confirm, counts, inspection, runtime


async def reserved(store, source="Portal"):
    capture = inspection(source)
    preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
    record = await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
    return record, capture


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_expired_reservation_abandonment_survives_restart_and_releases_only_its_target(
    isolated_operation_storage, source
):
    async def run():
        async with runtime(isolated_operation_storage) as (_, store, _):
            record, capture = await reserved(store, source)
        # Reopening supplies neither the original browser admission nor native credentials.
        async with runtime(isolated_operation_storage) as (database, store, clock):
            clock.at = record.expires_at
            result = await store.abandon_reservation(record, portal=ALICE.portal)
            assert result == LogDebugRecord.model_validate(
                {**record.__dict__, "state": "not_applied", "version": 2, "updated_at": clock.at}
            )
            assert await counts(database) == (1, 0, 2)
            async with database.transaction() as sql:
                audit = (
                    await sql.execute(select(events).where(events.c.stage == "reservation_abandoned"))
                ).one()
                assert (
                    audit.action_id == record.id and audit.created_at == clock.at and audit.executor is None
                )
            before = await snapshot(database)
            for expected in (record, result):
                with pytest.raises(OperationsError):
                    await store.abandon_reservation(expected, portal=ALICE.portal)
            assert await snapshot(database) == before
        async with runtime(isolated_operation_storage) as (database, store, clock):
            assert await store.owned(ALICE, record.id, confirm=confirm) == result
            clock.at = result.updated_at
            next_preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            next_record = await store.reserve(ALICE, next_preview.id, SESSION, capture, confirm=confirm)
            assert next_record.identity.physical_key == record.identity.physical_key
            assert await counts(database) == (2, 1, 3)

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_late_native_writer_after_abandonment_never_sends(isolated_operation_storage, source):
    from tests.test_log_debug_writer import environment

    async def run():
        async with environment(isolated_operation_storage, source) as (
            database,
            store,
            capture,
            preview,
            _,
            upstream,
            writer,
            options,
            _,
            _,
        ):
            record = await store.owned(ALICE, preview.id, confirm=confirm)
            store._clock.at = record.expires_at
            await store.abandon_reservation(record, portal=ALICE.portal)
            with pytest.raises(OperationsError) as error:
                await writer.apply(record.id, capture, **options)
            assert error.value.code == "LOG_DEBUG_DISPATCH_ALREADY_CLAIMED"
            assert upstream.requests == [] and await counts(database) == (1, 0, 2)

    asyncio.run(run())


@pytest.mark.parametrize("clock_case", ["before_expiry", "backwards"])
def test_unexpired_or_backwards_clock_preserves_entire_reservation(isolated_operation_storage, clock_case):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            clock.at = (
                record.expires_at - timedelta(microseconds=1)
                if clock_case == "before_expiry"
                else record.updated_at - timedelta(microseconds=1)
            )
            before = await snapshot(database)
            with pytest.raises(OperationsError) as error:
                await store.abandon_reservation(record, portal=ALICE.portal)
            if clock_case == "backwards":
                assert error.value.code == "LOG_DEBUG_CLOCK_CHANGED"
            assert await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "field", ["portal", "username", "session_ref", "source", "baseline", "identity", "version", "expires_at"]
)
def test_expected_record_cannot_change_owner_session_snapshots_or_version(isolated_operation_storage, field):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            values = {**record.__dict__}
            if field == "source":
                other = inspection("hosting")
                values.update(source="hosting", baseline=other.baseline.snapshot(), identity=other.identity)
            else:
                values[field] = {
                    "portal": "https://other.example/portal",
                    "username": "Alice",
                    "session_ref": "b" * 64,
                    "baseline": record.baseline.model_copy(update={"previous_level": "WARNING"}),
                    "identity": record.identity.model_copy(update={"identity_digest": "f" * 64}),
                    "version": 2,
                    "expires_at": record.expires_at + timedelta(seconds=1),
                }[field]
            forged = LogDebugRecord.model_validate(values)
            clock.at = record.expires_at + timedelta(seconds=2)
            before = await snapshot(database)
            with pytest.raises(OperationsError):
                await store.abandon_reservation(forged, portal=ALICE.portal)
            assert await snapshot(database) == before

    asyncio.run(run())


def test_configured_tenant_must_match_without_exposing_the_owned_action(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            clock.at = record.expires_at
            before = await snapshot(database)
            with pytest.raises(OperationsError) as error:
                await store.abandon_reservation(record, portal="https://other.example/portal")
            assert error.value.code == "NOT_FOUND" and await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "corruption",
    [
        "missing_lock",
        "wrong_lock",
        "extra_event",
        "event_stage",
        "event_executor",
        "event_time",
        "recovery",
        "checks",
        "baseline",
        "owner",
    ],
)
def test_any_contradictory_or_corrupt_durable_fact_preserves_the_duty(isolated_operation_storage, corruption):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            async with database.transaction() as sql:
                if corruption == "missing_lock":
                    await sql.execute(delete(locks))
                elif corruption == "wrong_lock":
                    await sql.execute(update(locks).values(physical_key="f" * 64))
                elif corruption == "extra_event":
                    await sql.execute(
                        insert(events).values(
                            id="e" * 32, action_id=record.id, stage="reported", created_at=AT
                        )
                    )
                elif corruption.startswith("event_"):
                    value = {
                        "event_stage": {"stage": "dispatching"},
                        "event_executor": {"executor": "worker"},
                        "event_time": {"created_at": AT + timedelta(seconds=1)},
                    }[corruption]
                    await sql.execute(update(events).values(**value))
                elif corruption == "recovery":
                    await sql.execute(
                        insert(recovery).values(
                            action_id=record.id,
                            generation=1,
                            owner="d" * 32,
                            executor="restore-admin",
                            action_version=1,
                            lease_until=AT + timedelta(seconds=30),
                            state="claimed",
                            updated_at=AT,
                        )
                    )
                elif corruption == "checks":
                    await sql.execute(
                        insert(checks).values(
                            action_id=record.id,
                            failure_count=0,
                            next_check_at=None,
                            block_reason=None,
                            action_version=1,
                            updated_at=AT,
                        )
                    )
                else:
                    value = {"baseline": {"baseline": PRIVATE}, "owner": {"actor_key": "other"}}[corruption]
                    await sql.execute(update(actions).values(**value))
            clock.at = record.expires_at
            before = await snapshot(database)
            with pytest.raises((OperationsError, StorageUnavailable)) as error:
                await store.abandon_reservation(record, portal=ALICE.portal)
            assert PRIVATE not in str(error.value) and await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_committed_original_attempt_is_never_abandoned_after_its_deadline(
    isolated_operation_storage, outcome
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, capture = await reserved(store)
            receipt = await store.begin_dispatch(ALICE, record.id, SESSION, capture, confirm=confirm)
            dispatching = await store.owned(ALICE, record.id, confirm=confirm)
            clock.at = record.restore_due_at + timedelta(days=1)
            before = await snapshot(database)
            with pytest.raises(OperationsError):
                await store.abandon_reservation(dispatching, portal=ALICE.portal)
            assert await snapshot(database) == before
            pending = await store.record_dispatch(receipt, outcome)
            before = await snapshot(database)
            with pytest.raises(OperationsError):
                await store.abandon_reservation(pending, portal=ALICE.portal)
            assert await snapshot(database) == before and (await counts(database))[1] == 1

    asyncio.run(run())


def test_unknown_restore_and_matching_baseline_do_not_admit_abandonment(isolated_operation_storage):
    async def run():
        async with prepared(isolated_operation_storage) as (database, original, restore, clock, record):
            _, receipt = await intent(restore, record, clock)
            restoring = await original.owned(ALICE, record.id, confirm=confirm)
            clock.at += timedelta(days=1)
            with pytest.raises(OperationsError):
                await original.abandon_reservation(restoring, portal=ALICE.portal)
            pending = await restore.record_restore(receipt, "unknown")
            clock.at += timedelta(seconds=1)
            checked = await original.reconcile(
                ALICE, record.id, pending.version, fresh(record, clock, level="OFF"), confirm=confirm
            )
            before = await snapshot(database)
            with pytest.raises(OperationsError):
                await original.abandon_reservation(checked.record, portal=ALICE.portal)
            assert await snapshot(database) == before and (await counts(database))[1] == 1

    asyncio.run(run())


def test_two_compositions_can_abandon_one_reservation_only_once(isolated_operation_storage):
    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, first_clock),
            runtime(isolated_operation_storage) as (_, second, second_clock),
        ):
            record, _ = await reserved(first)
            first_clock.at = second_clock.at = record.expires_at
            results = await asyncio.gather(
                first.abandon_reservation(record, portal=ALICE.portal),
                second.abandon_reservation(record, portal=ALICE.portal),
                return_exceptions=True,
            )
            assert len([result for result in results if isinstance(result, LogDebugRecord)]) == 1
            assert len([result for result in results if isinstance(result, OperationsError)]) == 1
            assert await counts(database) == (1, 0, 2)

    asyncio.run(run())


@pytest.mark.parametrize("winner", ["dispatch", "abandon"])
def test_dispatch_and_abandonment_serialize_in_both_race_orders(
    isolated_operation_storage, monkeypatch, winner
):
    import app.monitoring.logs.log_debug_repository as module

    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, first_clock),
            runtime(isolated_operation_storage) as (_, second, second_clock),
        ):
            record, capture = await reserved(first)
            first_clock.at = record.updated_at if winner == "dispatch" else record.expires_at
            second_clock.at = (
                record.expires_at if winner == "dispatch" else record.expires_at - timedelta(microseconds=1)
            )
            entered, release, waiting = asyncio.Event(), asyncio.Event(), asyncio.Event()
            method = "begin_dispatch" if winner == "dispatch" else "abandon_reservation"
            original = getattr(first._repository, method)
            original_admission = module.lock_admission

            async def announced(sql):
                waiting.set()
                await original_admission(sql)

            async def held(*args, **kwargs):
                result = await original(*args, **kwargs)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(first._repository, method, held)
            tasks = []
            try:
                async with asyncio.timeout(5):
                    tasks.append(
                        asyncio.create_task(
                            first.begin_dispatch(ALICE, record.id, SESSION, capture, confirm=confirm)
                            if winner == "dispatch"
                            else first.abandon_reservation(record, portal=ALICE.portal)
                        )
                    )
                    await entered.wait()
                    monkeypatch.setattr(module, "lock_admission", announced)
                    tasks.append(
                        asyncio.create_task(
                            second.abandon_reservation(record, portal=ALICE.portal)
                            if winner == "dispatch"
                            else second.begin_dispatch(ALICE, record.id, SESSION, capture, confirm=confirm)
                        )
                    )
                    await waiting.wait()
                    release.set()
                    results = await asyncio.gather(*tasks, return_exceptions=True)
                assert not isinstance(results[0], BaseException) and isinstance(results[1], OperationsError)
                current = await first.owned(ALICE, record.id, confirm=confirm)
                assert current.state == ("dispatching" if winner == "dispatch" else "not_applied")
                assert await counts(database) == (1, 1 if winner == "dispatch" else 0, 2)
            finally:
                release.set()
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("clock_case", ["expires", "backwards"])
def test_waited_sql_admission_uses_current_clock_for_expiry_and_ordering(
    isolated_operation_storage, monkeypatch, clock_case
):
    import app.monitoring.logs.log_debug_repository as module

    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, _),
            runtime(isolated_operation_storage) as (_, second, clock),
        ):
            record, _ = await reserved(first)
            clock.at = record.expires_at - timedelta(microseconds=1)
            waiting, original = asyncio.Event(), module.lock_admission

            async def announced(sql):
                waiting.set()
                await original(sql)

            task = None
            try:
                async with database.transaction() as sql:
                    await original(sql)
                    monkeypatch.setattr(module, "lock_admission", announced)
                    task = asyncio.create_task(second.abandon_reservation(record, portal=ALICE.portal))
                    async with asyncio.timeout(3):
                        await waiting.wait()
                    clock.at = (
                        record.expires_at
                        if clock_case == "expires"
                        else record.updated_at - timedelta(seconds=1)
                    )
                if clock_case == "expires":
                    assert (await task).state == "not_applied" and await counts(database) == (1, 0, 2)
                else:
                    with pytest.raises(OperationsError) as error:
                        await task
                    assert error.value.code == "LOG_DEBUG_CLOCK_CHANGED" and await counts(database) == (
                        1,
                        1,
                        1,
                    )
            finally:
                if task is not None:
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["audit", "release"])
def test_audit_or_lock_release_failure_rolls_back_the_whole_abandonment(isolated_operation_storage, failure):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            clock.at = record.expires_at
            before = await snapshot(database)

            def refuse(connection, cursor, statement, parameters, context, many):
                prefix = (
                    "INSERT INTO log_debug_events" if failure == "audit" else "DELETE FROM log_debug_locks"
                )
                if statement.startswith(prefix):
                    raise OperationalError(
                        statement, parameters, RuntimeError("Synthetic abandonment failure.")
                    )

            engine = database._engine.sync_engine
            event.listen(engine, "before_cursor_execute", refuse)
            try:
                with pytest.raises(StorageUnavailable):
                    await store.abandon_reservation(record, portal=ALICE.portal)
            finally:
                event.remove(engine, "before_cursor_execute", refuse)
            assert await database.open() and await snapshot(database) == before

    asyncio.run(run())


def test_cancellation_drains_the_owned_atomic_abandonment_before_propagating(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            clock.at = record.expires_at
            entered, release = asyncio.Event(), asyncio.Event()
            original = store._repository.abandon_reservation

            async def held(*args, **kwargs):
                result = await original(*args, **kwargs)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(store._repository, "abandon_reservation", held)
            task = asyncio.create_task(store.abandon_reservation(record, portal=ALICE.portal))
            try:
                async with asyncio.timeout(3):
                    await entered.wait()
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert (await store.owned(ALICE, record.id, confirm=confirm)).state == "not_applied"
                assert await counts(database) == (1, 0, 2)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_terminal_not_applied_is_recognized_by_existing_downgrade_guards(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record, _ = await reserved(store)
            clock.at = record.expires_at
            result = await store.abandon_reservation(record, portal=ALICE.portal)
            migrator = SchemaMigrator()
            async with database._engine.begin() as connection:
                await connection.run_sync(lambda sync: migrator.downgrade(sync, "0007_log_debug_obligations"))
                assert (await connection.execute(select(actions.c.state))).scalar_one() == "not_applied"
                await connection.run_sync(migrator.upgrade)
                assert (
                    await connection.run_sync(
                        lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
                    )
                    == []
                )
            assert await store.owned(ALICE, record.id, confirm=confirm) == result
            assert await counts(database) == (1, 0, 2)
            async with database._engine.begin() as connection:
                await connection.run_sync(lambda sync: migrator.downgrade(sync, "0006_performance_probes"))
                await connection.run_sync(migrator.upgrade)
                assert (
                    await connection.run_sync(
                        lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
                    )
                    == []
                )
            assert await counts(database) == (0, 0, 0)

    asyncio.run(run())
