"""Scalar-only capture browsing against migrated temporary private storage."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, insert, select, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.performance.cohort_history_models import CohortHistoryRequest
from app.performance.cohort_history_storage import CohortHistoryStorage
from app.performance.cohort_models import COHORT_VERSION
from app.performance.cohort_storage import COHORT_OPERATION, CohortStore
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import service_query_cohort_attempts as attempts
from app.storage.schema import traces
from tests.operations_support import ManualClock

HOUR = datetime(2026, 10, 18, 10, tzinfo=UTC)
NOW = HOUR + timedelta(hours=2)
ALICE = Actor.of("https://synthetic.invalid/portal", "Alice")
QUERY = CohortHistoryRequest(hour_start=HOUR)


@asynccontextmanager
async def environment(tmp_path, *, retention_days=30):
    clock = ManualClock(NOW)
    database = Database(DatabaseLocation.sqlite_file(tmp_path / "capture-index.sqlite3"))
    assert await database.open()
    store = CohortStore(database, clock, retention_days)
    try:
        yield database, clock, store
    finally:
        await database.close()


async def seed(
    database,
    trace_id,
    *,
    actor=ALICE,
    attempt_owner=None,
    start=HOUR,
    status="succeeded",
    finish=...,
    operation=COHORT_OPERATION,
    version=COHORT_VERSION,
    probe="roads",
    source="gis",
    payload="private-synthetic-query-payload",
):
    attempt_owner = actor if attempt_owner is None else attempt_owner
    finish = (None if status == "running" else start + timedelta(seconds=1)) if finish is ... else finish
    async with database.transaction() as session:
        await session.execute(
            insert(traces).values(
                id=trace_id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                operation=operation,
                status=status,
                started_at=start - timedelta(microseconds=1),
                finished_at=finish,
                step_count=0,
                failed_steps=0,
                omitted_steps=0,
                summary="Synthetic operation outcome, not a query verdict.",
            )
        )
        await session.execute(
            insert(attempts).values(
                trace_id=trace_id,
                portal=attempt_owner.portal,
                actor_key=attempt_owner.key,
                actor=attempt_owner.username,
                probe=probe,
                source=source,
                version=version,
                revision=1,
                started_at=start,
                finished_at=finish,
                sealed=status != "running",
                overlap=False,
                state="reserved",
                reason="pending",
                payload=payload,
            )
        )


async def history(store, query=QUERY, actor=ALICE, confirm=lambda: None):
    return await store.history(actor, query, confirm=confirm)


def test_index_lists_saved_reservations_in_half_open_hour_and_stable_order_without_payloads(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store):
            await seed(database, "b" * 32, status="failed")
            await seed(database, "a" * 32, status="running")
            await seed(database, "c" * 32, start=HOUR + timedelta(hours=1, microseconds=-1))
            await seed(database, "d" * 32, start=HOUR - timedelta(microseconds=1))
            await seed(database, "e" * 32, start=HOUR + timedelta(hours=1))
            statements = []

            def inspect(connection, cursor, statement, parameters, context, many):
                statements.append(statement)

            event.listen(database._engine.sync_engine, "before_cursor_execute", inspect)
            try:
                value = await history(store)
            finally:
                event.remove(database._engine.sync_engine, "before_cursor_execute", inspect)
            assert [item.trace_id for item in value.items] == ["a" * 32, "b" * 32, "c" * 32]
            assert [item.status for item in value.items] == ["running", "failed", "succeeded"]
            assert value.items[0].finished_at is None
            assert value.items[1].finished_at == HOUR + timedelta(seconds=1)
            assert not value.truncated and not value.unverified_records
            selects = [
                statement.lower()
                for statement in statements
                if statement.lstrip().lower().startswith("select")
            ]
            assert len(selects) == 1
            for forbidden in (
                "payload",
                "digest",
                "reason",
                "query_duration",
                "step_count",
                "failed_steps",
                "omitted_steps",
                "completed_at",
                "segment",
                "count(",
            ):
                assert forbidden not in selects[0]
            assert "private-synthetic" not in value.model_dump_json()
            assert value.coverage == value.target_association == "not_established"
            await database.close()
            assert await database.open()
            assert (await history(store)).model_dump() == value.model_dump()

    asyncio.run(run())


def test_both_joined_owners_exact_case_portal_operation_and_version_are_required(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store):
            lower = Actor.of(ALICE.portal, "alice")
            other_portal = Actor.of("https://other.invalid/portal", "Alice")
            await seed(database, "a" * 32)
            await seed(database, "b" * 32, actor=lower)
            await seed(database, "c" * 32, actor=other_portal)
            await seed(database, "d" * 32, actor=lower, attempt_owner=ALICE)
            await seed(database, "e" * 32, attempt_owner=lower)
            await seed(database, "f" * 32, operation="performance.service_probe")
            await seed(database, "1" * 32, version="previous-capture-version")
            await seed(database, "2" * 32)
            await seed(database, "3" * 32)
            async with database.transaction() as session:
                await session.execute(
                    update(attempts).where(attempts.c.trace_id == "2" * 32).values(actor="alice")
                )
                await session.execute(update(traces).where(traces.c.id == "3" * 32).values(actor="alice"))
            assert [item.trace_id for item in (await history(store)).items] == ["a" * 32]
            assert [item.trace_id for item in (await history(store, actor=lower)).items] == ["b" * 32]
            assert [item.trace_id for item in (await history(store, actor=other_portal)).items] == ["c" * 32]
            assert (await history(store, actor=Actor.of(ALICE.portal, "Nobody"))).items == []

    asyncio.run(run())


@pytest.mark.parametrize("retention_days,expected", [(1, 1), (30, 30), (365, 30)])
def test_configured_retention_and_thirty_day_cap_reject_expired_hour_before_sql(
    tmp_path, retention_days, expected, monkeypatch
):
    async def run():
        async with environment(tmp_path, retention_days=retention_days) as (database, clock, store):
            await seed(database, "a" * 32)
            clock.advance((HOUR + timedelta(days=expected) - clock.now()).total_seconds())
            value = await history(store)
            assert value.retention_days == expected and len(value.items) == 1
            clock.advance(0.000001)

            def forbidden():
                raise AssertionError("An expired hour must refuse before opening SQL.")

            monkeypatch.setattr(database, "transaction", forbidden)
            with pytest.raises(ValueError, match="outside retained"):
                await history(store)

    asyncio.run(run())


@pytest.mark.parametrize("count", [200, 201])
def test_saved_index_uses_a_single_201_row_sentinel_without_expansion(tmp_path, count, monkeypatch):
    async def run():
        async with environment(tmp_path) as (database, clock, store):
            for number in range(count):
                await seed(database, f"{number:032x}")

            async def forbidden(*args, **kwargs):
                raise AssertionError("A scalar index cannot expand saved cohort reports.")

            monkeypatch.setattr(store, "read", forbidden)
            value = await history(store)
            assert len(value.items) == 200 and value.truncated is (count == 201)
            assert value.items[-1].trace_id == f"{199:032x}"
            assert not value.unverified_records

    asyncio.run(run())


def test_malformed_scalar_rows_are_withheld_without_fabricating_capture_values(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store):
            await seed(database, "a" * 32)
            await seed(database, "b" * 32, source="🔒" * 100_000)
            await seed(database, "c" * 32, probe="not/an/alias")
            await seed(database, "d" * 32, status="unknown" * 10_000)
            await seed(database, "e" * 32, finish=NOW + timedelta(microseconds=1))
            await seed(database, "f" * 32, status="running", finish=HOUR)
            await seed(database, "1" * 32, finish=None)
            await seed(database, "2" * 32, finish=HOUR - timedelta(microseconds=1))
            await seed(database, "3" * 32)
            await seed(database, "4" * 32)
            await seed(database, "g" * 32)
            async with database.transaction() as session:
                await session.execute(
                    update(traces)
                    .where(traces.c.id == "3" * 32)
                    .values(started_at=HOUR + timedelta(microseconds=1))
                )
                await session.execute(
                    update(attempts)
                    .where(attempts.c.trace_id == "4" * 32)
                    .values(finished_at=HOUR + timedelta(seconds=2))
                )
            value = await history(store)
            assert [item.trace_id for item in value.items] == ["a" * 32]
            assert value.unverified_records and not value.truncated
            assert "🔒" not in value.model_dump_json() and "unknown" not in value.model_dump_json()

    asyncio.run(run())


def test_postgresql_projection_counts_utf8_bytes_and_omits_every_query_payload_column():
    class DatabaseProjection:
        engine = "postgresql"

    storage = CohortHistoryStorage(DatabaseProjection(), ManualClock(NOW), 30)
    sql = str(storage._statement(ALICE, QUERY).compile(dialect=postgresql.dialect()))
    assert "convert_to" in sql and "octet_length" in sql and "CASE WHEN" in sql
    for forbidden in (
        "payload",
        "before_digest",
        "after_digest",
        "query_duration_ms",
        "step_count",
        "reason",
        "completed_at",
    ):
        assert forbidden not in sql
    assert "JOIN traces" in sql and "LIMIT" in sql
    assert sql.count(".actor =") == 2 and sql.count(".actor_key =") == 2 and sql.count(".portal =") == 2


def test_migrated_schema_refuses_duplicate_attempts_and_index_does_not_repeat_operations(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store):
            await seed(database, "a" * 32)
            async with database.transaction() as session:
                with pytest.raises(IntegrityError):
                    # Test the real uniqueness constraint inside a savepoint so
                    # the outer storage boundary remains available for the index read.
                    async with session.begin_nested():
                        await session.execute(
                            insert(attempts).values(
                                trace_id="a" * 32,
                                portal=ALICE.portal,
                                actor_key=ALICE.key,
                                actor=ALICE.username,
                                probe="roads",
                                source="gis",
                                version=COHORT_VERSION,
                                revision=2,
                                started_at=HOUR,
                                sealed=False,
                                overlap=False,
                                state="reserved",
                                reason="pending",
                            )
                        )
            value = await history(store)
            assert [item.trace_id for item in value.items] == ["a" * 32]
            assert not value.unverified_records

    asyncio.run(run())


@pytest.mark.parametrize("construction", ["copy", "construct"])
def test_typed_unaligned_history_request_cannot_bypass_before_sql(tmp_path, monkeypatch, construction):
    async def run():
        async with environment(tmp_path) as (database, clock, store):
            query = (
                QUERY.model_copy(update={"hour_start": HOUR + timedelta(seconds=1)})
                if construction == "copy"
                else CohortHistoryRequest.model_construct(hour_start=HOUR + timedelta(seconds=1))
            )

            def forbidden():
                raise AssertionError("An unvalidated copied selection cannot inspect SQL.")

            monkeypatch.setattr(database, "transaction", forbidden)
            with pytest.raises(ValueError):
                await history(store, query=query)

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["session", "cancel", "deadline"])
def test_waiting_read_rechecks_session_and_cancellation_releases_owned_connection(
    tmp_path, monkeypatch, mode
):
    async def run():
        async with environment(tmp_path) as (database, clock, store):
            await seed(database, "a" * 32)
            entered, release = asyncio.Event(), asyncio.Event()
            original = database.transaction
            revoked = False

            def confirm():
                if revoked:
                    raise OperationsError(401, "SESSION_ENDED", "Synthetic session ended.")

            @asynccontextmanager
            async def blocked():
                async with original() as session:
                    execute = session.execute

                    async def pause(statement, *args, **kwargs):
                        entered.set()
                        await release.wait()
                        return await execute(statement, *args, **kwargs)

                    monkeypatch.setattr(session, "execute", pause)
                    yield session

            monkeypatch.setattr(database, "transaction", blocked)
            if mode == "deadline":
                monkeypatch.setattr("app.performance.cohort_history_storage._READ_SECONDS", 0.02)
            task = asyncio.create_task(history(store, confirm=confirm))
            await asyncio.wait_for(entered.wait(), 5)
            if mode == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                if mode == "session":
                    revoked = True
                    release.set()
                with pytest.raises(OperationsError) as error:
                    await asyncio.wait_for(task, 5)
                assert error.value.status == (401 if mode == "session" else 503)
            monkeypatch.setattr(database, "transaction", original)
            async with asyncio.timeout(5):
                async with original() as session:
                    assert (await session.execute(select(traces.c.id))).scalar_one() == "a" * 32

    asyncio.run(run())


@pytest.mark.parametrize("change", ["wall_back", "monotonic_back", "nonfinite", "expired", "release_session"])
def test_post_transaction_admission_refuses_clock_retention_or_session_revocation(
    tmp_path, monkeypatch, change
):
    async def run():
        async with environment(tmp_path, retention_days=1) as (database, clock, store):
            await seed(database, "a" * 32)
            if change == "expired":
                clock.advance((HOUR + timedelta(days=1) - clock.now()).total_seconds())
            original = database.transaction
            revoked = False

            def confirm():
                if revoked:
                    raise OperationsError(401, "SESSION_ENDED", "Synthetic session ended.")

            @asynccontextmanager
            async def changed_after_release():
                nonlocal revoked
                async with original() as session:
                    yield session
                if change == "wall_back":
                    clock.advance(-1)
                elif change == "monotonic_back":
                    old = clock.monotonic()
                    monkeypatch.setattr(clock, "monotonic", lambda: old - 1)
                elif change == "nonfinite":
                    monkeypatch.setattr(clock, "monotonic", lambda: float("nan"))
                elif change == "expired":
                    clock.advance(0.000001)
                else:
                    revoked = True

            monkeypatch.setattr(database, "transaction", changed_after_release)
            with pytest.raises((OperationsError, ValueError)) as error:
                await history(store, confirm=confirm)
            if isinstance(error.value, OperationsError):
                assert error.value.status == (401 if change == "release_session" else 409)
            monkeypatch.setattr(database, "transaction", original)
            async with original() as session:
                assert (await session.execute(select(traces.c.id))).scalar_one() == "a" * 32

    asyncio.run(run())


@pytest.mark.parametrize(
    "actor", [Actor(ALICE.portal + "/", "Alice"), Actor(ALICE.portal, " Alice"), Actor(ALICE.portal, "")]
)
def test_noncanonical_owner_refuses_before_sql(tmp_path, monkeypatch, actor):
    async def run():
        async with environment(tmp_path) as (database, clock, store):

            def forbidden():
                raise AssertionError("A malformed owner cannot inspect SQL.")

            monkeypatch.setattr(database, "transaction", forbidden)
            with pytest.raises(ValueError):
                await history(store, actor=actor)

    asyncio.run(run())
