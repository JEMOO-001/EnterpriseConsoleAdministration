"""Real migrated private statistics reads, SQL byte bounds and postwait fences."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.monitoring.metrics.hour_statistics import MAX_STATISTIC_BYTES
from app.monitoring.metrics.hour_statistics_models import HOUR_STATISTIC_METRICS, STATISTIC_UNITS
from app.monitoring.metrics.hour_statistics_storage import UsageHourStatisticsStorage
from app.monitoring.usage.comparison_models import UsageComparisonRequest
from app.monitoring.usage.rollup_models import UsageRollupBucket
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series
from tests.operations_support import ManualClock

HOUR = datetime(2026, 10, 18, 9, tzinfo=UTC)
END = HOUR + timedelta(hours=1)
NOW = HOUR + timedelta(hours=2)
OWNER = Actor.of("https://fixture.test/portal", "alice")
SOURCE = "a" * 64
VISIBLE = frozenset(HOUR_STATISTIC_METRICS)


def selection(**changes):
    fields = dict(
        source="gis", report_ref="report-" + "a" * 16, resource_ref="resource-" + "b" * 16, hour_start=HOUR
    )
    fields.update(changes)
    return UsageComparisonRequest(**fields)


@asynccontextmanager
async def storage(path, clock=None, source=SOURCE):
    database = Database(DatabaseLocation.sqlite_file(path))
    assert await database.open()
    try:
        yield (
            database,
            UsageHourStatisticsStorage(database, history_source_ref=source, clock=clock or ManualClock(NOW)),
        )
    finally:
        await database.close()


def payload(**changes):
    fields = dict(
        start_at=HOUR,
        end_at=END,
        value=0,
        complete=True,
        covered_seconds=3600.0,
        native_slices=2,
        missing_slices=0,
        excluded_slices=0,
        limitations=[],
    )
    fields.update(changes)
    return UsageRollupBucket(**fields).model_dump_json()


async def seed(database, metric="RequestCount", *, identifier=1, series_changes=None, bucket_changes=None):
    selected = selection()
    header = dict(
        id=f"{identifier:032x}",
        portal=OWNER.portal,
        actor_key=OWNER.key,
        actor=OWNER.username,
        source=selected.source,
        source_ref=SOURCE,
        report_ref=selected.report_ref,
        resource_ref=selected.resource_ref,
        metric=metric,
        unit=STATISTIC_UNITS[metric],
        observed_at=NOW,
    )
    header.update(series_changes or {})
    hourly = dict(
        id=f"{identifier + 100:032x}",
        series_id=header["id"],
        resolution="hourly",
        end_at=END,
        observed_at=NOW,
        payload=payload(),
    )
    hourly.update(bucket_changes or {})
    async with database.transaction() as session:
        await session.execute(insert(series).values(**header))
        await session.execute(insert(buckets).values(**hourly))
    return header["id"]


async def read(store, *, actor=OWNER, query=None, visible=VISIBLE, confirm=lambda: None):
    return await store.read(
        actor,
        query or selection(),
        visible_metrics=visible,
        source_checked_at=NOW,
        confirm=confirm,
    )


def test_actual_sql_reads_five_metrics_partial_values_and_reopens_without_writing(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            for index, metric in enumerate(HOUR_STATISTIC_METRICS, 1):
                partial = metric == "RequestsFailed"
                await seed(
                    database,
                    metric,
                    identifier=index,
                    bucket_changes={
                        "payload": payload(
                            value=0 if index == 1 else index,
                            complete=not partial,
                            covered_seconds=1800.0 if partial else 3600.0,
                            limitations=["uncovered_bucket_time"] if partial else [],
                        )
                    },
                )
            report = await read(store)
            assert [statistic.value for statistic in report.items] == [0, 2, 3, 4, 5]
            assert [statistic.state for statistic in report.items] == [
                "complete",
                "partial",
                "complete",
                "complete",
                "complete",
            ]
            assert report.items[1].covered_seconds == 1800
            assert report.items[4].aggregation == "maximum"
            async with database.transaction() as session:
                assert len((await session.execute(select(buckets.c.id))).all()) == 5
        async with storage(isolated_operation_storage) as (_, reopened):
            assert (await read(reopened)).items == report.items

    asyncio.run(run())


def test_retained_empty_hours_and_overlapping_missing_counts_preserve_partial_zero(
    isolated_operation_storage,
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            partials = [
                dict(value=None, covered_seconds=3600.0, limitations=["numeric_bound_exceeded"]),
                dict(
                    value=None,
                    covered_seconds=0.0,
                    missing_slices=2,
                    limitations=["missing_native_value", "uncovered_bucket_time"],
                ),
                dict(
                    value=0,
                    covered_seconds=1800.0,
                    missing_slices=1,
                    excluded_slices=1,
                    limitations=["missing_native_value", "unknown_slice_start", "uncovered_bucket_time"],
                ),
                dict(
                    value=None,
                    covered_seconds=0.0,
                    excluded_slices=2,
                    limitations=["unknown_slice_start", "uncovered_bucket_time"],
                ),
                dict(value=None, covered_seconds=0.0, native_slices=0, limitations=["no_native_slices"]),
            ]
            for index, (metric, partial) in enumerate(zip(HOUR_STATISTIC_METRICS, partials, strict=True), 1):
                await seed(
                    database,
                    metric,
                    identifier=index,
                    bucket_changes={"payload": payload(complete=False, **partial)},
                )
            report = await read(store)
            assert all(statistic.state == "partial" for statistic in report.items)
            assert [statistic.value for statistic in report.items] == [None, None, 0, None, None]
            assert [statistic.covered_seconds for statistic in report.items] == [3600, 0, 1800, 0, 0]
            assert all(statistic.observed_at == NOW for statistic in report.items)
            assert report.items[2].missing_slices == report.items[2].excluded_slices == 1
            assert report.items[4].native_slices == 0

    asyncio.run(run())


@pytest.mark.parametrize(
    ("dimension", "foreign"),
    [
        ("portal", "https://other.test/portal"),
        ("actor_key", "Alice"),
        ("actor", "Alice"),
        ("source", "GIS"),
        ("source_ref", "b" * 64),
        ("report_ref", "report-" + "b" * 16),
        ("resource_ref", "resource-" + "c" * 16),
    ],
)
def test_every_exact_owner_and_source_dimension_isolates_retained_rows(
    isolated_operation_storage, dimension, foreign
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, series_changes={dimension: foreign})
            report = await read(store)
            assert all(statistic.state == "not_retained" for statistic in report.items)
            assert all(statistic.value is None for statistic in report.items)

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    [
        {"resolution": "five_minutes"},
        {"end_at": END + timedelta(microseconds=1)},
        {"end_at": END - timedelta(microseconds=1)},
        {"end_at": END - timedelta(days=91)},
    ],
)
def test_only_exact_hourly_scalar_endpoints_can_select_a_bucket(isolated_operation_storage, change):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, bucket_changes=change)
            assert (await read(store)).items[0].state == "not_retained"

    asyncio.run(run())


@pytest.mark.parametrize(
    ("header", "hourly"),
    [
        ({"unit": "unverified"}, {}),
        ({"observed_at": END - timedelta(microseconds=1)}, {}),
        ({"observed_at": NOW + timedelta(microseconds=1)}, {}),
        ({"observed_at": NOW - timedelta(seconds=1)}, {}),
        ({}, {"observed_at": END - timedelta(microseconds=1)}),
        ({}, {"observed_at": NOW + timedelta(microseconds=1)}),
        ({}, {"payload": "PRIVATE-NATIVE"}),
        ({}, {"payload": '{"value":0,"value":999}'}),
        ({}, {"payload": payload().replace('"value":0', '"value":NaN')}),
        ({}, {"payload": payload().replace('"native_slices":2', '"native_slices":"2"')}),
        ({}, {"payload": payload(start_at=HOUR + timedelta(microseconds=1))}),
        ({}, {"payload": payload(end_at=END - timedelta(microseconds=1))}),
        ({}, {"payload": payload(value=0.25)}),
        ({}, {"payload": payload(complete=False, covered_seconds=0)}),
        (
            {},
            {
                "payload": payload(
                    value=7, complete=False, missing_slices=2, limitations=["missing_native_value"]
                )
            },
        ),
        (
            {},
            {
                "payload": payload(
                    value=None,
                    complete=False,
                    covered_seconds=1800.0,
                    missing_slices=2,
                    limitations=["missing_native_value", "uncovered_bucket_time"],
                )
            },
        ),
        (
            {},
            {
                "payload": payload(
                    value=7,
                    complete=False,
                    excluded_slices=2,
                    limitations=["overlapping_native_intervals"],
                )
            },
        ),
        (
            {},
            {
                "payload": payload(
                    value=None,
                    complete=False,
                    covered_seconds=1800.0,
                    excluded_slices=2,
                    limitations=["overlapping_native_intervals", "uncovered_bucket_time"],
                )
            },
        ),
        ({}, {"payload": payload(value=7, complete=False, limitations=["numeric_bound_exceeded"])}),
        ({}, {"payload": payload(value=0, complete=False, limitations=["ambiguous_retained_bucket"])}),
    ],
)
def test_retained_scalar_and_json_corruption_withhold_metadata(isolated_operation_storage, header, hourly):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, series_changes=header, bucket_changes=hourly)
            statistic = (await read(store)).items[0]
            assert statistic.state == "invalid_evidence"
            assert statistic.value is statistic.observed_at is statistic.covered_seconds is None
            assert statistic.native_slices is statistic.missing_slices is statistic.excluded_slices is None
            assert statistic.limitations == [] and "PRIVATE-NATIVE" not in statistic.model_dump_json()

    asyncio.run(run())


def test_sql_utf8_limits_precede_projection_and_exact_4096_bytes_remain_eligible(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            original = payload()
            exact = original + " " * (MAX_STATISTIC_BYTES - len(original.encode("utf-8")))
            await seed(database, bucket_changes={"payload": exact})
            assert (await read(store)).items[0].value == 0
            for oversized in (exact + " ", '"' + "🔒" * 1100 + '"', original + "\x00" + " " * 4096):
                async with database.transaction() as session:
                    await session.execute(update(buckets).values(payload=oversized))
                report = await read(store)
                assert report.items[0].state == "invalid_evidence" and "🔒" not in report.model_dump_json()
                statement = store._bucket_statement((f"{1:032x}",), END, NOW)
                async with database.transaction() as session:
                    projected = (await session.execute(statement)).one()
                assert projected.payload is None

    asyncio.run(run())


def test_postgresql_and_sqlite_compile_byte_count_and_duplicate_payload_guards():
    for engine, dialect, expected in (
        ("sqlite", sqlite.dialect(), "length(CAST("),
        ("postgresql", postgresql.dialect(), "octet_length(convert_to("),
    ):
        sql = str(select(UsageHourStatisticsStorage._payload_column(engine)).compile(dialect=dialect))
        assert expected in sql and "CASE WHEN" in sql and "count(*)" in sql
        assert "max(" in sql and "min(" in sql


def test_current_visibility_excludes_hidden_payload_queries(isolated_operation_storage, monkeypatch):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database)
            hidden_id = await seed(
                database, "RequestsFailed", identifier=2, bucket_changes={"payload": "PRIVATE-NATIVE"}
            )
            actual_execute = AsyncSession.execute
            statements = []

            async def capture(session, statement, *args, **kwargs):
                compiled = statement.compile()
                statements.append((str(compiled), compiled.params))
                return await actual_execute(session, statement, *args, **kwargs)

            monkeypatch.setattr(AsyncSession, "execute", capture)
            report = await read(store, visible=frozenset({"RequestCount"}))
            assert report.items[0].value == 0 and report.items[1].state == "not_currently_visible"
            payload_queries = [parameters for sql, parameters in statements if "payload" in sql]
            assert len(payload_queries) == 1
            assert hidden_id not in str(payload_queries)
            assert "PRIVATE-NATIVE" not in report.model_dump_json()
            statements.clear()
            report = await read(store, visible=frozenset())
            assert not statements
            assert all(statistic.state == "not_currently_visible" for statistic in report.items)
            monkeypatch.setattr(AsyncSession, "execute", actual_execute)
            async with database.transaction() as session:
                await session.execute(
                    update(series).where(series.c.metric == "RequestCount").values(unit="unverified")
                )
            monkeypatch.setattr(AsyncSession, "execute", capture)
            statements.clear()
            report = await read(store, visible=frozenset({"RequestCount"}))
            assert report.items[0].state == "invalid_evidence"
            assert not any("payload" in sql for sql, _ in statements)

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage", ["before_sql", "after_headers", "after_payload", "after_transaction", "monotonic_only"]
)
def test_lease_clock_and_retention_fences_recheck_across_storage_waits(
    isolated_operation_storage, monkeypatch, stage
):
    async def run():
        clock = ManualClock(NOW)
        async with storage(isolated_operation_storage, clock=clock) as (database, store):
            await seed(database)
            actual_execute, actual_transaction = AsyncSession.execute, database.transaction
            confirms = 0

            def confirm():
                nonlocal confirms
                confirms += 1
                if stage == "before_sql":
                    raise PermissionError("Lease revoked")

            async def delayed_execute(session, statement, *args, **kwargs):
                response = await actual_execute(session, statement, *args, **kwargs)
                sql = str(statement)
                if stage == "after_headers" and "GROUP BY usage_history_series.metric" in sql:
                    clock.advance(-1)
                if stage == "monotonic_only" and "GROUP BY usage_history_series.metric" in sql:
                    clock._monotonic -= 1
                if stage == "after_payload" and "payload" in sql:
                    clock.advance(90 * 86400)
                return response

            @asynccontextmanager
            async def delayed_transaction():
                async with actual_transaction() as session:
                    yield session
                if stage == "after_transaction":
                    clock.advance(-1)

            monkeypatch.setattr(AsyncSession, "execute", delayed_execute)
            monkeypatch.setattr(database, "transaction", delayed_transaction)
            with pytest.raises((PermissionError, OperationsError, ValueError)):
                await read(store, confirm=confirm)
            assert confirms >= 1
            monkeypatch.setattr(AsyncSession, "execute", actual_execute)
            monkeypatch.setattr(database, "transaction", actual_transaction)
            async with database.transaction() as session:
                assert (await session.execute(select(series.c.id))).scalar_one() == f"{1:032x}"

    asyncio.run(run())


def test_cancelled_payload_wait_releases_the_real_database_connection(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database)
            actual_execute = AsyncSession.execute
            entered = asyncio.Event()

            async def hold_payload(session, statement, *args, **kwargs):
                if "payload" in str(statement):
                    entered.set()
                    await asyncio.Event().wait()
                return await actual_execute(session, statement, *args, **kwargs)

            monkeypatch.setattr(AsyncSession, "execute", hold_payload)
            reading = asyncio.create_task(read(store))
            await asyncio.wait_for(entered.wait(), timeout=2)
            reading.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(reading, timeout=2)
            monkeypatch.setattr(AsyncSession, "execute", actual_execute)
            assert (await asyncio.wait_for(read(store), timeout=2)).items[0].value == 0

    asyncio.run(run())


def test_admission_refuses_noncanonical_owner_source_and_invalid_source_time_before_sql(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):

            async def forbidden_execute(*args, **kwargs):
                raise AssertionError("Invalid admission reached SQL")

            monkeypatch.setattr(AsyncSession, "execute", forbidden_execute)
            for actor in (
                Actor("https://FIXTURE.test/portal", "alice"),
                Actor(OWNER.portal, " alice"),
                Actor(OWNER.portal, ""),
            ):
                with pytest.raises(ValueError):
                    await read(store, actor=actor)
            for source in ("PRIVATE-NATIVE", "A" * 64, "a" * 65):
                with pytest.raises(ValueError):
                    UsageHourStatisticsStorage(database, history_source_ref=source)
            for observed in (END - timedelta(microseconds=1), NOW + timedelta(microseconds=1)):
                with pytest.raises(ValueError):
                    await store.read(
                        OWNER,
                        selection(),
                        visible_metrics=VISIBLE,
                        source_checked_at=observed,
                        confirm=lambda: None,
                    )

    asyncio.run(run())
