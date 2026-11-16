"""Real migrated private history: corrections, retention, source visibility and revocation."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import pytest
from pydantic import ValidationError
from sqlalchemy import func, insert, select

from app.clients.sharing import PortalAuthenticationError
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.storage import CollectionRepository, CollectionStorage, StoredCollection
from app.monitoring.usage.history_models import UsageHistoryRequest
from app.monitoring.usage.history_storage import UsageHistoryRepository, UsageHistoryStorage
from app.monitoring.usage.usage_models import ReportDescriptor, UsagePoint, UsageReportResult, UsageSeries
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import (
    monitoring_collections,
    usage_history_buckets,
    usage_history_series,
    usage_native_slices,
)
from tests.operations_support import ManualClock, browser, console, ok, sign_in, sign_out
from tests.test_monitoring_api import SERVER, portal  # noqa: F401

pytestmark = pytest.mark.usefixtures("portal")
REF = "report-" + "a" * 16
RESOURCE = "resource-" + "b" * 16
SOURCE = "c" * 64


def history_storage(database, repository=None, *, clock=None, source_ref=SOURCE):
    return UsageHistoryStorage(database, repository, clock=clock, history_source_ref=source_ref)


def evidence(clock, *, base=None, counts=(999, 1, 0), average=None):
    base = base or clock.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    metrics = {"RequestCount": ("requests", counts)}
    if average is not None:
        metrics["RequestAvgResponseTime"] = ("seconds", average)
    return UsageReportResult(
        history_source_ref=SOURCE,
        target="gis",
        checked_at=clock.now(),
        complete=True,
        report=ReportDescriptor(report_ref=REF, period="LAST_DAY", metrics=list(metrics)),
        series=[
            UsageSeries(
                resource_ref=RESOURCE,
                metric=metric,
                unit=unit,
                points=[
                    UsagePoint(
                        end_at=base + timedelta(minutes=5 * index),
                        value=value,
                        missing="not_reported" if value is None else None,
                    )
                    for index, value in enumerate(values)
                ],
            )
            for metric, (unit, values) in metrics.items()
        ],
    )


def query(report, **values):
    first = report.series[0].points[0].end_at
    return UsageHistoryRequest(
        source=report.target,
        report_ref=report.report.report_ref,
        resource_ref=report.series[0].resource_ref,
        metric="RequestCount",
        resolution="five_minutes",
        from_time=first,
        to_time=first + timedelta(minutes=10),
        **values,
    )


async def counts(database):
    async with database.transaction() as session:
        return [
            (await session.execute(select(func.count()).select_from(table))).scalar_one()
            for table in (usage_history_series, usage_native_slices, usage_history_buckets)
        ]


def test_repeated_native_reports_replace_slices_and_preserve_known_zero():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            history = history_storage(app.state.operations.database, clock=clock)
            original = evidence(clock)
            await storage.save(actor, original, confirm=lambda: None)
            await storage.save(actor, original, confirm=lambda: None)
            result = await history.query(actor, query(original), confirm=lambda: None)
            assert [item.value for item in result.buckets] == [1, 0]
            assert result.complete and all(item.complete for item in result.buckets)
            assert (await counts(app.state.operations.database))[1] == 3
            clock.advance(1)
            corrected = evidence(clock, base=original.series[0].points[0].end_at, counts=(999, 7, None))
            await storage.save(actor, corrected, confirm=lambda: None)
            result = await history.query(actor, query(original), confirm=lambda: None)
            assert [item.value for item in result.buckets] == [7, None]
            assert not result.complete and "missing_native_value" in result.buckets[1].limitations
            await storage.save(actor, original, confirm=lambda: None)
            result = await history.query(actor, query(original), confirm=lambda: None)
            assert [item.value for item in result.buckets] == [7, None]

    asyncio.run(run())


def test_equal_observed_conflicts_are_unknown_instead_of_arbitrary_winner():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            first = evidence(clock)
            await storage.save(actor, first, confirm=lambda: None)
            await storage.save(
                actor,
                evidence(clock, base=first.series[0].points[0].end_at, counts=(999, 20, 0)),
                confirm=lambda: None,
            )
            result = await history_storage(app.state.operations.database, clock=clock).query(
                actor, query(first), confirm=lambda: None
            )
            assert result.buckets[0].value is None and not result.buckets[0].complete
            assert "missing_native_value" in result.buckets[0].limitations

    asyncio.run(run())


def test_full_report_projects_widths_before_raw_retention_and_buckets_survive_expiry():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            history = history_storage(app.state.operations.database, clock=clock)
            old = evidence(
                clock, base=clock.now().replace(minute=0, second=0, microsecond=0) - timedelta(days=20)
            )
            saved = await storage.save(actor, old, confirm=lambda: None)
            assert saved.report.series[0].points == [] and not saved.report.complete
            assert (await counts(app.state.operations.database))[1] == 0
            result = await history.query(actor, query(old), confirm=lambda: None)
            assert [bucket.value for bucket in result.buckets] == [1, 0] and result.complete
            clock.advance(30 * 86400)
            async with app.state.operations.database.transaction() as session:
                await CollectionRepository(clock).prune(session, actor.portal, clock.now())
            assert (await history.query(actor, query(old), confirm=lambda: None)).complete
            clock.advance(320 * 86400)
            async with app.state.operations.database.transaction() as session:
                await CollectionRepository(clock).prune(session, actor.portal, clock.now())
            assert (await counts(app.state.operations.database))[1:] == [0, 0]
            missing = await history.query(actor, query(old), confirm=lambda: None)
            assert not missing.complete and all(item.value is None for item in missing.buckets)

    asyncio.run(run())


def test_existing_buckets_survive_raw_idle_prune_and_restart():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            original = evidence(clock)
            await CollectionStorage(app.state.operations.database, clock=clock).save(
                actor, original, confirm=lambda: None
            )
            clock.advance(15 * 86400)
            async with app.state.operations.database.transaction() as session:
                await CollectionRepository(clock).prune(session, actor.portal, clock.now())
            assert (await counts(app.state.operations.database))[1] == 0
        async with console() as restarted:
            result = await history_storage(restarted.state.operations.database, clock=clock).query(
                actor, query(original), confirm=lambda: None
            )
            assert result.complete and [item.value for item in result.buckets] == [1, 0]

    asyncio.run(run())


def test_corrected_request_counts_refresh_average_weights_without_averaging_averages():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            history = history_storage(app.state.operations.database, clock=clock)
            original = evidence(clock, counts=(1, 1, 3), average=(8, 2, 4))
            await storage.save(actor, original, confirm=lambda: None)
            average_query = query(original).model_copy(update={"metric": "RequestAvgResponseTime"})
            assert [
                item.value
                for item in (await history.query(actor, average_query, confirm=lambda: None)).buckets
            ] == [2, 4]
            clock.advance(1)
            await storage.save(
                actor,
                evidence(clock, base=original.series[0].points[0].end_at, counts=(1, 0, 0)),
                confirm=lambda: None,
            )
            result = await history.query(actor, average_query, confirm=lambda: None)
            assert all(item.value is None for item in result.buckets)
            assert all("zero_request_count_weight" in item.limitations for item in result.buckets)

    asyncio.run(run())


def test_late_weight_correction_invalidates_average_after_native_values_expire():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            history = history_storage(app.state.operations.database, clock=clock)
            original = evidence(clock, counts=(1, 1, 3), average=(8, 2, 4))
            await storage.save(actor, original, confirm=lambda: None)
            clock.advance(20 * 86400)
            await storage.save(
                actor,
                evidence(clock, base=original.series[0].points[0].end_at, counts=(1, 0, 0)),
                confirm=lambda: None,
            )
            average_query = query(original).model_copy(update={"metric": "RequestAvgResponseTime"})
            result = await history.query(actor, average_query, confirm=lambda: None)
            assert all(item.value is None and not item.complete for item in result.buckets)
            assert all("request_count_weight_missing" in item.limitations for item in result.buckets)
            assert (await counts(app.state.operations.database))[1] == 0

    asyncio.run(run())


def test_out_of_order_concurrent_transactions_keep_latest_correction():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            original = evidence(clock)
            clock.advance(1)
            corrected = evidence(clock, base=original.series[0].points[0].end_at, counts=(999, 12, 0))
            await asyncio.gather(
                storage.save(actor, corrected, confirm=lambda: None),
                storage.save(actor, original, confirm=lambda: None),
            )
            result = await history_storage(app.state.operations.database, clock=clock).query(
                actor, query(original), confirm=lambda: None
            )
            assert [item.value for item in result.buckets] == [12, 0]
            assert result.complete

    asyncio.run(run())


def test_omitted_metric_does_not_erase_or_rebuild_its_unrelated_history():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            original = evidence(clock)
            failures = original.series[0].model_copy(update={"metric": "RequestsFailed"})
            original.series.append(failures)
            await storage.save(actor, original, confirm=lambda: None)
            clock.advance(1)
            await storage.save(
                actor,
                evidence(clock, base=original.series[0].points[0].end_at, counts=(999, 12, 0)),
                confirm=lambda: None,
            )
            result = await history_storage(app.state.operations.database, clock=clock).query(
                actor, query(original).model_copy(update={"metric": "RequestsFailed"}), confirm=lambda: None
            )
            assert result.complete and [item.value for item in result.buckets] == [1, 0]

    asyncio.run(run())


def test_late_distinct_endings_refresh_hourly_bucket_without_reverting_newer_slices():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            history = history_storage(app.state.operations.database, clock=clock)
            base = clock.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
            older = evidence(clock, base=base, counts=(1,) * 7)
            clock.advance(1)
            newer = evidence(clock, base=base + timedelta(minutes=30), counts=(1,) * 7)
            await storage.save(actor, newer, confirm=lambda: None)
            hour = query(newer).model_copy(
                update={"resolution": "hourly", "from_time": base, "to_time": base + timedelta(hours=1)}
            )
            initial = (await history.query(actor, hour, confirm=lambda: None)).buckets[0]
            assert initial.value == 6 and initial.covered_seconds == 1800
            await storage.save(actor, older, confirm=lambda: None)
            updated = (await history.query(actor, hour, confirm=lambda: None)).buckets[0]
            fine = await history.query(
                actor, hour.model_copy(update={"resolution": "five_minutes"}), confirm=lambda: None
            )
            assert sum(bucket.value or 0 for bucket in fine.buckets) == 11
            assert updated.value == 11 and updated.covered_seconds == 3300
            assert not updated.complete and "unknown_slice_start" in updated.limitations
            # The newer first ending has no evidenced start; the older same-end interval cannot replace it.
            assert fine.buckets[5].value is None and not fine.buckets[5].complete
            stale = newer.model_copy(deep=True, update={"checked_at": older.checked_at})
            for point in stale.series[0].points:
                point.value = 1000
            await storage.save(actor, stale, confirm=lambda: None)
            assert (await history.query(actor, hour, confirm=lambda: None)).buckets[0] == updated
            async with app.state.operations.database.transaction() as session:
                watermark = (
                    await session.execute(
                        select(usage_history_buckets.c.observed_at).where(
                            usage_history_buckets.c.resolution == "hourly",
                            usage_history_buckets.c.end_at == hour.to_time,
                        )
                    )
                ).scalar_one()
                assert watermark == newer.checked_at
            clock.advance(15 * 86400)
            async with app.state.operations.database.transaction() as session:
                await CollectionRepository(clock).prune(session, actor.portal, clock.now())
            assert (await counts(app.state.operations.database))[1] == 0
            await storage.save(actor, older, confirm=lambda: None)
            retained = (await history.query(actor, hour, confirm=lambda: None)).buckets[0]
            assert retained == updated  # expired siblings are not replaced with an older partial capture.

    asyncio.run(run())


def test_equal_time_compatible_distinct_endings_add_coverage_without_aggregate_conflict():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            history = history_storage(app.state.operations.database, clock=clock)
            base = clock.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
            first = evidence(clock, base=base + timedelta(minutes=35), counts=(1,) * 6)
            other = evidence(clock, base=base, counts=(1,) * 7)
            hour = query(first).model_copy(
                update={"resolution": "hourly", "from_time": base, "to_time": base + timedelta(hours=1)}
            )
            await storage.save(actor, first, confirm=lambda: None)
            await storage.save(actor, other, confirm=lambda: None)
            bucket = (await history.query(actor, hour, confirm=lambda: None)).buckets[0]
            assert bucket.value == 11 and bucket.covered_seconds == 3300
            assert "ambiguous_retained_bucket" not in bucket.limitations
            assert not bucket.complete and "unknown_slice_start" in bucket.limitations

    asyncio.run(run())


def test_same_save_merge_eviction_cannot_replace_newer_retained_bucket_with_old_subset():
    class Tiny(UsageHistoryRepository):
        NATIVE_MERGE_CAP = 3
        ACTOR_NATIVE_CAP = 3

    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            repository = CollectionRepository(clock, history_repository=Tiny(clock))
            storage = CollectionStorage(app.state.operations.database, repository)
            history = history_storage(app.state.operations.database, Tiny(clock))
            base = clock.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
            older = evidence(clock, base=base, counts=(9, 9, 9))
            clock.advance(1)
            newer = evidence(clock, base=base + timedelta(minutes=30), counts=(1, 1, 1))
            hour = query(newer).model_copy(
                update={"resolution": "hourly", "from_time": base, "to_time": base + timedelta(hours=1)}
            )
            await storage.save(actor, newer, confirm=lambda: None)
            previous = (await history.query(actor, hour, confirm=lambda: None)).buckets[0]
            assert previous.value == 2 and previous.covered_seconds == 600
            await storage.save(actor, older, confirm=lambda: None)
            retained = (await history.query(actor, hour, confirm=lambda: None)).buckets[0]
            assert retained == previous
            assert (await counts(app.state.operations.database))[1] == 3

    asyncio.run(run())


def test_coarse_native_slices_never_become_five_minute_counts():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            report = evidence(clock)
            base = report.series[0].points[0].end_at
            report.series[0].points = [
                UsagePoint(end_at=base, value=2),
                UsagePoint(end_at=base + timedelta(minutes=30), value=10),
            ]
            await CollectionStorage(app.state.operations.database, clock=clock).save(
                actor, report, confirm=lambda: None
            )
            result = await history_storage(app.state.operations.database, clock=clock).query(
                actor, query(report), confirm=lambda: None
            )
            assert all(
                item.value is None and "interval_crosses_bucket" in item.limitations
                for item in result.buckets
            )
            assert not result.complete

    asyncio.run(run())


def test_final_read_confirmation_withholds_retained_history():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            report = evidence(clock)
            await CollectionStorage(app.state.operations.database, clock=clock).save(
                actor, report, confirm=lambda: None
            )
            calls = 0

            def rejected():
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise PortalAuthenticationError()

            with pytest.raises(PortalAuthenticationError):
                await history_storage(app.state.operations.database, clock=clock).query(
                    actor, query(report), confirm=rejected
                )

    asyncio.run(run())


def test_previous_revision_migrates_without_destroying_snapshots_and_new_history_survives_reopen(tmp_path):
    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "upgrade-history.sqlite3")
        store = Database(location)
        assert await store.open()
        async with store._engine.begin() as connection:
            await connection.run_sync(
                lambda sync: SchemaMigrator().downgrade(sync, "0003_monitoring_collections")
            )
        clock = ManualClock()
        report = evidence(clock)
        saved = StoredCollection(
            id="a" * 32, kind="usage", source="gis", checked_at=clock.now(), report=report
        )
        actor = Actor.of("https://example.test/portal", "alice")
        async with store.transaction() as session:
            await session.execute(
                insert(monitoring_collections).values(
                    id=saved.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    kind="usage",
                    source="gis",
                    checked_at=clock.now(),
                    oldest_at=report.series[0].points[0].end_at,
                    report=saved.model_dump_json(),
                )
            )
        await store.close()
        migrated = Database(location)
        assert await migrated.open()
        assert (await migrated.status()).schema_version == SchemaMigrator().head
        assert (
            await CollectionStorage(migrated, clock=clock).latest(actor, "usage", "gis", confirm=lambda: None)
        ).id == saved.id
        assert await counts(migrated) == [0, 0, 0]  # old snapshots cannot invent canonical slice history.
        await CollectionStorage(migrated, clock=clock).save(actor, report, confirm=lambda: None)
        await migrated.close()
        reopened = Database(location, migrate_on_start=False)
        assert await reopened.open()
        result = await history_storage(reopened, clock=clock).query(
            actor, query(report), confirm=lambda: None
        )
        assert result.complete and [item.value for item in result.buckets] == [1, 0]
        await reopened.close()

    asyncio.run(run())


def test_actor_case_and_portal_isolation_and_filtered_scope_exclusion():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            history = history_storage(app.state.operations.database, clock=clock)
            observed = evidence(clock)
            await storage.save(actor, observed, confirm=lambda: None, persist_usage_history=False)
            assert await counts(app.state.operations.database) == [0, 0, 0]
            assert await storage.latest(actor, "usage", "gis", confirm=lambda: None) is not None
            await storage.save(actor, observed, confirm=lambda: None)
            for foreign in (
                Actor.of(actor.portal, "bob"),
                Actor.of(actor.portal, "Alice"),
                Actor.of("https://other.test/portal", "alice"),
            ):
                result = await history.query(foreign, query(observed), confirm=lambda: None)
                assert result.observed_at is None and all(item.value is None for item in result.buckets)

    asyncio.run(run())


def test_final_confirmation_rolls_back_native_buckets_and_snapshot_together():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            confirmations = 0

            def rejected():
                nonlocal confirmations
                confirmations += 1
                if confirmations == 2:
                    raise PortalAuthenticationError()

            with pytest.raises(PortalAuthenticationError):
                await CollectionStorage(app.state.operations.database, clock=clock).save(
                    actor, evidence(clock), confirm=rejected
                )
            assert await counts(app.state.operations.database) == [0, 0, 0]
            assert (
                await CollectionStorage(app.state.operations.database).latest(
                    actor, "usage", "gis", confirm=lambda: None
                )
                is None
            )

    asyncio.run(run())


def test_finite_caps_delete_oldest_evidence_and_return_unknown_omissions():
    class Tiny(UsageHistoryRepository):
        ACTOR_NATIVE_CAP = 2
        ACTOR_BUCKET_CAP = 2

    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            repository = CollectionRepository(clock, history_repository=Tiny(clock))
            observed = evidence(clock)
            await CollectionStorage(app.state.operations.database, repository).save(
                actor, observed, confirm=lambda: None
            )
            assert (await counts(app.state.operations.database))[1:] == [2, 2]
            result = await history_storage(app.state.operations.database, Tiny(clock)).query(
                actor, query(observed), confirm=lambda: None
            )
            assert result.policy.actor_bucket_cap == 2
            assert not result.complete and any(bucket.value is None for bucket in result.buckets)
            assert any("caps" in note for note in result.limitations)

    asyncio.run(run())


def test_full_native_merge_budget_still_accepts_new_slices_and_keeps_older_buckets():
    class Tiny(UsageHistoryRepository):
        NATIVE_MERGE_CAP = 3
        ACTOR_NATIVE_CAP = 3

    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(
                app.state.operations.database, CollectionRepository(clock, history_repository=Tiny(clock))
            )
            first = evidence(clock)
            await storage.save(actor, first, confirm=lambda: None)
            clock.advance(1)
            later = evidence(clock, base=first.series[0].points[-1].end_at, counts=(0, 12, 13))
            await storage.save(actor, later, confirm=lambda: None)
            current = await history_storage(app.state.operations.database, Tiny(clock)).query(
                actor, query(later), confirm=lambda: None
            )
            assert current.complete and [bucket.value for bucket in current.buckets] == [12, 13]
            previous = await history_storage(app.state.operations.database, Tiny(clock)).query(
                actor, query(first), confirm=lambda: None
            )
            assert previous.buckets[0].value == 1  # retained aggregate survives native eviction.
            assert (await counts(app.state.operations.database))[1] == 3

    asyncio.run(run())


@pytest.mark.parametrize(
    "changes",
    [
        {"from_time": "2026-01-01T00:00:00"},
        {"from_time": "2026-01-01T00:01:00Z"},
        {"from_time": "2026-01-01T00:00:00Z", "to_time": "2026-02-01T00:00:00Z"},
        {"to_time": "2026-01-01T00:00:00Z"},
        {"resource_ref": "private-resource"},
        {"extra": "private-value"},
    ],
)
def test_history_contract_rejects_unbounded_unaligned_or_unvalidated_queries(changes):
    fields = dict(
        source="gis",
        report_ref=REF,
        resource_ref=RESOURCE,
        metric="RequestCount",
        resolution="five_minutes",
        from_time="2026-01-01T00:00:00Z",
        to_time="2026-01-01T00:10:00Z",
    )
    with pytest.raises(ValidationError):
        UsageHistoryRequest.model_validate(fields | changes)


def test_history_api_refreshes_visible_report_and_retains_actual_private_trace(
    request, isolated_operation_storage
):
    peer = request.getfixturevalue("portal")

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as alice:
            await sign_in(alice)
            ref = opaque_reference("private-report-name", "gis", "report")
            response = await alice.get(
                "/api/monitoring/history/series", params={"source": "gis", "report_ref": ref}
            )
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            assert response.json()["source_checked_at"]
            identities = response.json()["identities"]
            assert {item["metric"] for item in identities} == {"RequestCount", "RequestAvgResponseTime"}
            assert "private-report-name" not in response.text and "private.MapServer" not in response.text
            identity = next(item for item in identities if item["metric"] == "RequestCount")
            end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
            parameters = {key: identity[key] for key in ("source", "report_ref", "resource_ref", "metric")}
            parameters |= {
                "resolution": "five_minutes",
                "from_time": (end - timedelta(minutes=10)).isoformat(),
                "to_time": end.isoformat(),
            }
            result = await alice.get("/api/monitoring/history", params=parameters)
            assert result.status_code == 200 and result.json()["source_checked_at"]
            assert all(item["value"] is None for item in result.json()["buckets"])
            assert not result.json()["complete"]
            detail = await alice.get("/api/traces/" + result.headers["x-console-trace-id"])
            assert detail.status_code == 200 and detail.json()["steps"]
            peer.overrides["/server/admin/usagereports"] = lambda _: ok({"error": {"code": 403}})
            hidden = await alice.get("/api/monitoring/history", params=parameters)
            assert hidden.status_code == 503 and hidden.json()["code"] == "HISTORY_SOURCE_NOT_VISIBLE"
            assert "buckets" not in hidden.json()

    asyncio.run(run())


def test_history_api_refuses_anonymous_machine_filters_and_late_sign_out(request):
    peer = request.getfixturevalue("portal")

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            ref = opaque_reference("private-report-name", "gis", "report")
            params = {"source": "gis", "report_ref": ref}
            assert (await client.get("/api/monitoring/history/series", params=params)).status_code == 403
            assert peer.calls == []
            await sign_in(client)
            count = len(peer.calls)
            invalid = await client.get(
                "/api/monitoring/history/series", params=params | {"machine": "private-filter"}
            )
            assert invalid.status_code == 422 and len(peer.calls) == count
            held, release = asyncio.Event(), asyncio.Event()
            path = "/server/admin/usagereports/private-report-name/data"
            original = peer.overrides[path]

            async def delayed(request):
                held.set()
                await release.wait()
                return original(request)

            peer.overrides[path] = delayed
            task = asyncio.create_task(client.get("/api/monitoring/history/series", params=params))
            try:
                async with asyncio.timeout(3):
                    await held.wait()
                await sign_out(client)
                release.set()
                response = await asyncio.wait_for(task, 3)
                assert response.status_code == 401
                assert await counts(app.state.operations.database) == [0, 0, 0]
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_missing_backend_namespace_preserves_snapshot_without_materializing_untrusted_history():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            report = evidence(clock).model_copy(update={"history_source_ref": None})
            saved = await CollectionStorage(app.state.operations.database, clock=clock).save(
                actor, report, confirm=lambda: None
            )
            assert saved.report.series[0].points
            assert await counts(app.state.operations.database) == [0, 0, 0]
            assert "history_source_ref" not in saved.model_dump_json()

    asyncio.run(run())


def test_unusable_native_history_projection_is_safe_and_commits_no_partial_state():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            report = evidence(clock)
            report.series[0].points[1].end_at = report.series[0].points[0].end_at
            with pytest.raises(OperationsError) as rejected:
                await CollectionStorage(app.state.operations.database, clock=clock).save(
                    actor, report, confirm=lambda: None
                )
            assert rejected.value.code == "MONITORING_HISTORY_LIMIT" and rejected.value.status == 503
            assert await counts(app.state.operations.database) == [0, 0, 0]
            assert (
                await CollectionStorage(app.state.operations.database).latest(
                    actor, "usage", "gis", confirm=lambda: None
                )
                is None
            )

    asyncio.run(run())


def test_same_configured_key_at_new_server_cannot_join_previous_server_history(request):
    peer = request.getfixturevalue("portal")

    async def run():
        base = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
        report_path = "/server/admin/usagereports/private-report-name/data"
        current_data = peer.overrides[report_path]

        def old_data(request):
            result = current_data(request).json()
            result["report"]["time-slices"] = [
                int((base + timedelta(minutes=5 * index)).timestamp() * 1000) for index in range(3)
            ]
            for item in result["report"]["report-data"][0]:
                item["data"] = [1, 7, 0] if item["metric-type"] == "RequestCount" else [0.2, 0.2, 0.2]
            return ok(result)

        peer.overrides[report_path] = old_data
        ref = opaque_reference("private-report-name", "gis", "report")
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            catalog = await client.get(
                "/api/monitoring/history/series", params={"source": "gis", "report_ref": ref}
            )
            assert catalog.status_code == 200
            identity = next(item for item in catalog.json()["identities"] if item["metric"] == "RequestCount")
            params = {key: identity[key] for key in ("source", "report_ref", "resource_ref", "metric")}
            params |= {
                "resolution": "five_minutes",
                "from_time": base.isoformat(),
                "to_time": (base + timedelta(minutes=10)).isoformat(),
            }
            previous = await client.get("/api/monitoring/history", params=params)
            assert [bucket["value"] for bucket in previous.json()["buckets"]] == [7, 0]
            assert "history_source_ref" not in previous.text
        replacement = SERVER.model_copy(
            update={
                "public_url": "https://new-gis.example/server",
                "admin_url": "https://new-gis.example/server/admin",
            }
        )
        peer.overrides["sharing/rest/portals/org1/servers"] = lambda _: ok(
            {
                "servers": [
                    {"id": "replacement", "url": replacement.public_url, "adminUrl": replacement.admin_url}
                ]
            }
        )

        def scoped_credential(request):
            if "serverUrl" not in parse_qs(request.content.decode()):
                return peer.default(request)
            return ok(
                {
                    "token": "replacement-fixture-credential",
                    "ssl": True,
                    "expires": int((time.time() + 3600) * 1000),
                }
            )

        peer.overrides["sharing/rest/generateToken"] = scoped_credential
        peer.overrides[report_path] = current_data
        async with console(inventory_targets=[replacement]) as restarted, browser(restarted) as client:
            await sign_in(client)
            current = await client.get("/api/monitoring/history", params=params)
            assert current.status_code == 200
            assert all(bucket["value"] is None for bucket in current.json()["buckets"])
            assert not current.json()["complete"]
            async with restarted.state.operations.database.transaction() as session:
                stored_refs = (
                    (await session.execute(select(usage_history_series.c.source_ref).distinct()))
                    .scalars()
                    .all()
                )
                assert len(stored_refs) == 2  # old source remains private, but is outside the new namespace.

    asyncio.run(run())
