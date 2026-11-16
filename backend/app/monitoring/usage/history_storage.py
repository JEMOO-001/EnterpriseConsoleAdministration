"""Canonical native slices and materialized private UTC history.

Buckets survive native retention. A later old report can replace an old bucket
only with its newly evidenced intervals; expired siblings are never invented.
"""

from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.monitoring.usage.history_models import (
    UsageHistoryCatalog,
    UsageHistoryIdentity,
    UsageHistoryPolicy,
    UsageHistoryReport,
    UsageHistoryRequest,
)
from app.monitoring.usage.rollup_models import (
    MAX_ROLLUP_BUCKETS,
    NativeUsageSlice,
    UsageRollupBucket,
)
from app.monitoring.usage.usage_models import UsageReportResult
from app.monitoring.usage.usage_projection import METRICS
from app.monitoring.usage.usage_rollups import (
    MAX_NATIVE_SLICES,
    UsageRollupBuilder,
    merge_native_slices,
    project_native_usage,
)
from app.operations.records import Actor, new_id
from app.storage.database import Database
from app.storage.schema import admission_gates
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series
from app.storage.schema import usage_native_slices as native

HISTORY_NOTES = [
    "History stores unfiltered existing reports for this exact Portal account; it does not establish present service health.",
    "Raw slices expire after 14 days; materialized five-minute and hourly buckets expire after 365 days. Finite row caps may omit earlier history.",
    "Each series read materializes at most 4096 newest buckets per resolution; wider or older gaps remain unknown.",
    "Missing buckets, coarse native intervals and expired siblings are never interpolated or treated as zero.",
]


def _identity(item) -> tuple[str, str, str, str]:
    return item.source, item.report_ref, item.resource_ref, item.metric


def _floor(value: datetime, width: timedelta) -> datetime:
    seconds = int(width.total_seconds())
    return value.replace(minute=0, second=0, microsecond=0) + timedelta(
        seconds=(value.minute * 60 + value.second) // seconds * seconds
    )


class UsageHistoryRepository:
    RAW_DAYS = 14
    BUCKET_DAYS = 365
    ACTOR_SERIES_CAP = 40
    PORTAL_SERIES_CAP = 400
    ACTOR_NATIVE_CAP = 50000
    PORTAL_NATIVE_CAP = 500000
    ACTOR_BUCKET_CAP = 120000
    PORTAL_BUCKET_CAP = 600000
    NATIVE_MERGE_CAP = MAX_NATIVE_SLICES

    def __init__(self, clock: Clock | None = None):
        self._clock = clock or Clock()
        self._builder = UsageRollupBuilder()

    @staticmethod
    def owner(actor: Actor):
        return and_(series.c.portal == actor.portal, series.c.actor_key == actor.key)

    def policy(self) -> UsageHistoryPolicy:
        return UsageHistoryPolicy(
            raw_days=self.RAW_DAYS,
            bucket_days=self.BUCKET_DAYS,
            actor_series_cap=self.ACTOR_SERIES_CAP,
            portal_series_cap=self.PORTAL_SERIES_CAP,
            actor_native_slice_cap=self.ACTOR_NATIVE_CAP,
            portal_native_slice_cap=self.PORTAL_NATIVE_CAP,
            actor_bucket_cap=self.ACTOR_BUCKET_CAP,
            portal_bucket_cap=self.PORTAL_BUCKET_CAP,
        )

    async def prune(self, session: AsyncSession, portal: str, now: datetime) -> None:
        await session.execute(
            select(admission_gates.c.name).where(admission_gates.c.name == "monitoring").with_for_update()
        )
        owned = select(series.c.id).where(series.c.portal == portal)
        for table, days in ((native, self.RAW_DAYS), (buckets, self.BUCKET_DAYS)):
            await session.execute(
                delete(table).where(table.c.series_id.in_(owned), table.c.end_at < now - timedelta(days=days))
            )
        await session.execute(
            delete(series).where(
                series.c.portal == portal, series.c.observed_at < now - timedelta(days=self.BUCKET_DAYS)
            )
        )

    async def save(self, session: AsyncSession, actor: Actor, report: UsageReportResult) -> None:
        if report.history_source_ref is None:
            return
        now = self._clock.now()
        observed = [
            item
            for item in project_native_usage(report)
            if now - timedelta(days=self.BUCKET_DAYS) <= item.end_at <= now + timedelta(minutes=1)
        ]
        if not observed:
            return
        await session.execute(
            select(admission_gates.c.name).where(admission_gates.c.name == "monitoring").with_for_update()
        )
        await self.prune(session, actor.portal, now)
        rows = (
            await session.execute(
                select(series).where(
                    self.owner(actor),
                    series.c.source == report.target,
                    series.c.source_ref == report.history_source_ref,
                    series.c.report_ref == report.report.report_ref,
                )
            )
        ).all()
        known = {_identity(row): row for row in rows}
        grouped = defaultdict(list)
        for item in observed:
            grouped[_identity(item)].append(item)
        for identity, items in grouped.items():
            if identity not in known:
                first = items[0]
                values = dict(
                    id=new_id(),
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    source=first.source,
                    source_ref=report.history_source_ref,
                    report_ref=first.report_ref,
                    resource_ref=first.resource_ref,
                    metric=first.metric,
                    unit=METRICS[first.metric],
                    observed_at=first.observed_at,
                )
                await session.execute(insert(series).values(**values))
        rows = (
            await session.execute(
                select(series).where(
                    self.owner(actor),
                    series.c.source == report.target,
                    series.c.source_ref == report.history_source_ref,
                    series.c.report_ref == report.report.report_ref,
                )
            )
        ).all()
        known = {_identity(row): row for row in rows}
        existing = defaultdict(list)
        # Actor-wide raw cap bounds this read even when one report owns every slice.
        payloads = (
            await session.execute(
                select(native.c.series_id, native.c.payload).where(
                    native.c.series_id.in_([row.id for row in rows]),
                )
            )
        ).all()
        for series_id, payload in payloads:
            existing[series_id].append(NativeUsageSlice.model_validate_json(payload))
        merged = {
            identity: self._merge(existing[row.id], grouped.get(identity, ()))
            for identity, row in known.items()
        }
        changed = set(grouped)
        windows = dict(grouped)
        # Corrected counts must also refresh retained averages that use those exact weights.
        for identity in tuple(changed):
            if identity[3] == "RequestCount":
                average = (*identity[:3], "RequestAvgResponseTime")
                if average in known:
                    await self._invalidate_average(
                        session,
                        known[average].id,
                        existing[known[identity].id],
                        grouped[identity],
                        report.checked_at,
                    )
                    changed.add(average)
                    windows[average] = [*windows.get(average, ()), *grouped[identity]]
        for identity in changed:
            row, items = known[identity], merged[identity]
            await session.execute(
                update(series)
                .where(series.c.id == row.id)
                .values(observed_at=max(row.observed_at, report.checked_at))
            )
            if not items:
                continue
            await self._write_native(session, row.id, items, now)
            weights = merged.get((*identity[:3], "RequestCount"), ())
            count_identity = (*identity[:3], "RequestCount")
            previous_weights = existing[known[count_identity].id] if count_identity in known else ()
            await self._write_buckets(
                session,
                row.id,
                items,
                weights,
                windows[identity],
                report.checked_at,
                now,
                previous_items=existing[row.id],
                previous_weights=previous_weights,
            )
        await self._caps(session, actor)

    def _merge(
        self, existing: Sequence[NativeUsageSlice], observed: Sequence[NativeUsageSlice]
    ) -> list[NativeUsageSlice]:
        endings = {item.end_at for item in observed}
        # Existing matching keys keep their observation age for correction arbitration.
        protected = [item for item in existing if item.end_at in endings]
        others = sorted(
            (item for item in existing if item.end_at not in endings), key=lambda item: item.end_at
        )
        budget = max(0, self.NATIVE_MERGE_CAP - len(endings))
        retained = others[-budget:] if budget else []
        return merge_native_slices([*protected, *retained], observed)

    async def _write_native(
        self, session: AsyncSession, series_id: str, items: Sequence[NativeUsageSlice], now: datetime
    ) -> None:
        await session.execute(delete(native).where(native.c.series_id == series_id))
        retained = [item for item in items if item.end_at >= now - timedelta(days=self.RAW_DAYS)]
        if retained:
            await session.execute(
                insert(native),
                [
                    dict(id=new_id(), series_id=series_id, end_at=item.end_at, payload=item.model_dump_json())
                    for item in retained
                ],
            )

    async def _write_buckets(
        self,
        session: AsyncSession,
        series_id: str,
        items: Sequence[NativeUsageSlice],
        weights: Sequence[NativeUsageSlice],
        changed: Sequence[NativeUsageSlice],
        observed_at: datetime,
        now: datetime,
        *,
        previous_items: Sequence[NativeUsageSlice],
        previous_weights: Sequence[NativeUsageSlice],
    ) -> None:
        retained_endings = {item.end_at for item in items}
        retained_weight_endings = {item.end_at for item in weights}
        proof_items = [item for item in previous_items if item.end_at in retained_endings]
        proof_weights = [item for item in previous_weights if item.end_at in retained_weight_endings]
        for resolution, width in (("five_minutes", timedelta(minutes=5)), ("hourly", timedelta(hours=1))):
            stop = _floor(max(item.end_at for item in changed) - timedelta(microseconds=1), width) + width
            first = min(item.start_at or item.end_at - timedelta(microseconds=1) for item in changed)
            start = max(
                _floor(first, width),
                stop - MAX_ROLLUP_BUCKETS * width,
                _floor(now - timedelta(days=self.BUCKET_DAYS), width),
            )
            if start >= stop:
                continue
            report = self._builder.build(items, resolution, start, stop, request_counts=weights)
            # Preserve newer persisted evidence when an older observation completes late.
            current = (
                await session.execute(
                    select(buckets).where(
                        buckets.c.series_id == series_id,
                        buckets.c.resolution == resolution,
                        buckets.c.end_at > start,
                        buckets.c.end_at <= stop,
                    )
                )
            ).all()
            by_end = {row.end_at: row for row in current}
            reproducible = {}
            if proof_items and any(row.observed_at >= observed_at for row in current):
                try:
                    earlier = self._builder.build(
                        proof_items, resolution, start, stop, request_counts=proof_weights
                    )
                    reproducible = {bucket.end_at: bucket for bucket in earlier.buckets}
                except ValueError:
                    # Optional proof may exceed its work bound; existing evidence stays protected.
                    pass
            replacements = []
            remove = []
            for bucket in report.buckets:
                previous = by_end.get(bucket.end_at)
                old = UsageRollupBucket.model_validate_json(previous.payload) if previous else None
                reconstructed = previous is not None and reproducible.get(bucket.end_at) == old
                if previous and previous.observed_at > observed_at and not reconstructed:
                    continue
                if previous and previous.observed_at == observed_at and not reconstructed:
                    if old != bucket:
                        bucket = bucket.model_copy(
                            update={
                                "value": None,
                                "complete": False,
                                "limitations": sorted(
                                    set(bucket.limitations) | {"ambiguous_retained_bucket"}
                                ),
                            }
                        )
                if previous:
                    remove.append(previous.id)
                replacements.append(
                    dict(
                        id=new_id(),
                        series_id=series_id,
                        resolution=resolution,
                        end_at=bucket.end_at,
                        observed_at=max(observed_at, previous.observed_at) if previous else observed_at,
                        payload=bucket.model_dump_json(),
                    )
                )
            if remove:
                await session.execute(delete(buckets).where(buckets.c.id.in_(remove)))
            if replacements:
                await session.execute(insert(buckets), replacements)

    async def _invalidate_average(
        self,
        session: AsyncSession,
        series_id: str,
        previous_counts: Sequence[NativeUsageSlice],
        observed_counts: Sequence[NativeUsageSlice],
        observed_at: datetime,
    ) -> None:
        previous = {item.end_at: item for item in previous_counts}
        changed = [
            item
            for item in observed_counts
            if item.end_at not in previous
            or (
                item.observed_at >= previous[item.end_at].observed_at
                and item.model_dump(exclude={"observed_at"})
                != previous[item.end_at].model_dump(exclude={"observed_at"})
            )
        ]
        if not changed:
            return
        first = min(item.start_at or item.end_at - timedelta(microseconds=1) for item in changed)
        last = max(item.end_at for item in changed)
        for resolution, width in (("five_minutes", timedelta(minutes=5)), ("hourly", timedelta(hours=1))):
            stop = _floor(last - timedelta(microseconds=1), width) + width
            rows = (
                await session.execute(
                    select(buckets).where(
                        buckets.c.series_id == series_id,
                        buckets.c.resolution == resolution,
                        buckets.c.end_at > first,
                        buckets.c.end_at <= stop,
                        buckets.c.observed_at <= observed_at,
                    )
                )
            ).all()
            replacements = []
            for row in rows:
                bucket = UsageRollupBucket.model_validate_json(row.payload)
                if bucket.value is None:
                    continue
                safe = bucket.model_copy(
                    update={
                        "value": None,
                        "complete": False,
                        "limitations": sorted(set(bucket.limitations) | {"request_count_weight_missing"}),
                    }
                )
                replacements.append(
                    dict(
                        id=row.id,
                        series_id=series_id,
                        resolution=resolution,
                        end_at=row.end_at,
                        observed_at=row.observed_at,
                        payload=safe.model_dump_json(),
                    )
                )
            # The actor cap bounds the total; chunks keep SQL parameter counts portable.
            for offset in range(0, len(replacements), 1024):
                chunk = replacements[offset : offset + 1024]
                await session.execute(delete(buckets).where(buckets.c.id.in_([item["id"] for item in chunk])))
                await session.execute(insert(buckets), chunk)

    async def _caps(self, session: AsyncSession, actor: Actor) -> None:
        for scope, series_cap, native_cap, bucket_cap in (
            (self.owner(actor), self.ACTOR_SERIES_CAP, self.ACTOR_NATIVE_CAP, self.ACTOR_BUCKET_CAP),
            (
                series.c.portal == actor.portal,
                self.PORTAL_SERIES_CAP,
                self.PORTAL_NATIVE_CAP,
                self.PORTAL_BUCKET_CAP,
            ),
        ):
            retained = (
                select(series.c.id)
                .where(scope)
                .order_by(series.c.observed_at.desc(), series.c.id.desc())
                .limit(series_cap)
            )
            await session.execute(delete(series).where(scope, series.c.id.not_in(retained)))
            owners = select(series.c.id).where(scope)
            for table, cap in ((native, native_cap), (buckets, bucket_cap)):
                keep = (
                    select(table.c.id)
                    .where(table.c.series_id.in_(owners))
                    .order_by(table.c.end_at.desc(), table.c.id.desc())
                    .limit(cap)
                )
                await session.execute(
                    delete(table).where(table.c.series_id.in_(owners), table.c.id.not_in(keep))
                )

    async def catalog(
        self, session: AsyncSession, actor: Actor, report: UsageReportResult
    ) -> UsageHistoryCatalog:
        visible = {(item.resource_ref, item.metric) for item in report.series}
        rows = (
            await session.execute(
                select(series)
                .where(
                    self.owner(actor),
                    series.c.source == report.target,
                    series.c.source_ref == report.history_source_ref,
                    series.c.report_ref == report.report.report_ref,
                    series.c.observed_at >= self._clock.now() - timedelta(days=self.BUCKET_DAYS),
                )
                .order_by(series.c.resource_ref, series.c.metric)
                .limit(self.ACTOR_SERIES_CAP)
            )
        ).all()
        return UsageHistoryCatalog(
            source=report.target,
            report_ref=report.report.report_ref,
            source_checked_at=report.checked_at,
            identities=[
                UsageHistoryIdentity(
                    source=row.source,
                    report_ref=row.report_ref,
                    resource_ref=row.resource_ref,
                    metric=row.metric,
                    unit=row.unit,
                    observed_at=row.observed_at,
                )
                for row in rows
                if (row.resource_ref, row.metric) in visible
            ],
            policy=self.policy(),
            limitations=HISTORY_NOTES,
        )

    async def query(
        self, session: AsyncSession, actor: Actor, query: UsageHistoryRequest, history_source_ref: str | None
    ) -> UsageHistoryReport:
        now = self._clock.now()
        row = (
            await session.execute(
                select(series).where(
                    self.owner(actor),
                    series.c.source == query.source,
                    series.c.source_ref == history_source_ref,
                    series.c.report_ref == query.report_ref,
                    series.c.resource_ref == query.resource_ref,
                    series.c.metric == query.metric,
                    series.c.observed_at >= now - timedelta(days=self.BUCKET_DAYS),
                )
            )
        ).one_or_none()
        selected = []
        if row:
            selected = (
                (
                    await session.execute(
                        select(buckets.c.payload).where(
                            buckets.c.series_id == row.id,
                            buckets.c.resolution == query.resolution,
                            buckets.c.end_at > query.from_time,
                            buckets.c.end_at <= query.to_time,
                            buckets.c.end_at >= now - timedelta(days=self.BUCKET_DAYS),
                        )
                    )
                )
                .scalars()
                .all()
            )
        by_end = {item.end_at: item for item in map(UsageRollupBucket.model_validate_json, selected)}
        width = timedelta(minutes=5 if query.resolution == "five_minutes" else 60)
        result = []
        start = query.from_time
        while start < query.to_time:
            end = start + width
            result.append(
                by_end.get(end)
                or UsageRollupBucket(
                    start_at=start,
                    end_at=end,
                    value=None,
                    complete=False,
                    covered_seconds=0,
                    native_slices=0,
                    missing_slices=0,
                    excluded_slices=0,
                    limitations=["no_native_slices"],
                )
            )
            start = end
        return UsageHistoryReport(
            **query.model_dump(),
            unit=METRICS[query.metric],
            complete=all(item.complete for item in result),
            buckets=result,
            observed_at=row.observed_at if row else None,
            policy=self.policy(),
            limitations=HISTORY_NOTES,
        )


class UsageHistoryStorage:
    def __init__(
        self,
        database: Database,
        repository: UsageHistoryRepository | None = None,
        *,
        clock: Clock | None = None,
        history_source_ref: str | None = None,
    ):
        self._database = database
        self._repository = repository or UsageHistoryRepository(clock)
        self._history_source_ref = history_source_ref

    async def query(
        self, actor: Actor, query: UsageHistoryRequest, *, confirm: Callable[[], None]
    ) -> UsageHistoryReport:
        async with self._database.transaction() as session:
            confirm()
            result = await self._repository.query(session, actor, query, self._history_source_ref)
            confirm()
            return result

    async def catalog(
        self, actor: Actor, report: UsageReportResult, *, confirm: Callable[[], None]
    ) -> UsageHistoryCatalog:
        async with self._database.transaction() as session:
            confirm()
            result = await self._repository.catalog(session, actor, report)
            confirm()
            return result
