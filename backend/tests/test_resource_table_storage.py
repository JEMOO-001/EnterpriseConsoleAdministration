"""Migrated private resource/hour reads bound SQL, UTF-8 output and asynchronous leases."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.monitoring.metrics.hour_statistics import MAX_STATISTIC_BYTES
from app.monitoring.metrics.hour_statistics_models import HOUR_STATISTIC_METRICS
from app.monitoring.metrics.resource_table_models import RESOURCE_METRIC_UNITS, UsageResourceHourRequest
from app.monitoring.metrics.resource_table_storage import UsageResourceHourStorage
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.rollup_models import UsageRollupBucket
from app.monitoring.usage.usage_models import ReportDescriptor, UsagePoint, UsageReportResult, UsageSeries
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series
from tests.operations_support import ManualClock

HOUR = datetime(2026, 10, 19, 9, tzinfo=UTC)
END = HOUR + timedelta(hours=1)
NOW = HOUR + timedelta(hours=2)
OWNER = Actor.of("https://fixture.test/portal", "alice")
SOURCE = "a" * 64
REPORT = "report-" + "a" * 16
RESOURCE = "resource-" + "b" * 16
OTHER = "resource-" + "c" * 16
VISIBLE = frozenset({(RESOURCE, "RequestCount"), (OTHER, "RequestsFailed")})


def query(**changes):
    return UsageResourceHourRequest(**(dict(source="gis", report_ref=REPORT, hour_start=HOUR) | changes))


@asynccontextmanager
async def storage(path, *, source=SOURCE, clock=None):
    database = Database(DatabaseLocation.sqlite_file(path))
    assert await database.open()
    try:
        yield (
            database,
            UsageResourceHourStorage(database, history_source_ref=source, clock=clock or ManualClock(NOW)),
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
    return UsageRollupBucket(**(fields | changes)).model_dump_json()


async def seed(database, *, identifier=1, resource=RESOURCE, metric="RequestCount", header=None, hourly=None):
    selected = dict(
        id=f"{identifier:032x}",
        portal=OWNER.portal,
        actor_key=OWNER.key,
        actor=OWNER.username,
        source="gis",
        source_ref=SOURCE,
        report_ref=REPORT,
        resource_ref=resource,
        metric=metric,
        unit=RESOURCE_METRIC_UNITS[metric],
        observed_at=NOW,
    ) | (header or {})
    bucket = dict(
        id=f"{identifier + 1000:032x}",
        series_id=selected["id"],
        resolution="hourly",
        end_at=END,
        observed_at=NOW,
        payload=payload(),
    ) | (hourly or {})
    async with database.transaction() as session:
        await session.execute(insert(series).values(**selected))
        await session.execute(insert(buckets).values(**bucket))
    return selected["id"]


async def read(store, *, actor=OWNER, selected=None, pairs=VISIBLE, observed=NOW, confirm=lambda: None):
    return await store.read(
        actor,
        query() if selected is None else selected,
        visible_pairs=pairs,
        source_checked_at=observed,
        confirm=confirm,
    )


async def seed_average_capture(database, *, averages=(0, 2, 20), counts=(0, 9, 1), count_offset=0):
    samples = [("RequestAvgResponseTime", averages)]
    if counts is not None:
        samples.append(("RequestCount", counts))
    report = UsageReportResult(
        target="gis",
        history_source_ref=SOURCE,
        checked_at=NOW,
        complete=True,
        report=ReportDescriptor(
            report_ref=REPORT, period="LAST_DAY", metrics=[metric for metric, _ in samples]
        ),
        series=[
            UsageSeries(
                resource_ref=RESOURCE,
                metric=metric,
                unit=RESOURCE_METRIC_UNITS[metric],
                points=[
                    UsagePoint(
                        end_at=HOUR
                        + timedelta(minutes=30 * index + (count_offset if metric == "RequestCount" else 0)),
                        value=value,
                        missing="not_reported" if value is None else None,
                    )
                    for index, value in enumerate(values)
                ],
            )
            for metric, values in samples
        ],
    )
    await CollectionStorage(database, clock=ManualClock(NOW)).save(OWNER, report, confirm=lambda: None)


def test_many_resources_use_two_selects_and_keep_per_resource_zero_partial_unknown(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            pairs = frozenset((f"resource-{index:016x}", "RequestCount") for index in range(40))
            for index, (resource, _) in enumerate(sorted(pairs), 1):
                await seed(
                    database,
                    identifier=index,
                    resource=resource,
                    hourly={"payload": payload(value=index - 1)},
                )
            execute = AsyncSession.execute
            calls = []

            async def capture(session, statement, *args, **kwargs):
                result = await execute(session, statement, *args, **kwargs)
                calls.append(str(statement))
                return result

            monkeypatch.setattr(AsyncSession, "execute", capture)
            reports = await read(store, pairs=pairs)
            assert len(calls) == 2 and all(statement.lstrip().startswith("SELECT") for statement in calls)
            assert len(reports) == 40
            assert [item.resource_ref for item in reports] == sorted(resource for resource, _ in pairs)
            assert [item.statistics.items[0].value for item in reports] == list(range(40))
            assert all(item.statistics.items[0].state == "complete" for item in reports)
            assert all(item.statistics.items[1].state == "not_currently_visible" for item in reports)
            assert all(
                item.statistics.checked_at == NOW and item.statistics.source_checked_at == NOW
                for item in reports
            )
            calls.clear()
            assert await read(store, pairs=frozenset()) == [] and calls == []
            monkeypatch.setattr(AsyncSession, "execute", execute)
        async with storage(isolated_operation_storage) as (_, reopened):
            assert [item.statistics.items[0].value for item in await read(reopened, pairs=pairs)] == list(
                range(40)
            )

    asyncio.run(run())


def test_cross_pair_hidden_series_are_not_read_or_conflated_with_absent_visible_metrics(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database)
            await seed(
                database,
                identifier=2,
                resource=OTHER,
                metric="RequestsFailed",
                hourly={
                    "payload": payload(
                        value=2, complete=False, covered_seconds=1800.0, limitations=["uncovered_bucket_time"]
                    )
                },
            )
            hidden = await seed(database, identifier=3, resource=OTHER, hourly={"payload": "PRIVATE-NATIVE"})
            execute = AsyncSession.execute
            captured = []

            async def capture(session, statement, *args, **kwargs):
                captured.append(statement.compile().params)
                return await execute(session, statement, *args, **kwargs)

            monkeypatch.setattr(AsyncSession, "execute", capture)
            reports = await read(store)
            assert reports[0].statistics.items[0].value == 0
            assert (
                reports[1].statistics.items[1].state == "partial"
                and reports[1].statistics.items[1].value == 2
            )
            assert reports[1].statistics.items[0].state == "not_currently_visible"
            assert hidden not in str(captured[1])
            missing = await read(store, pairs=frozenset({(RESOURCE, "RequestsTimedOut")}))
            assert missing[0].statistics.items[2].state == "not_retained"
            assert "PRIVATE-NATIVE" not in "".join(item.model_dump_json() for item in reports)

    asyncio.run(run())


@pytest.mark.parametrize(
    "dimension,foreign",
    [
        ("portal", "https://other.test/portal"),
        ("actor_key", "Alice"),
        ("actor", "Alice"),
        ("source", "GIS"),
        ("source_ref", "b" * 64),
        ("report_ref", "report-" + "b" * 16),
        ("resource_ref", OTHER),
    ],
)
def test_private_owner_source_and_exact_resource_metric_pairs_are_isolated(
    isolated_operation_storage, dimension, foreign
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, header={dimension: foreign})
            reports = await read(store, pairs=frozenset({(RESOURCE, "RequestCount")}))
            assert len(reports) == 1 and reports[0].statistics.items[0].state == "not_retained"
            assert reports[0].statistics.items[0].value is None
        async with storage(isolated_operation_storage, source="c" * 64) as (_, retargeted):
            assert (await read(retargeted))[0].statistics.items[0].state == "not_retained"

    asyncio.run(run())


@pytest.mark.parametrize(
    "header",
    [
        {"unit": "unverified"},
        {"id": "PRIVATE-NATIVE"},
        {"observed_at": END - timedelta(microseconds=1)},
        {"observed_at": NOW + timedelta(microseconds=1)},
    ],
)
def test_invalid_scalar_headers_never_acquire_payloads(isolated_operation_storage, monkeypatch, header):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, header=header, hourly={"payload": "PRIVATE-NATIVE"})
            execute = AsyncSession.execute
            statements = []

            async def capture(session, statement, *args, **kwargs):
                statements.append(str(statement))
                return await execute(session, statement, *args, **kwargs)

            monkeypatch.setattr(AsyncSession, "execute", capture)
            statistic = (await read(store))[0].statistics.items[0]
            assert statistic.state == "invalid_evidence" and statistic.value is None
            assert len(statements) == 1 and "payload" not in statements[0]

    asyncio.run(run())


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "PRIVATE-NATIVE" + "🔒" * 1024),
        ("id", "🔒" * 32),
        ("unit", "PRIVATE-NATIVE" + "🔒" * 1024),
    ],
)
def test_oversized_corrupt_scalar_text_is_withheld_by_sql_before_python(
    isolated_operation_storage, monkeypatch, field, value
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, header={field: value}, hourly={"payload": "PRIVATE-NATIVE"})
            async with database.transaction() as session:
                scalars = (
                    await session.execute(store._series_statement(OWNER, query(), tuple(sorted(VISIBLE))))
                ).all()
            assert len(scalars) == 1 and getattr(scalars[0], field) is None
            assert value not in repr(scalars)
            execute = AsyncSession.execute
            statements = []

            async def capture(session, statement, *args, **kwargs):
                statements.append(str(statement))
                return await execute(session, statement, *args, **kwargs)

            monkeypatch.setattr(AsyncSession, "execute", capture)
            statistic = (await read(store))[0].statistics.items[0]
            assert statistic.state == "invalid_evidence" and statistic.value is None
            assert len(statements) == 1 and "payload" not in statements[0]

    asyncio.run(run())


@pytest.mark.parametrize(
    "raw",
    [
        "PRIVATE-NATIVE",
        '{"value":0,"value":999}',
        payload().replace('"value":0', '"value":NaN'),
        payload().replace('"native_slices":2', '"native_slices":"2"'),
        payload(start_at=HOUR + timedelta(microseconds=1)),
        payload(value=0.25),
        payload(value=7, complete=False, missing_slices=2, limitations=["missing_native_value"]),
        payload(value=7, complete=False, limitations=["numeric_bound_exceeded"]),
        payload(value=0, complete=False, limitations=["ambiguous_retained_bucket"]),
    ],
)
def test_corrupt_retained_metadata_withholds_value_and_all_coverage(isolated_operation_storage, raw):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, hourly={"payload": raw})
            item = (await read(store))[0].statistics.items[0]
            assert item.state == "invalid_evidence"
            assert item.value is item.observed_at is item.covered_seconds is None
            assert item.native_slices is item.missing_slices is item.excluded_slices is None
            assert item.limitations == []
            assert "PRIVATE-NATIVE" not in item.model_dump_json()

    asyncio.run(run())


def test_all_five_metric_units_and_valid_empty_partial_hours_preserve_scope(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            pairs = frozenset((RESOURCE, metric) for metric in HOUR_STATISTIC_METRICS)
            for index, metric in enumerate(HOUR_STATISTIC_METRICS, 1):
                raw = payload(value=0.25 if metric == "RequestMaxResponseTime" else 0)
                if metric == "RequestsTimedOut":
                    raw = payload(
                        value=None,
                        complete=False,
                        covered_seconds=0.0,
                        native_slices=0,
                        limitations=["no_native_slices"],
                    )
                await seed(database, identifier=index, metric=metric, hourly={"payload": raw})
            reports = await read(store, pairs=pairs)
            assert len(reports) == 1
            assert [(item.state, item.value) for item in reports[0].statistics.items] == [
                ("complete", 0),
                ("complete", 0),
                ("partial", None),
                ("complete", 0.25),
                ("complete", 0),
            ]
            assert [item.aggregation for item in reports[0].statistics.items] == [
                "sum",
                "sum",
                "sum",
                "maximum",
                "maximum",
            ]

    asyncio.run(run())


def test_sql_actual_utf8_byte_bound_excludes_oversized_multibyte_before_python(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            original = payload()
            exact = original + " " * (MAX_STATISTIC_BYTES - len(original.encode("utf-8")))
            identifier = await seed(database, hourly={"payload": exact})
            assert (await read(store))[0].statistics.items[0].value == 0
            for oversized in (exact + " ", '"' + "🔒" * 1100 + '"', original + "\x00" + " " * 4096):
                async with database.transaction() as session:
                    await session.execute(update(buckets).values(payload=oversized))
                async with database.transaction() as session:
                    projected = (
                        await session.execute(store._bucket_statement((identifier,), END, NOW))
                    ).one()
                assert projected.payload is None
                assert (await read(store))[0].statistics.items[0].state == "invalid_evidence"

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["series", "bucket"])
def test_duplicate_aggregate_groups_are_unavailable_without_exposing_ambiguous_payloads(
    isolated_operation_storage, monkeypatch, stage
):
    # Current migrated constraints prevent duplicates; simulate only the scalar result
    # of a legacy/corrupt group while keeping the real migrated read and transaction.
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database)
            execute = AsyncSession.execute
            payload_reads = 0

            async def duplicate(session, statement, *args, **kwargs):
                nonlocal payload_reads
                actual = await execute(session, statement, *args, **kwargs)
                is_bucket = "payload" in str(statement)
                payload_reads += is_bucket
                if (stage == "bucket") == is_bucket:
                    rows = actual.all()
                    fields = dict(rows[0]._mapping)
                    fields["bucket_count" if is_bucket else "series_count"] = 2
                    if is_bucket:
                        fields["payload"] = None
                    return SimpleNamespace(all=lambda: [SimpleNamespace(**fields)])
                return actual

            monkeypatch.setattr(AsyncSession, "execute", duplicate)
            statistic = (await read(store))[0].statistics.items[0]
            assert statistic.state == "invalid_evidence" and statistic.value is None
            assert statistic.observed_at is statistic.native_slices is None
            assert payload_reads == (1 if stage == "bucket" else 0)

    asyncio.run(run())


def test_postgresql_compile_uses_tuple_scope_and_utf8_byte_limited_grouped_payload():
    class DatabaseShape:
        engine = "postgresql"

    store = UsageResourceHourStorage(DatabaseShape(), history_source_ref=SOURCE)
    statement = store._series_statement(OWNER, query(), tuple(sorted(VISIBLE)))
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "(usage_history_series.resource_ref, usage_history_series.metric) IN" in sql
    assert "GROUP BY usage_history_series.resource_ref, usage_history_series.metric" in sql
    assert "octet_length(convert_to(usage_history_series.id" in sql and "CASE WHEN" in sql
    for engine, dialect, expected in (
        ("sqlite", sqlite.dialect(), "length(CAST("),
        ("postgresql", postgresql.dialect(), "octet_length(convert_to("),
    ):
        sql = str(select(UsageResourceHourStorage._payload_column(engine)).compile(dialect=dialect))
        assert expected in sql and "CASE WHEN" in sql and "count(*)" in sql and "max(" in sql


def test_invalid_input_and_unbounded_pair_work_is_refused_before_sql(isolated_operation_storage, monkeypatch):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):

            async def forbidden(*args, **kwargs):
                raise AssertionError("Invalid admission reached SQL")

            monkeypatch.setattr(AsyncSession, "execute", forbidden)
            for actor in (
                Actor("https://FIXTURE.test/portal", "alice"),
                Actor(OWNER.portal, " alice"),
                Actor(OWNER.portal, ""),
            ):
                with pytest.raises(ValueError):
                    await read(store, actor=actor)
            for source in ("PRIVATE-NATIVE", "A" * 64, "a" * 65):
                with pytest.raises(ValueError):
                    UsageResourceHourStorage(database, history_source_ref=source)
            for pairs in (
                frozenset((f"resource-{index:016x}", "RequestCount") for index in range(41)),
                {(RESOURCE, "RequestCount")},
                frozenset({(RESOURCE, "RequestP95ResponseTime")}),
            ):
                with pytest.raises(ValueError):
                    await read(store, pairs=pairs)
            for observed in (
                END - timedelta(microseconds=1),
                NOW + timedelta(microseconds=1),
                NOW.replace(tzinfo=None),
            ):
                with pytest.raises(ValueError):
                    await read(store, observed=observed)
            with pytest.raises(ValueError):
                await read(
                    store, selected=query().model_copy(update={"hour_start": HOUR + timedelta(minutes=1)})
                )

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage",
    [
        "before_sql",
        "after_headers",
        "after_payload",
        "after_transaction",
        "monotonic_only",
        "revoked_after_release",
    ],
)
def test_clock_retention_and_session_fences_survive_waits_and_transaction_release(
    isolated_operation_storage, monkeypatch, stage
):
    async def run():
        clock = ManualClock(NOW)
        async with storage(isolated_operation_storage, clock=clock) as (database, store):
            await seed(database)
            execute, transaction = AsyncSession.execute, database.transaction
            released = False

            def confirm():
                if stage == "before_sql" or stage == "revoked_after_release" and released:
                    raise PermissionError("Lease revoked")

            async def delayed(session, statement, *args, **kwargs):
                result = await execute(session, statement, *args, **kwargs)
                is_bucket = "payload" in str(statement)
                if stage == "after_headers" and not is_bucket:
                    clock.advance(-1)
                if stage == "monotonic_only" and not is_bucket:
                    clock._monotonic -= 1
                if stage == "after_payload" and is_bucket:
                    clock.advance(90 * 86400)
                return result

            @asynccontextmanager
            async def delayed_transaction():
                nonlocal released
                async with transaction() as session:
                    yield session
                released = True
                if stage == "after_transaction":
                    clock.advance(-1)

            monkeypatch.setattr(AsyncSession, "execute", delayed)
            monkeypatch.setattr(database, "transaction", delayed_transaction)
            with pytest.raises((PermissionError, OperationsError, ValueError)):
                await read(store, confirm=confirm)
            monkeypatch.setattr(AsyncSession, "execute", execute)
            monkeypatch.setattr(database, "transaction", transaction)
            async with database.transaction() as session:
                assert (await session.execute(select(series.c.id))).scalar_one() == f"{1:032x}"

    asyncio.run(run())


def test_cancelled_payload_wait_releases_owned_connection_and_can_read_again(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database)
            execute = AsyncSession.execute
            entered = asyncio.Event()

            async def held(session, statement, *args, **kwargs):
                if "payload" in str(statement):
                    entered.set()
                    await asyncio.Event().wait()
                return await execute(session, statement, *args, **kwargs)

            monkeypatch.setattr(AsyncSession, "execute", held)
            reading = asyncio.create_task(read(store))
            await asyncio.wait_for(entered.wait(), timeout=2)
            reading.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(reading, timeout=2)
            monkeypatch.setattr(AsyncSession, "execute", execute)
            assert (await asyncio.wait_for(read(store), timeout=2))[0].statistics.items[0].value == 0

    asyncio.run(run())


def test_real_capture_materializes_unequal_request_weights_and_avg_only_visibility(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed_average_capture(database)
            async with database.transaction() as session:
                count_identifier = (
                    await session.execute(select(series.c.id).where(series.c.metric == "RequestCount"))
                ).scalar_one()
            execute = AsyncSession.execute
            calls = []

            async def capture(session, statement, *args, **kwargs):
                result = await execute(session, statement, *args, **kwargs)
                calls.append(statement.compile().params)
                return result

            monkeypatch.setattr(AsyncSession, "execute", capture)
            rows = await read(store, pairs=frozenset({(RESOURCE, "RequestAvgResponseTime")}))
            assert len(calls) == 2
            assert count_identifier not in str(calls[1])
            assert len(rows) == 1 and rows[0].average_visible
            assert all(item.state == "not_currently_visible" for item in rows[0].statistics.items)
            average = rows[0].average
            assert average.eligible and average.reason == "eligible"
            assert average.value_seconds == pytest.approx(3.8)
            assert average.value_seconds != 11.0
            assert average.observed_at == NOW
            monkeypatch.setattr(AsyncSession, "execute", execute)
            both = (
                await read(
                    store,
                    pairs=frozenset({(RESOURCE, "RequestAvgResponseTime"), (RESOURCE, "RequestCount")}),
                )
            )[0]
            assert both.statistics.items[0].state == "complete" and both.statistics.items[0].value == 10
            assert both.average == average
        async with storage(isolated_operation_storage) as (_, reopened):
            persisted = await read(reopened, pairs=frozenset({(RESOURCE, "RequestAvgResponseTime")}))
            assert persisted[0].average == average

    asyncio.run(run())


@pytest.mark.parametrize(
    "capture,expected",
    [
        ({"averages": (0, 0, 0)}, 0.0),
        ({"counts": (0, 0, 0)}, None),
        ({"counts": (0, 9, None)}, None),
        ({"counts": None}, None),
        ({"count_offset": 15}, None),
    ],
)
def test_real_average_captures_distinguish_genuine_zero_from_unusable_weights(
    isolated_operation_storage, capture, expected
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed_average_capture(database, **capture)
            average = (await read(store, pairs=frozenset({(RESOURCE, "RequestAvgResponseTime")})))[0].average
            assert average.value_seconds == expected
            assert average.eligible == (expected is not None)
            if expected is None:
                assert average.observed_at is None

    asyncio.run(run())


def test_all_forty_average_pairs_keep_two_selects_and_actual_utf8_payload_budget(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            pairs = frozenset((f"resource-{index:016x}", "RequestAvgResponseTime") for index in range(40))
            raw = payload(value=3.8)
            exact = raw + " " * (MAX_STATISTIC_BYTES - len(raw.encode("utf-8")))
            for index, (resource, metric) in enumerate(sorted(pairs), 1):
                await seed(
                    database, identifier=index, resource=resource, metric=metric, hourly={"payload": exact}
                )
            execute = AsyncSession.execute
            output_bytes = []

            async def capture(session, statement, *args, **kwargs):
                result = await execute(session, statement, *args, **kwargs)
                rows = result.all()
                output_bytes.append(
                    sum(len(row.payload.encode("utf-8")) for row in rows if getattr(row, "payload", None))
                )
                return SimpleNamespace(all=lambda: rows)

            monkeypatch.setattr(AsyncSession, "execute", capture)
            rows = await read(store, pairs=pairs)
            assert len(rows) == 40 and all(row.average.eligible for row in rows)
            assert output_bytes == [0, 40 * MAX_STATISTIC_BYTES]
            assert all(
                all(item.state == "not_currently_visible" for item in row.statistics.items) for row in rows
            )
            monkeypatch.setattr(AsyncSession, "execute", execute)
            async with database.transaction() as session:
                await session.execute(update(buckets).values(payload='"' + "🔒" * 1100 + '"'))
            rows = await read(store, pairs=pairs)
            assert all(not row.average.eligible and row.average.value_seconds is None for row in rows)

    asyncio.run(run())


@pytest.mark.parametrize(
    "header,hourly",
    [
        ({"unit": "requests"}, {}),
        ({"observed_at": END - timedelta(microseconds=1)}, {}),
        ({"observed_at": NOW + timedelta(microseconds=1)}, {}),
        ({"observed_at": NOW - timedelta(microseconds=1)}, {}),
        ({}, {"observed_at": END - timedelta(microseconds=1)}),
        ({}, {"observed_at": NOW + timedelta(microseconds=1)}),
        ({}, {"payload": '{"value":0,"value":999}'}),
        ({}, {"payload": payload().replace('"value":0', '"value":NaN')}),
        ({}, {"payload": payload(value=3.8, complete=False, limitations=["request_count_weight_missing"])}),
    ],
)
def test_average_scalar_and_bucket_corruption_cannot_become_rankable(
    isolated_operation_storage, header, hourly
):
    async def run():
        async with storage(isolated_operation_storage) as (database, store):
            await seed(database, metric="RequestAvgResponseTime", header=header, hourly=hourly)
            average = (await read(store, pairs=frozenset({(RESOURCE, "RequestAvgResponseTime")})))[0].average
            assert not average.eligible and average.value_seconds is None
            if average.reason != "incomplete_hour":
                assert average.observed_at is None

    asyncio.run(run())
