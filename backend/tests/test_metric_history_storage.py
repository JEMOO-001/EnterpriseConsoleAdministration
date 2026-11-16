"""Real migrated private capture history with independent native and capture timestamps."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.models import (
    AgentTelemetry,
    CpuMeasurement,
    DiskLatencyMeasurement,
    DiskMeasurement,
    IisFileTelemetry,
    IisRecord,
    IisTelemetry,
    IssueCode,
    MemoryMeasurement,
    NetworkInterfaceMeasurement,
    WindowsTelemetry,
    issues,
)
from app.monitoring.hosts.database_models import DatabaseMetric, DatabaseMetricResult
from app.monitoring.hosts.host_models import HostMetricResult
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_history_models import MetricCaptureHistoryRequest, completed_capture_hour
from app.monitoring.metrics.metric_history_storage import MAX_CAPTURE_BYTES, MetricCaptureHistoryStorage
from app.monitoring.metrics.metric_storage import MetricCollectionRepository, MetricCollectionStorage
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import metric_collections
from tests.operations_support import ManualClock

NOW = datetime(2026, 10, 16, 12, tzinfo=UTC)
HOUR = NOW - timedelta(hours=1)
OWNER = Actor.of("https://fixture.test/portal", "alice")
FINGERPRINT = "a" * 64
PRIVATE = "private-history-native-path-message-sentinel"


@asynccontextmanager
async def store(path, clock=None):
    database = Database(DatabaseLocation.sqlite_file(path))
    assert await database.open()
    try:
        yield database, MetricCaptureHistoryStorage(database, clock=clock or ManualClock(NOW))
    finally:
        await database.close()


def request(kind="database", source="database-one", hour=HOUR):
    return MetricCaptureHistoryRequest(kind=kind, source=source, hour_start=hour)


def database_report(at, sampled_at=None, **changes):
    values = dict(
        source_ref="database-one",
        engine="postgresql",
        checked_at=at,
        sampled_at=at if sampled_at is None else sampled_at,
        stats_reset_at=at - timedelta(days=30),
        availability="available",
        complete=True,
        metrics=[DatabaseMetric(name="sessions_total", value=0, unit="sessions", kind="gauge")],
        message=PRIVATE,
        interpretation=[PRIVATE],
    )
    values.update(changes)
    return DatabaseMetricResult(**values)


def host_report(at, *, windows_at=None, sampled_at=None):
    return HostMetricResult(
        source_ref="host-one",
        checked_at=at,
        sampled_at=at if sampled_at is None else sampled_at,
        availability="available",
        complete=True,
        message=PRIVATE,
        telemetry=AgentTelemetry(
            checked_at=at,
            windows=WindowsTelemetry(
                checked_at=at if windows_at is None else windows_at,
                cpu=CpuMeasurement(completeness="partial", issues=issues(IssueCode.FIRST_CPU_SAMPLE)),
                memory=MemoryMeasurement(
                    completeness="complete", total_bytes=0, available_bytes=0, used_bytes=0
                ),
                disks=(
                    DiskMeasurement(resource_id="resource-aaaaaaaa", completeness="complete", total_bytes=0),
                ),
            ),
            iis=IisTelemetry(
                checked_at=at,
                files=(
                    IisFileTelemetry(
                        resource_id="resource-bbbbbbbb",
                        completeness="complete",
                        records=(IisRecord(resource_id="resource-cccccccc", timestamp=at, duration_ms=0),),
                    ),
                ),
            ),
        ),
    )


async def seed(database, at=HOUR, *, identifier=1, actor=OWNER, fingerprint=FINGERPRINT, report=None):
    report = report or database_report(at)
    saved = StoredMetricCollection(
        id=f"{identifier:032x}",
        kind="database" if isinstance(report, DatabaseMetricResult) else "host",
        source=report.source_ref,
        checked_at=report.checked_at,
        collected_at=at,
        report=report,
        limitations=[PRIVATE],
    )
    async with database.transaction() as session:
        await session.execute(
            insert(metric_collections).values(
                id=saved.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                kind=saved.kind,
                source=saved.source,
                source_fingerprint=fingerprint,
                collected_at=at,
                oldest_at=report.sampled_at,
                report=saved.model_dump_json(exclude_computed_fields=True),
            )
        )
    return saved


async def read(storage, query=None, *, actor=OWNER, fingerprint=FINGERPRINT, confirm=lambda: None):
    return await storage.read(actor, query or request(), source_fingerprint=fingerprint, confirm=confirm)


def test_completed_capture_hour_revalidates_constructed_inputs_and_exact_bounds():
    oldest = request(hour=NOW - timedelta(days=14))
    assert completed_capture_hour(oldest, NOW).hour_start == oldest.hour_start
    assert completed_capture_hour(request(), NOW).hour_start == HOUR
    for query in (
        request(hour=NOW),
        request(hour=NOW - timedelta(days=14, hours=1)),
        request().model_copy(update={"source": "../private"}),
        request().model_copy(update={"kind": "unexpected"}),
        request().model_copy(update={"hour_start": HOUR + timedelta(seconds=1)}),
        MetricCaptureHistoryRequest.model_construct(
            kind="database", source="database-one", hour_start=HOUR.replace(tzinfo=None)
        ),
    ):
        with pytest.raises(ValueError, match="completed aligned UTC"):
            completed_capture_hour(query, NOW)
    for now in (NOW.replace(tzinfo=None), NOW.astimezone(timezone(timedelta(hours=2))), HOUR):
        with pytest.raises(ValueError):
            completed_capture_hour(request(), now)
    with pytest.raises(ValidationError):
        request(hour=HOUR.astimezone(timezone(timedelta(hours=2))))


def test_capture_hour_is_half_open_and_native_times_are_independent(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            for identifier, at in enumerate(
                (HOUR - timedelta(microseconds=1), HOUR, NOW - timedelta(microseconds=1), NOW), 1
            ):
                await seed(
                    database,
                    at,
                    identifier=identifier,
                    report=database_report(at, sampled_at=HOUR - timedelta(hours=2)),
                )
            history = await read(storage)
            assert [snapshot.id for snapshot in history.snapshots] == [f"{n:032x}" for n in (2, 3)]
            assert history.hour_start == HOUR and history.hour_end == NOW
            assert history.selection_axis == "collected_at" and history.coverage == "not_established"
            for snapshot in history.snapshots:
                assert snapshot.database_metrics[0].value == 0
                assert snapshot.database_metrics[0].exact_value == "0"
                assert snapshot.sampled_at == HOUR - timedelta(hours=2)
                assert snapshot.database_engine == "postgresql"
                assert snapshot.database_scope == "connected_database"
                assert snapshot.stats_reset_at < HOUR - timedelta(days=14)
            serialized = history.model_dump_json()
            assert (
                PRIVATE not in serialized and FINGERPRINT not in serialized and OWNER.portal not in serialized
            )
            assert "complete coverage" in serialized and "must not be summed" in serialized
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


def test_exact_owner_portal_kind_source_and_current_fingerprint_isolation(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            expected = await seed(database)
            await seed(database, identifier=2, actor=Actor.of(OWNER.portal, "Alice"))
            await seed(database, identifier=3, actor=Actor.of("https://other.test/portal", OWNER.username))
            await seed(database, identifier=4, fingerprint="b" * 64)
            await seed(database, identifier=5, report=database_report(HOUR, source_ref="database-two"))
            await seed(database, identifier=6, report=host_report(HOUR))
            assert [item.id for item in (await read(storage)).snapshots] == [expected.id]
            assert not (await read(storage, request(source="missing"))).snapshots
            assert not (await read(storage, actor=Actor.of(OWNER.portal, "nobody"))).snapshots
            assert not (await read(storage, fingerprint="c" * 64)).snapshots

    asyncio.run(run())


def test_projection_preserves_windows_cpu_memory_evidence_and_withholds_disk_iis(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            at = HOUR + timedelta(minutes=10)
            native = HOUR - timedelta(hours=2)
            await seed(
                database, at, report=host_report(at, windows_at=native, sampled_at=at - timedelta(minutes=1))
            )
            history = await read(storage, request("host", "host-one"))
            [snapshot] = history.snapshots
            assert snapshot.windows.checked_at == native
            assert snapshot.checked_at == at and snapshot.sampled_at == at - timedelta(minutes=1)
            assert snapshot.windows.cpu.utilization_percent is None
            assert snapshot.windows.cpu.issues[0].code == IssueCode.FIRST_CPU_SAMPLE
            assert snapshot.windows.memory.used_bytes == 0
            assert snapshot.database_metrics == []
            assert (
                snapshot.database_engine is None
                and snapshot.database_scope is None
                and snapshot.stats_reset_at is None
            )
            serialized = history.model_dump_json()
            for excluded in ("disks", "iis", "resource-", PRIVATE, FINGERPRINT):
                assert excluded not in serialized

    asyncio.run(run())


def network_report(at, *, windows_at=None):
    report = host_report(at, windows_at=windows_at)
    exact = dict.fromkeys(
        (
            "received_bytes",
            "sent_bytes",
            "receive_error_packets",
            "transmit_error_packets",
            "receive_discard_packets",
            "transmit_discard_packets",
        ),
        "0",
    ) | {"received_bytes": str(2**64 - 1)}
    network = (
        NetworkInterfaceMeasurement(resource_id="resource-dddddddd", completeness="complete", **exact),
        NetworkInterfaceMeasurement(
            resource_id="resource-eeeeeeee",
            completeness="unavailable",
            issues=issues(IssueCode.NETWORK_INTERFACE_UNSUPPORTED),
        ),
    )
    windows = report.telemetry.windows.model_copy(update={"network": network})
    report.telemetry = report.telemetry.model_copy(update={"windows": windows})
    return report


def test_projection_carries_exact_network_text_and_legacy_snapshots_project_empty(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            at = HOUR + timedelta(minutes=10)
            await seed(database, at, report=network_report(at))
            await seed(database, at + timedelta(minutes=1), identifier=2, report=host_report(at))
            current, legacy = (await read(storage, request("host", "host-one"))).snapshots
            complete, unsupported = current.windows.network
            assert complete.received_bytes == "18446744073709551615" and complete.sent_bytes == "0"
            assert unsupported.received_bytes is None
            assert unsupported.issues[0].code == IssueCode.NETWORK_INTERFACE_UNSUPPORTED
            assert legacy.windows.network == ()
            async with database.transaction() as session:
                payloads = (
                    (
                        await session.execute(
                            select(metric_collections.c.report).order_by(metric_collections.c.id)
                        )
                    )
                    .scalars()
                    .all()
                )
            assert '"received_bytes":"18446744073709551615"' in payloads[0]
            # The legacy-shaped snapshot stores no network key at all.
            assert "network" not in json.loads(payloads[1])["report"]["telemetry"]["windows"]

    asyncio.run(run())


def test_expired_windows_sample_withholds_its_network_counters(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            at = HOUR + timedelta(minutes=10)
            expired = NOW - timedelta(days=14, microseconds=1)
            await seed(database, at, report=network_report(at, windows_at=expired))
            [snapshot] = (await read(storage, request("host", "host-one"))).snapshots
            assert snapshot.windows is None and not snapshot.source_complete
            assert "18446744073709551615" not in snapshot.model_dump_json()

    asyncio.run(run())


def latency_report(at, *, windows_at=None):
    report = host_report(at, windows_at=windows_at)
    latency = (
        DiskLatencyMeasurement(
            resource_id="resource-dddd0001",
            completeness="complete",
            window_seconds=2.0,
            completed_reads=str(2**53 + 1),
            completed_writes="1",
            read_latency_ms=1e-7,
            write_latency_ms=0.0,
        ),
        DiskLatencyMeasurement(
            resource_id="resource-dddd0002",
            completeness="partial",
            issues=issues(IssueCode.STALE_DISK_LATENCY_SAMPLE),
        ),
    )
    windows = report.telemetry.windows.model_copy(update={"disk_latency": latency})
    report.telemetry = report.telemetry.model_copy(update={"windows": windows})
    return report


def test_projection_carries_exact_latency_counts_and_legacy_snapshots_project_empty(
    isolated_operation_storage,
):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            at = HOUR + timedelta(minutes=10)
            await seed(database, at, report=latency_report(at))
            await seed(database, at + timedelta(minutes=1), identifier=2, report=host_report(at))
            current, legacy = (await read(storage, request("host", "host-one"))).snapshots
            measured, stale = current.windows.disk_latency
            assert measured.completed_reads == "9007199254740993" and measured.read_latency_ms == 1e-7
            assert measured.write_latency_ms == 0.0
            assert (
                stale.window_seconds is None and stale.issues[0].code == IssueCode.STALE_DISK_LATENCY_SAMPLE
            )
            assert legacy.windows.disk_latency == ()
            # Disk-capacity IDs are still never projected beside latency aliases.
            assert "resource-aaaaaaaa" not in current.model_dump_json()

    asyncio.run(run())


def test_expired_windows_sample_withholds_its_latency_evidence(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            at = HOUR + timedelta(minutes=10)
            expired = NOW - timedelta(days=14, microseconds=1)
            await seed(database, at, report=latency_report(at, windows_at=expired))
            [snapshot] = (await read(storage, request("host", "host-one"))).snapshots
            assert snapshot.windows is None and "9007199254740993" not in snapshot.model_dump_json()

    asyncio.run(run())


@pytest.mark.parametrize(
    "sampled_at", [NOW - timedelta(days=14, microseconds=1), NOW + timedelta(seconds=61)]
)
def test_expired_or_future_native_database_values_are_withheld(isolated_operation_storage, sampled_at):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            await seed(database, report=database_report(HOUR, sampled_at=sampled_at))
            [snapshot] = (await read(storage)).snapshots
            assert snapshot.database_metrics == [] and snapshot.sampled_at is None
            assert snapshot.stats_reset_at is None
            assert snapshot.availability == "unavailable" and not snapshot.source_complete

    asyncio.run(run())


@pytest.mark.parametrize(
    "windows_at", [NOW - timedelta(days=14, microseconds=1), NOW + timedelta(seconds=61)]
)
def test_expired_or_future_windows_values_are_withheld(isolated_operation_storage, windows_at):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            await seed(database, report=host_report(HOUR, windows_at=windows_at))
            [snapshot] = (await read(storage, request("host", "host-one"))).snapshots
            assert snapshot.windows is None and snapshot.database_metrics == []
            assert not snapshot.source_complete

    asyncio.run(run())


def test_bounded_oldest_first_order_and_existing_actor_cap(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            # Equal timestamps must use opaque ID as a stable tie breaker.
            for identifier in range(81, 0, -1):
                await seed(database, identifier=identifier)
            history = await read(storage)
            assert [item.id for item in history.snapshots] == [f"{n:032x}" for n in range(1, 81)]
            clock = ManualClock(HOUR + timedelta(minutes=1))
            saved = await MetricCollectionStorage(database, clock=clock).save(
                OWNER, database_report(clock.now()), source_fingerprint=FINGERPRINT, confirm=lambda: None
            )
            async with database.transaction() as session:
                ids = (await session.execute(select(metric_collections.c.id))).scalars().all()
            assert len(ids) == 80 and saved.id in ids
            assert len((await read(storage)).snapshots) == 80

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    ["id", "kind", "source", "collected_at", "checked_at", "report_checked_at", "malformed", "oversized"],
)
def test_corrupt_payload_metadata_is_safely_refused(isolated_operation_storage, change):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            saved = await seed(database)
            payload = json.loads(saved.model_dump_json(exclude_computed_fields=True))
            if change in ("id", "kind", "source"):
                payload[change] = {"id": "f" * 32, "kind": "host", "source": "other"}[change]
            elif change in ("collected_at", "checked_at"):
                payload[change] = (HOUR + timedelta(minutes=1)).isoformat()
            elif change == "report_checked_at":
                payload["report"]["checked_at"] = (HOUR + timedelta(minutes=1)).isoformat()
            encoded = (
                "not-json-" + PRIVATE
                if change == "malformed"
                else (PRIVATE * 100000 if change == "oversized" else json.dumps(payload))
            )
            async with database.transaction() as session:
                await session.execute(update(metric_collections).values(report=encoded))
            with pytest.raises(OperationsError) as failure:
                await read(storage)
            assert failure.value.code == "METRIC_HISTORY_INVALID"
            assert PRIVATE not in str(failure.value) and PRIVATE not in failure.value.message
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


def test_authorization_precedes_storage_and_is_rechecked_after_query(isolated_operation_storage, monkeypatch):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            await seed(database)
            active = False
            touched = []
            original = AsyncSession.execute

            async def execute(session, *args, **kwargs):
                touched.append(True)
                result = await original(session, *args, **kwargs)
                nonlocal active
                active = False
                return result

            def confirm():
                if not active:
                    raise OperationsError(403, "REVOKED", "The current source grant was revoked.")

            monkeypatch.setattr(AsyncSession, "execute", execute)
            with pytest.raises(OperationsError, match="revoked"):
                await read(storage, confirm=confirm)
            assert not touched
            active = True
            with pytest.raises(OperationsError, match="revoked"):
                await read(storage, confirm=confirm)
            assert len(touched) == 1 and database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


@pytest.mark.parametrize("clock_change", ["retention", "backwards", "non_utc"])
def test_post_query_clock_change_withholds_evidence(isolated_operation_storage, monkeypatch, clock_change):
    async def run():
        clock = ManualClock(NOW)
        async with store(isolated_operation_storage, clock) as (database, storage):
            query = request(hour=NOW - timedelta(days=14))
            await seed(database, query.hour_start)
            original = AsyncSession.execute

            async def execute(session, *args, **kwargs):
                result = await original(session, *args, **kwargs)
                if clock_change == "retention":
                    clock.advance(0.000001)
                elif clock_change == "backwards":
                    clock.advance(-1)
                else:
                    clock._now = clock.now().astimezone(timezone(timedelta(hours=1)))
                return result

            monkeypatch.setattr(AsyncSession, "execute", execute)
            with pytest.raises(OperationsError) as failure:
                await read(storage, query)
            assert failure.value.code == "METRIC_HISTORY_CLOCK_CHANGED"
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


def test_native_retention_uses_post_query_clock_and_cancel_releases_session(
    isolated_operation_storage, monkeypatch
):
    async def run():
        clock = ManualClock(NOW)
        async with store(isolated_operation_storage, clock) as (database, storage):
            await seed(database, report=database_report(HOUR, sampled_at=NOW - timedelta(days=14)))
            original = AsyncSession.execute
            entered, release = asyncio.Event(), asyncio.Event()

            async def execute(session, *args, **kwargs):
                result = await original(session, *args, **kwargs)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(AsyncSession, "execute", execute)
            task = asyncio.create_task(read(storage))
            await asyncio.wait_for(entered.wait(), 2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert database._engine.sync_engine.pool.checkedout() == 0
            entered.clear()
            task = asyncio.create_task(read(storage))
            await asyncio.wait_for(entered.wait(), 2)
            clock.advance(1)
            release.set()
            [snapshot] = (await task).snapshots
            assert snapshot.database_metrics == [] and snapshot.sampled_at is None
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


@pytest.mark.parametrize("content", ["ascii", "unicode", "nul"])
def test_combined_byte_limit_withholds_every_payload_in_sql(isolated_operation_storage, monkeypatch, content):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            for identifier in range(1, 6):
                await seed(database, identifier=identifier)
            payload = json.loads(
                (await seed(database, identifier=6)).model_dump_json(exclude_computed_fields=True)
            )
            if content == "unicode":
                payload["report"]["message"] = PRIVATE + "\U0001f600" * 450000
                encoded = json.dumps(payload, ensure_ascii=False)
            elif content == "nul":
                # Corrupt raw NUL text must not defeat SQLite byte admission.
                encoded = PRIVATE + "\0" + "x" * 1800000
            else:
                payload["report"]["message"] = PRIVATE + "x" * 1800000
                encoded = json.dumps(payload)
            assert len(encoded.encode()) < MetricCollectionRepository.MAX_BYTES
            assert len(encoded.encode()) * 6 > MAX_CAPTURE_BYTES
            async with database.transaction() as session:
                await session.execute(update(metric_collections).values(report=encoded))
            observed, calls = [], []
            original = AsyncSession.execute

            async def execute(session, *args, **kwargs):
                calls.append(True)
                result = await original(session, *args, **kwargs)
                frozen = result.freeze()
                observed.extend(frozen.data)
                return frozen()

            monkeypatch.setattr(AsyncSession, "execute", execute)
            with pytest.raises(OperationsError) as failure:
                await read(storage)
            assert failure.value.code == "METRIC_HISTORY_LIMIT"
            assert PRIVATE not in str(failure.value)
            assert len(calls) == 1 and len(observed) == 6
            assert all(row.report is None for row in observed)
            assert all(row.payload_bytes == len(encoded.encode()) for row in observed)
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


def test_byte_budget_counts_only_capped_selected_rows(isolated_operation_storage, monkeypatch):
    async def run():
        async with store(isolated_operation_storage) as (database, storage):
            for identifier in range(1, 4):
                await seed(database, identifier=identifier)
            async with database.transaction() as session:
                await session.execute(
                    update(metric_collections)
                    .where(metric_collections.c.id == f"{3:032x}")
                    .values(report=PRIVATE + "x" * (MAX_CAPTURE_BYTES + 1))
                )
            monkeypatch.setattr(MetricCollectionRepository, "ACTOR_CAP", 2)
            history = await read(storage)
            assert [snapshot.id for snapshot in history.snapshots] == [f"{n:032x}" for n in (1, 2)]
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())
