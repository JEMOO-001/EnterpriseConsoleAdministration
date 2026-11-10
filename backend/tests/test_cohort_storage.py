"""Forward cohort transactions on migrated private storage and actual trace closing."""

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import delete, select, update
from sqlalchemy.dialects import postgresql

from app.clients.sharing import SharingError
from app.operations.catalog import ErrorClass
from app.operations.policy import OperationsError
from app.operations.records import Actor, RecordScope, TraceOutcome
from app.operations.trace_store import TraceRepository
from app.operations.traces import TraceService
from app.performance.cohort_models import CohortCapture, CohortQueryResult
from app.performance.cohort_storage import COHORT_OPERATION, MAX_CAPTURE_BYTES, CohortStore
from app.performance.network_phases import NetworkPhaseCollection
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import metadata, traces
from app.storage.schema import service_query_cohort_attempts as attempts
from app.storage.schema import service_query_cohort_heads as heads
from tests.operations_support import ManualClock

START = datetime(2026, 10, 17, 10, tzinfo=UTC)
ALICE = Actor.of("https://synthetic.invalid/portal", "Alice")
PROBE, SOURCE = "roads", "gis"
DIGEST = "a" * 64


@asynccontextmanager
async def environment(tmp_path, **options):
    clock = ManualClock(START)
    database = Database(DatabaseLocation.sqlite_file(tmp_path / "cohorts.sqlite3"))
    assert await database.open()
    store = CohortStore(database, clock, **options)
    service = TraceService(
        database, TraceRepository(), clock, RecordScope("Synthetic temporary storage"), store
    )
    try:
        yield database, clock, store, service
    finally:
        await database.close()


def capture(clock, *, duration=3, digest=DIGEST, failed=False):
    started = clock.now()
    clock.advance(0.1)
    query = CohortQueryResult(
        probe=PROBE,
        source=SOURCE,
        status="failed" if failed else "completed",
        checked_at=clock.now(),
        duration_ms=str(duration),
        http_status=None if failed else 200,
        arcgis_code=None,
        error_class=ErrorClass.TIMEOUT if failed else None,
        returned_count=None if failed else 0,
        network_phases=NetworkPhaseCollection(
            status="partial",
            phases=[],
            native_event_names=[],
            unobserved_phase_codes=[],
            issues=[],
            error_class=None,
        ),
    )
    clock.advance(0.1)
    return CohortCapture(
        started_at=started, completed_at=clock.now(), before_digest=digest, after_digest=digest, query=query
    )


async def record(
    store, service, clock, *, duration=3, digest=DIGEST, actor=ALICE, stage=True, failed_step=False
):
    async with service.record_request(actor, COHORT_OPERATION) as recorder:
        writer = store.writer(actor, recorder.trace_id, lambda: None)
        receipt = await writer.begin(PROBE, SOURCE)
        if failed_step:
            with pytest.raises(SharingError):
                async with recorder.request("GET", "serveradmin/services/{service}"):
                    raise SharingError("INVALID_RESPONSE", "Synthetic failure.")
        if stage:
            await writer.stage(receipt, capture(clock, duration=duration, digest=digest))
        clock.advance(0.1)
    clock.advance(1)
    return recorder.trace_id


async def header(database, trace_id):
    async with database.transaction() as session:
        return (
            (
                await session.execute(
                    select(*[column for column in attempts.c if column.name != "payload"]).where(
                        attempts.c.trace_id == trace_id
                    )
                )
            )
            .mappings()
            .one()
        )


def test_provisional_capture_seals_only_with_successful_trace_and_baseline_survives_reopen(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            identifiers = [await record(store, service, clock, duration=value) for value in (1, 2, 3, 4, 5)]
            async with service.record_request(ALICE, COHORT_OPERATION) as recorder:
                receipt = await store.begin(ALICE, recorder.trace_id, PROBE, SOURCE)
                await store.stage(receipt, capture(clock, duration=9))
                pending = await store.read(ALICE, recorder.trace_id)
                assert pending.eligibility == "pending" and pending.reason == "pending"
                assert pending.completed_at is None and pending.baseline.sample_count == 0
                assert not (await header(database, recorder.trace_id)).sealed
                clock.advance(0.1)
            report = await store.read(ALICE, recorder.trace_id)
            assert report.eligibility == "eligible" and report.query.duration_ms == "9"
            assert report.baseline.sample_count == 5 and report.baseline.median_duration_ms == "3"
            assert report.baseline.difference_ms == "6"
            public = report.model_dump_json()
            assert DIGEST not in public
            assert (
                not {"segment", "predecessor_ref", "before_digest", "after_digest"}
                & report.model_dump().keys()
            )
            assert (await header(database, identifiers[0])).segment == (
                await header(database, recorder.trace_id)
            ).segment
            await database.close()
            assert await database.open()
            assert (await store.read(ALICE, recorder.trace_id)).model_dump() == report.model_dump()

    asyncio.run(run())


def test_every_still_running_attempt_blocks_later_captures_and_superseded_finish_cannot_advance_head(
    tmp_path,
):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            a_context = service.record_request(ALICE, COHORT_OPERATION)
            a = await a_context.__aenter__()
            a_receipt = await store.begin(ALICE, a.trace_id, PROBE, SOURCE)
            clock.advance(1)
            b = await record(store, service, clock)
            c = await record(store, service, clock)
            assert (await store.read(ALICE, b)).reason == "overlap"
            assert (await store.read(ALICE, c)).reason == "overlap"
            await store.stage(a_receipt, capture(clock))
            await a_context.__aexit__(None, None, None)
            assert (await store.read(ALICE, a.trace_id)).reason == "superseded"
            async with database.transaction() as session:
                assert (await session.execute(select(heads.c.latest_attempt))).scalar_one() == c
            clock.advance(1)
            d = await record(store, service, clock)
            e = await record(store, service, clock)
            assert (await store.read(ALICE, d)).baseline.sample_count == 0
            assert (await store.read(ALICE, e)).baseline.sample_count == 1

    asyncio.run(run())


def test_two_independent_database_connections_reserve_and_finalize_without_overlapping_eligibility(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            other_database = Database(DatabaseLocation.sqlite_file(tmp_path / "cohorts.sqlite3"))
            assert await other_database.open()
            other_store = CohortStore(other_database, clock)
            other_service = TraceService(
                other_database, TraceRepository(), clock, RecordScope("Synthetic"), other_store
            )
            try:
                contexts = [
                    service.record_request(ALICE, COHORT_OPERATION),
                    other_service.record_request(ALICE, COHORT_OPERATION),
                ]
                recorders = [await context.__aenter__() for context in contexts]
                receipts = await asyncio.gather(
                    store.begin(ALICE, recorders[0].trace_id, PROBE, SOURCE),
                    other_store.begin(ALICE, recorders[1].trace_id, PROBE, SOURCE),
                )
                assert sorted(receipt.head_revision for receipt in receipts) == [1, 2]
                values = [capture(clock), capture(clock)]
                await asyncio.gather(
                    store.stage(receipts[0], values[0]), other_store.stage(receipts[1], values[1])
                )
                await asyncio.gather(*(context.__aexit__(None, None, None) for context in contexts))
                assert all(
                    [
                        (await store.read(ALICE, recorder.trace_id)).eligibility == "ineligible"
                        for recorder in recorders
                    ]
                )
                assert all([(await header(database, recorder.trace_id)).overlap for recorder in recorders])
            finally:
                await other_database.close()

    asyncio.run(run())


def test_changed_digest_and_failed_missing_or_failed_step_traces_break_the_segment_chain(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            a = await record(store, service, clock)
            b = await record(store, service, clock, digest="b" * 64)
            returned_a = await record(store, service, clock)
            assert len({(await header(database, item)).segment for item in (a, b, returned_a)}) == 3
            assert (await store.read(ALICE, returned_a)).baseline.sample_count == 0
            missing = await record(store, service, clock, stage=False)
            assert (await store.read(ALICE, missing)).reason == "capture_missing"
            assert (await store.read(ALICE, missing)).baseline.reason == "capture_missing"
            failed_step = await record(store, service, clock, failed_step=True)
            assert (await store.read(ALICE, failed_step)).reason == "trace_not_successful"
            with pytest.raises(SharingError):
                async with service.record_request(ALICE, COHORT_OPERATION) as recorder:
                    receipt = await store.begin(ALICE, recorder.trace_id, PROBE, SOURCE)
                    await store.stage(receipt, capture(clock))
                    raise SharingError("INVALID_RESPONSE", "Synthetic whole-operation failure.")
            assert (await store.read(ALICE, recorder.trace_id)).reason == "trace_not_successful"
            clock.advance(1)
            after_gap = await record(store, service, clock)
            assert (await store.read(ALICE, after_gap)).baseline.sample_count == 0

    asyncio.run(run())


def test_retention_preserves_missing_parent_gap_and_evicted_head_never_reattaches_by_digest(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            a = await record(store, service, clock)
            b = await record(store, service, clock)
            c = await record(store, service, clock)
            original = (await header(database, c)).segment
            async with database.transaction() as session:
                await TraceRepository().prune(session, ALICE.portal, START - timedelta(days=1), 1)
            assert (await header(database, c)).predecessor_ref == b
            assert (await store.read(ALICE, c)).baseline.sample_count == 0
            async with database.transaction() as session:
                assert not (
                    await session.execute(select(attempts.c.trace_id).where(attempts.c.trace_id.in_((a, b))))
                ).all()
                await session.execute(delete(traces).where(traces.c.id == c))
                assert not (await session.execute(select(heads))).all()
            d = await record(store, service, clock)
            assert (await header(database, d)).segment != original
            assert (await store.read(ALICE, d)).baseline.sample_count == 0

    asyncio.run(run())


def test_owner_case_portal_and_operation_checks_precede_payload_lookup_and_receipts_are_exact(
    tmp_path, monkeypatch
):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            selected = await record(store, service, clock)
            original = store._captures

            async def forbidden(*args):
                raise AssertionError("A private payload was inspected before its owned trace.")

            monkeypatch.setattr(store, "_captures", forbidden)
            for actor in (Actor.of(ALICE.portal, "alice"), Actor.of("https://other.invalid/portal", "Alice")):
                with pytest.raises(OperationsError) as error:
                    await store.read(actor, selected)
                assert error.value.status == 404
            with pytest.raises(OperationsError):
                await store.read(ALICE, "f" * 32)
            monkeypatch.setattr(store, "_captures", original)
            async with service.record_request(ALICE, COHORT_OPERATION) as recorder:
                receipt = await store.begin(ALICE, recorder.trace_id, PROBE, SOURCE)
                value = capture(clock)
                with pytest.raises(OperationsError):
                    await store.writer(ALICE, recorder.trace_id, lambda: None).stage(
                        replace(receipt, actor_key="alice"), value
                    )
                with pytest.raises(ValueError):
                    await store.stage(
                        receipt, value.model_copy(update={"before_digest": "private://untrusted"})
                    )
                await store.stage(receipt, value)
                with pytest.raises(OperationsError):
                    await store.stage(receipt, value)

    asyncio.run(run())


def test_corrupt_private_payloads_are_bounded_in_sql_and_never_skipped_inside_a_baseline_chain(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            a = await record(store, service, clock)
            b = await record(store, service, clock)
            c = await record(store, service, clock)
            async with database.transaction() as session:
                await session.execute(
                    update(attempts)
                    .where(attempts.c.trace_id == b)
                    .values(payload='{"started_at":0,"started_at":1}')
                )
            assert (await store.read(ALICE, c)).baseline.sample_count == 0
            assert (await store.read(ALICE, a)).eligibility == "eligible"
            async with database.transaction() as session:
                value = (
                    await session.execute(select(attempts.c.payload).where(attempts.c.trace_id == c))
                ).scalar_one()
                changed = json.loads(value)
                changed["query"]["duration_ms"] = "19"
                await session.execute(
                    update(attempts).where(attempts.c.trace_id == c).values(payload=json.dumps(changed))
                )
            mismatched = await store.read(ALICE, c)
            assert mismatched.query is None and mismatched.eligibility == "ineligible"
            for payload in ('{"started_at":NaN}', '{"private":"' + "🔒" * (MAX_CAPTURE_BYTES // 2) + '"}'):
                async with database.transaction() as session:
                    await session.execute(
                        update(attempts).where(attempts.c.trace_id == c).values(payload=payload)
                    )
                report = await store.read(ALICE, c)
                assert report.eligibility == "ineligible" and report.query is None
                assert "private" not in report.model_dump_json() and "🔒" not in report.model_dump_json()
            fake_session = SimpleNamespace(get_bind=lambda: SimpleNamespace(dialect=postgresql.dialect()))
            sql = str(select(store._payload_column(fake_session)).compile(dialect=postgresql.dialect()))
            assert "CASE WHEN" in sql and "octet_length" in sql

    asyncio.run(run())


def test_baseline_lookback_is_thirty_days_even_when_retained_history_is_a_year(tmp_path):
    async def run():
        async with environment(tmp_path, retention_days=365) as (database, clock, store, service):
            old = await record(store, service, clock)
            clock.advance(31 * 86400)
            selected = await record(store, service, clock)
            assert (await store.read(ALICE, old)).eligibility == "eligible"
            report = await store.read(ALICE, selected)
            assert report.eligibility == "eligible" and report.baseline.sample_count == 0
            current = await record(store, service, clock)
            assert (await store.read(ALICE, current)).baseline.sample_count == 1

    asyncio.run(run())


@pytest.mark.parametrize("clock_change", [-2, 2])
def test_transaction_completion_cannot_return_expired_or_backward_clock_evidence(
    tmp_path, monkeypatch, clock_change
):
    async def run():
        async with environment(tmp_path, retention_days=1) as (database, clock, store, service):
            selected = await record(store, service, clock)
            row = await header(database, selected)
            if clock_change > 0:
                before_expiry = row.finished_at + timedelta(days=1, seconds=-1)
                clock.advance((before_expiry - clock.now()).total_seconds())
            original = store._transaction

            @asynccontextmanager
            async def delayed_completion():
                async with original() as session:
                    yield session
                clock.advance(clock_change)

            monkeypatch.setattr(store, "_transaction", delayed_completion)
            with pytest.raises(OperationsError) as error:
                await store.read(ALICE, selected)
            assert error.value.status == 404

    asyncio.run(run())


def test_success_authority_revocation_during_sealing_rolls_back_before_commit_and_failure_cleanup_remains_possible(
    tmp_path, monkeypatch
):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            revoked = False

            def confirm():
                if revoked:
                    raise OperationsError(401, "SESSION_ENDED", "The session ended.")

            original = store.after_close

            async def revoke_after_seal(*args):
                nonlocal revoked
                await original(*args)
                revoked = True

            monkeypatch.setattr(store, "after_close", revoke_after_seal)
            with pytest.raises(OperationsError) as error:
                async with service.record_request(ALICE, COHORT_OPERATION, confirm=confirm) as recorder:
                    receipt = await store.begin(ALICE, recorder.trace_id, PROBE, SOURCE, confirm=confirm)
                    await store.stage(receipt, capture(clock), confirm=confirm)
            assert error.value.status == 401
            row = await header(database, recorder.trace_id)
            assert row.state == "staged" and not row.sealed and row.segment is None
            async with database.transaction() as session:
                assert (
                    await session.execute(select(traces.c.status).where(traces.c.id == recorder.trace_id))
                ).scalar_one() == "running"
            monkeypatch.setattr(store, "after_close", original)
            await service._finish(recorder, TraceOutcome("failed", "Synthetic session-ended cleanup."))
            assert (await store.read(ALICE, recorder.trace_id)).reason == "trace_not_successful"

    asyncio.run(run())


def test_backward_clock_never_lowers_highwater_and_owner_admission_refuses_before_inserting(tmp_path):
    async def run():
        async with environment(tmp_path, max_attempts_per_actor=2) as (database, clock, store, service):
            await record(store, service, clock)
            async with database.transaction() as session:
                highwater = (await session.execute(select(heads.c.highwater))).scalar_one()
            clock.advance(-10)
            backwards = await record(store, service, clock)
            assert (await store.read(ALICE, backwards)).reason == "clock_changed"
            async with database.transaction() as session:
                assert (await session.execute(select(heads.c.highwater))).scalar_one() >= highwater
            with pytest.raises(OperationsError) as error:
                async with service.record_request(ALICE, COHORT_OPERATION) as recorder:
                    await store.begin(ALICE, recorder.trace_id, PROBE, SOURCE)
            assert error.value.code == "COHORT_OWNER_LIMIT"
            async with database.transaction() as session:
                assert len((await session.execute(select(attempts.c.trace_id))).all()) == 2

    asyncio.run(run())


def test_migration_rejects_unresolved_downgrade_and_safe_reupgrade_preserves_prior_traces(tmp_path):
    async def run():
        async with environment(tmp_path) as (database, clock, store, service):
            context = service.record_request(ALICE, COHORT_OPERATION)
            recorder = await context.__aenter__()
            await store.begin(ALICE, recorder.trace_id, PROBE, SOURCE)
            migrator = SchemaMigrator()
            with pytest.raises(RuntimeError, match="Finish or reconcile"):
                async with database._engine.begin() as connection:
                    await connection.run_sync(
                        lambda sync: migrator.downgrade(sync, "0009_log_debug_recovery_checks")
                    )
            await context.__aexit__(None, None, None)
            assert (await store.read(ALICE, recorder.trace_id)).reason == "capture_missing"
            async with database._engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: migrator.downgrade(sync, "0009_log_debug_recovery_checks")
                )
                assert (await connection.execute(select(traces.c.id))).scalars().one() == recorder.trace_id
                await connection.run_sync(lambda sync: migrator.upgrade(sync))
                assert (
                    await connection.run_sync(
                        lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
                    )
                    == []
                )
            assert "service_query_cohort_heads" in migrator.offline_sql("postgresql+asyncpg://")

    asyncio.run(run())
