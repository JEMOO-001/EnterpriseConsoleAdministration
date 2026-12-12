"""Real migrated SQLite previews/reservations; no native dispatch or runtime database."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects import postgresql

from app.core.clock import Clock
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_baseline import LogDebugBaseline
from app.monitoring.logs.log_debug_identity import LogDebugInspection, LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_store import PREVIEW_SECONDS, LogDebugStore
from app.monitoring.sources import ServerAdmissionWitness
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database, StorageUnavailable
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import admission_gates, metadata, schedules
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks

AT = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
PORTAL = TrustedTarget("https://portal.example/portal")
ALICE = Actor(PORTAL.base_url, "alice")
SESSION = "a" * 64
PRIVATE = "PRIVATE_LOG_DEBUG_PATH_WITNESS_SENTINEL"
DIRECTORY = "D:\\ArcGIS\\" + PRIVATE


class TestClock(Clock):
    __test__ = False
    at = AT

    def now(self):
        return self.at


def confirm():
    return None


def inspection(source="Portal"):
    native = {"logLevel": "OFF", "logDir": DIRECTORY, "maxLogFileAge": 0, "maxErrorReportsCount": 0}
    baseline = LogDebugBaseline.from_native(source, native)
    if source == "Portal":
        identity = LogDebugSourceSnapshot.for_portal(PORTAL, PRIVATE + "-org")
    else:
        identity = LogDebugSourceSnapshot.for_server(
            PORTAL,
            ServerAdmissionWitness(
                source,
                PRIVATE + "-org",
                PRIVATE + "-registration",
                "https://gateway.example/" + source,
                "https://gis.example/server/admin",
            ),
        )
    return LogDebugInspection(baseline, identity, AT)


@asynccontextmanager
async def runtime(path):
    database = Database(DatabaseLocation.sqlite_file(path))
    assert await database.open()
    clock = TestClock()
    try:
        yield database, LogDebugStore(database, clock=clock), clock
    finally:
        await database.close()


async def counts(database):
    async with database.transaction() as session:
        values = []
        for table in (actions, locks, events):
            values.append((await session.execute(select(func.count()).select_from(table))).scalar_one())
        return tuple(values)


def test_preview_and_obligation_survive_reopen_with_atomic_private_lock_audit_and_deadline(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            assert preview.state == "preview" and preview.expires_at == AT + timedelta(
                seconds=PREVIEW_SECONDS
            )
            assert preview.restore_due_at is None and await counts(database) == (1, 0, 0)
            clock.at += timedelta(seconds=30)
            reserved = await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert reserved.state == "reserved" and reserved.version == 1
            assert reserved.restore_due_at == clock.at + timedelta(minutes=15)
            assert await counts(database) == (1, 1, 1)
            async with database.transaction() as session:
                raw = (await session.execute(select(actions))).one()
                event = (await session.execute(select(events))).one()
                assert event.stage == "reserved" and event.action_id == reserved.id
                assert all(
                    value not in raw.baseline + raw.identity
                    for value in (PRIVATE, DIRECTORY, "portal.example", "gis.example")
                )
                assert raw.session_ref == SESSION
            assert SESSION not in reserved.model_dump_json() + repr(reserved)
        async with runtime(isolated_operation_storage) as (database, reopened, _):
            restored_record = await reopened.owned(ALICE, preview.id, confirm=confirm)
            assert restored_record == reserved and await counts(database) == (1, 1, 1)
            with pytest.raises(OperationsError) as error:
                await reopened.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_PREVIEW_USED"

    asyncio.run(run())


@pytest.mark.parametrize(
    "other",
    [
        Actor(PORTAL.base_url, "bob"),
        Actor(PORTAL.base_url, "Alice"),
        Actor("https://other.example/portal", "alice"),
    ],
)
def test_other_actor_cannot_read_or_consume_an_owned_preview(isolated_operation_storage, other):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            for operation in (
                lambda: store.owned(other, preview.id, confirm=confirm),
                lambda: store.reserve(other, preview.id, SESSION, capture, confirm=confirm),
            ):
                with pytest.raises(OperationsError) as error:
                    await operation()
                assert error.value.code == "NOT_FOUND"
            assert await counts(database) == (1, 0, 0)

    asyncio.run(run())


def test_changed_session_ref_cannot_consume_preview_even_for_same_operator(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            with pytest.raises(OperationsError) as error:
                await store.reserve(ALICE, preview.id, "b" * 64, capture, confirm=confirm)
            assert error.value.code == "NOT_FOUND" and await counts(database) == (1, 0, 0)

    asyncio.run(run())


@pytest.mark.parametrize("delta", [120, 121])
def test_expired_preview_refuses_reservation_at_exact_boundary(isolated_operation_storage, delta):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            clock.at += timedelta(seconds=delta)
            with pytest.raises(OperationsError) as error:
                await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_PREVIEW_EXPIRED" and await counts(database) == (1, 0, 0)

    asyncio.run(run())


@pytest.mark.parametrize(
    "drift", ["level", "directory", "retention", "count", "organization", "source", "target"]
)
def test_fresh_preserved_setting_or_identity_drift_does_not_consume_preview(
    isolated_operation_storage, drift
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection("hosting")
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            changes = {
                "level": {"level": "WARNING"},
                "directory": {"log_dir": "D:\\Different"},
                "retention": {"max_log_file_age_days": 1},
                "count": {"max_error_reports_count": 1},
            }
            if drift in changes:
                fresh = replace(
                    capture,
                    baseline=LogDebugBaseline.model_validate({**capture.baseline.__dict__, **changes[drift]}),
                )
            elif drift == "source":
                fresh = inspection("another")
            else:
                values = {**capture.identity.model_dump(), "identity_digest": "e" * 64}
                if drift == "target":
                    values["physical_key"] = "f" * 64
                fresh = replace(capture, identity=LogDebugSourceSnapshot.model_validate(values))
            with pytest.raises(OperationsError) as error:
                await store.reserve(ALICE, preview.id, SESSION, fresh, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_PREVIEW_DRIFT" and await counts(database) == (1, 0, 0)
            assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == "preview"

    asyncio.run(run())


def test_two_process_compositions_cannot_reserve_overlapping_aliases_or_operators(isolated_operation_storage):
    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, _),
            runtime(isolated_operation_storage) as (_, second, _),
        ):
            left, right = inspection("hosting"), inspection("another")
            assert left.identity.physical_key == right.identity.physical_key
            bob = Actor(PORTAL.base_url, "bob")
            a = await first.create_preview(ALICE, SESSION, left, confirm=confirm)
            b = await second.create_preview(bob, "b" * 64, right, confirm=confirm)
            results = await asyncio.gather(
                first.reserve(ALICE, a.id, SESSION, left, confirm=confirm),
                second.reserve(bob, b.id, "b" * 64, right, confirm=confirm),
                return_exceptions=True,
            )
            failures = [result for result in results if isinstance(result, OperationsError)]
            assert len(failures) == 1 and failures[0].code == "LOG_DEBUG_TARGET_BUSY"
            assert len([result for result in results if not isinstance(result, BaseException)]) == 1
            assert await counts(database) == (2, 1, 1)

    asyncio.run(run())


def test_two_workers_cannot_consume_the_same_preview_twice(isolated_operation_storage):
    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, _),
            runtime(isolated_operation_storage) as (_, second, _),
        ):
            capture = inspection()
            preview = await first.create_preview(ALICE, SESSION, capture, confirm=confirm)
            results = await asyncio.gather(
                first.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm),
                second.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm),
                return_exceptions=True,
            )
            failures = [result for result in results if isinstance(result, OperationsError)]
            assert len(failures) == 1 and failures[0].code == "LOG_DEBUG_PREVIEW_USED"
            assert await counts(database) == (1, 1, 1)

    asyncio.run(run())


def test_revoked_admission_after_sql_reservation_rolls_back_action_lock_and_audit(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            checks = 0

            def revoked():
                nonlocal checks
                checks += 1
                if checks == 3:
                    raise OperationsError(403, "TEST_REVOKED", "Admission was revoked.")

            with pytest.raises(OperationsError) as error:
                await store.reserve(ALICE, preview.id, SESSION, capture, confirm=revoked)
            assert error.value.code == "TEST_REVOKED" and await counts(database) == (1, 0, 0)
            assert (await store.owned(ALICE, preview.id, confirm=confirm)).state == "preview"

    asyncio.run(run())


def test_audit_insert_failure_rolls_back_reservation_and_physical_lock(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            async with database._engine.begin() as connection:
                await connection.exec_driver_sql(
                    "CREATE TRIGGER refuse_log_debug_audit BEFORE INSERT ON log_debug_events BEGIN SELECT RAISE(ABORT, 'synthetic audit refusal'); END"
                )
            with pytest.raises(StorageUnavailable):
                await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert await database.open()
            assert await counts(database) == (1, 0, 0)

    asyncio.run(run())


def test_cancellation_drains_owned_reservation_before_propagating_and_preserves_recovery_obligation(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            inserted, release = asyncio.Event(), asyncio.Event()
            original = store._repository.reserve

            async def held(*args):
                result = await original(*args)
                inserted.set()
                await release.wait()
                return result

            store._repository.reserve = held
            task = asyncio.create_task(store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm))
            try:
                async with asyncio.timeout(5):
                    await inserted.wait()
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert await counts(database) == (1, 1, 1)
                assert (
                    await store.owned(ALICE, preview.id, confirm=confirm)
                ).restore_due_at == AT + timedelta(minutes=15)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_preview_admission_limit_and_expiry_cleanup_never_purge_reserved_obligations(
    isolated_operation_storage, monkeypatch
):
    import app.monitoring.logs.log_debug_repository as repository

    monkeypatch.setattr(repository, "MAX_PREVIEWS_PER_ACTOR", 1)
    monkeypatch.setattr(repository, "MAX_PREVIEWS", 2)

    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            capture = inspection()
            first = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            with pytest.raises(OperationsError) as error:
                await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_PREVIEW_LIMIT"
            await store.reserve(ALICE, first.id, SESSION, capture, confirm=confirm)
            pending = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            await store.create_preview(Actor(PORTAL.base_url, "bob"), SESSION, capture, confirm=confirm)
            with pytest.raises(OperationsError) as error:
                await store.create_preview(
                    Actor(PORTAL.base_url, "charlie"), SESSION, capture, confirm=confirm
                )
            assert error.value.code == "LOG_DEBUG_PREVIEW_LIMIT"
            clock.at += timedelta(seconds=PREVIEW_SECONDS)
            await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            assert await counts(database) == (2, 1, 1)
            assert (await store.owned(ALICE, first.id, confirm=confirm)).state == "reserved"
            with pytest.raises(OperationsError) as error:
                await store.owned(ALICE, pending.id, confirm=confirm)
            assert error.value.code == "NOT_FOUND"

    asyncio.run(run())


@pytest.mark.parametrize(
    "corruption",
    [
        {"baseline": '{"source":"Portal","logDir":"' + PRIVATE + '"}'},
        {"physical_key": "f" * 64},
        {"state": "unexpected"},
        {"identity": "x" * 5000},
    ],
)
def test_corrupted_stored_facts_refuse_safe_read_and_reservation(isolated_operation_storage, corruption):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            async with database.transaction() as session:
                await session.execute(update(actions).where(actions.c.id == preview.id).values(**corruption))
            for operation in (
                lambda: store.owned(ALICE, preview.id, confirm=confirm),
                lambda: store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm),
            ):
                with pytest.raises(StorageUnavailable) as error:
                    await operation()
                assert PRIVATE not in str(error.value)
            assert await counts(database) == (1, 0, 0)

    asyncio.run(run())


def test_foreign_key_does_not_allow_deleting_an_unresolved_reserved_action(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            with pytest.raises(StorageUnavailable):
                async with database.transaction() as session:
                    await session.execute(delete(actions).where(actions.c.id == preview.id))
            assert await database.open()
            assert await counts(database) == (1, 1, 1)

    asyncio.run(run())


def test_migration_refuses_unresolved_downgrade_and_preserves_prior_schema_rows_when_safe(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, _):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            migrator = SchemaMigrator()
            with pytest.raises(RuntimeError, match="Resolve every temporary logging obligation"):
                async with database._engine.begin() as connection:
                    await connection.run_sync(
                        lambda sync: migrator.downgrade(sync, "0006_performance_probes")
                    )
            assert await counts(database) == (1, 1, 1)
            assert (await database.status()).schema_version == migrator.head
            # Synthetic-only teardown of this obligation, representing resolved recovery.
            async with database.transaction() as session:
                await session.execute(delete(locks))
                await session.execute(delete(actions))
                await session.execute(
                    insert(schedules).values(
                        id="c" * 32,
                        portal=ALICE.portal,
                        actor_key=ALICE.key,
                        actor=ALICE.username,
                        kind="portal_health",
                        interval_seconds=60,
                        enabled=False,
                        created_at=AT,
                        updated_at=AT,
                        version=0,
                    )
                )
            async with database._engine.begin() as connection:
                await connection.run_sync(lambda sync: migrator.downgrade(sync, "0006_performance_probes"))
                assert (
                    await connection.execute(select(func.count()).select_from(schedules))
                ).scalar_one() == 1
                await connection.run_sync(lambda sync: migrator.upgrade(sync))
                assert await connection.run_sync(migrator.current) == migrator.head
                drift = await connection.run_sync(
                    lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
                )
                assert drift == []
                assert sorted((await connection.execute(select(admission_gates.c.name))).scalars().all()) == [
                    "inventory",
                    "metrics",
                    "monitoring",
                    "references",
                    "work",
                ]
            assert await counts(database) == (0, 0, 0)

    asyncio.run(run())


def test_preview_expiring_while_waiting_for_real_sql_admission_is_not_reserved(
    isolated_operation_storage, monkeypatch
):
    import app.monitoring.logs.log_debug_repository as repository

    async def run():
        async with (
            runtime(isolated_operation_storage) as (database, first, _),
            runtime(isolated_operation_storage) as (_, second, clock),
        ):
            capture = inspection()
            preview = await first.create_preview(ALICE, SESSION, capture, confirm=confirm)
            clock.at = AT + timedelta(seconds=119)
            waiting = asyncio.Event()
            original = repository.lock_admission

            async def announced(session):
                waiting.set()
                await original(session)

            task = None
            try:
                async with database.transaction() as session:
                    await original(session)
                    monkeypatch.setattr(repository, "lock_admission", announced)
                    task = asyncio.create_task(
                        second.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
                    )
                    async with asyncio.timeout(5):
                        await waiting.wait()
                    clock.at = AT + timedelta(seconds=120)
                with pytest.raises(OperationsError) as error:
                    await task
                assert error.value.code == "LOG_DEBUG_PREVIEW_EXPIRED"
                assert await counts(database) == (1, 0, 0)
            finally:
                if task is not None:
                    if not task.done():
                        task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_backward_clock_refuses_reservation_without_corrupting_readable_preview(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            clock.at = AT - timedelta(seconds=1)
            with pytest.raises(OperationsError) as error:
                await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_CLOCK_CHANGED"
            assert await counts(database) == (1, 0, 0)
            assert await store.owned(ALICE, preview.id, confirm=confirm) == preview
            clock.at = AT + timedelta(seconds=1)
            reserved = await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            assert await store.owned(ALICE, preview.id, confirm=confirm) == reserved

    asyncio.run(run())


def test_downgrade_locks_shared_admission_before_obligation_checks_on_postgresql(monkeypatch):
    module = SchemaMigrator()._scripts.get_revision("0007_log_debug_obligations").module
    statements = []

    class RecordingBind:
        def execute(self, statement):
            statements.append(statement)
            return SimpleNamespace(scalar_one=lambda: "work")

        def scalar(self, statement):
            statements.append(statement)
            return 1  # One unresolved obligation must prevent any table deletion.

    dropped = []
    monkeypatch.setattr(module.op, "get_context", lambda: SimpleNamespace(as_sql=False))
    monkeypatch.setattr(module.op, "get_bind", lambda: RecordingBind())
    monkeypatch.setattr(module.op, "drop_table", dropped.append)
    with pytest.raises(RuntimeError, match="Resolve every temporary logging obligation"):
        module.downgrade()
    assert len(statements) == 2 and dropped == []
    first = statements[0].compile(dialect=postgresql.dialect())
    assert "admission_gates" in str(first) and "FOR UPDATE" in str(first)
    assert list(first.params.values()) == ["work"]
    assert "log_debug_locks" in str(statements[1].compile(dialect=postgresql.dialect()))


def test_offline_downgrade_refuses_uninspected_obligations(monkeypatch):
    module = SchemaMigrator()._scripts.get_revision("0007_log_debug_obligations").module
    touched = []
    monkeypatch.setattr(module.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(module.op, "get_bind", lambda: touched.append(True))
    with pytest.raises(RuntimeError, match="inspected before an online downgrade"):
        module.downgrade()
    assert touched == []
