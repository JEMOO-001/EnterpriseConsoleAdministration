"""Two bounded grouped reads for up to forty currently visible resource/metric pairs."""

import math
import re
from collections import defaultdict
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from sqlalchemy import LargeBinary, and_, case, cast, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.monitoring.metrics.hour_statistics import (
    MAX_STATISTIC_BYTES,
    STATISTICS_DAYS,
    RetainedHourStatistic,
    build_hour_statistics,
    mask_hour_statistics,
)
from app.monitoring.metrics.hour_statistics_models import STATISTIC_UNITS, statistics_utc
from app.monitoring.metrics.hour_statistics_storage import _canonical_actor
from app.monitoring.metrics.resource_average import resource_average_hour
from app.monitoring.metrics.resource_table_models import (
    MAX_RESOURCE_PAIRS,
    RESOURCE_METRIC_UNITS,
    UsageResourceHourRequest,
    UsageResourceHourRow,
    completed_resource_hour_request,
    validate_resource_pairs,
)
from app.monitoring.usage.comparison_models import UsageComparisonRequest
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database, shielded
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series

_SERIES_ID = re.compile(r"[a-f0-9]{32}")


def _utf8_size(column, engine: str):
    return (
        func.length(cast(column, LargeBinary))
        if engine == "sqlite"
        else func.octet_length(func.convert_to(column, "UTF8"))
    )


class UsageResourceHourStorage:
    def __init__(self, database: Database, *, history_source_ref: str, clock: Clock | None = None) -> None:
        if type(history_source_ref) is not str or re.fullmatch(r"[a-f0-9]{64}", history_source_ref) is None:
            raise ValueError("A verified backend source identity is required.")
        self._database, self._source_ref = database, history_source_ref
        self._clock = clock or Clock()

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        transaction = self._database.transaction()
        session = await transaction.__aenter__()
        error: BaseException | None = None
        try:
            yield session
        except BaseException as caught:
            error = caught
            raise
        finally:
            await shielded(
                transaction.__aexit__(
                    None if error is None else type(error),
                    error,
                    None if error is None else error.__traceback__,
                )
            )

    def _admit(
        self, query: UsageResourceHourRequest, previous: tuple[datetime, float], confirm: Callable[[], None]
    ) -> tuple[datetime, float]:
        confirm()
        now, monotonic = statistics_utc(self._clock.now()), self._clock.monotonic()
        if not math.isfinite(monotonic) or monotonic < previous[1] or now < previous[0]:
            raise OperationsError(
                409, "RESOURCE_HOUR_CLOCK_CHANGED", "The selected hour or UTC clock changed during the read."
            )
        completed_resource_hour_request(query, now)
        return now, monotonic

    @staticmethod
    def _payload_column(engine: str):
        payload_bytes = _utf8_size(buckets.c.payload, engine)
        # No payload for duplicates/oversized UTF-8; forty groups cap output at 160 KiB.
        return case(
            (
                and_(func.count() == 1, func.max(payload_bytes) <= MAX_STATISTIC_BYTES),
                func.min(buckets.c.payload),
            ),
            else_=None,
        ).label("payload")

    def _series_statement(
        self, actor: Actor, query: UsageResourceHourRequest, pairs: tuple[tuple[str, str], ...]
    ):
        expected_unit = case(RESOURCE_METRIC_UNITS, value=series.c.metric, else_=None)
        bounded_id = case(
            (
                and_(func.count() == 1, func.max(_utf8_size(series.c.id, self._database.engine)) == 32),
                func.min(series.c.id),
            ),
            else_=None,
        )
        # SQLite does not enforce declared String lengths: materialize only a
        # fixed allowlisted unit and at most one 32-byte identity from each group.
        bounded_unit = case(
            (and_(func.count() == 1, func.min(series.c.unit) == expected_unit), expected_unit),
            else_=None,
        )
        return (
            select(
                series.c.resource_ref,
                series.c.metric,
                func.count().label("series_count"),
                bounded_id.label("id"),
                bounded_unit.label("unit"),
                func.min(series.c.observed_at).label("observed_at"),
            )
            .where(
                series.c.portal == actor.portal,
                series.c.actor_key == actor.key,
                series.c.actor == actor.username,
                series.c.source == query.source,
                series.c.source_ref == self._source_ref,
                series.c.report_ref == query.report_ref,
                tuple_(series.c.resource_ref, series.c.metric).in_(pairs),
            )
            .group_by(series.c.resource_ref, series.c.metric)
            .order_by(series.c.resource_ref, series.c.metric)
            .limit(MAX_RESOURCE_PAIRS)
        )

    def _bucket_statement(self, identifiers: tuple[str, ...], end: datetime, now: datetime):
        if (
            type(identifiers) is not tuple
            or not 1 <= len(identifiers) <= MAX_RESOURCE_PAIRS
            or any(
                type(identifier) is not str or _SERIES_ID.fullmatch(identifier) is None
                for identifier in identifiers
            )
        ):
            raise ValueError(
                "Retained resource buckets require at most forty validated scalar series identities."
            )
        return (
            select(
                buckets.c.series_id,
                func.count().label("bucket_count"),
                func.min(buckets.c.end_at).label("end_at"),
                func.min(buckets.c.observed_at).label("observed_at"),
                self._payload_column(self._database.engine),
            )
            .where(
                buckets.c.series_id.in_(identifiers),
                buckets.c.resolution == "hourly",
                buckets.c.end_at == end,
                buckets.c.end_at >= now - timedelta(days=STATISTICS_DAYS),
            )
            .group_by(buckets.c.series_id)
            .limit(MAX_RESOURCE_PAIRS)
        )

    @staticmethod
    def _valid_series(header, end: datetime, now: datetime) -> bool:
        try:
            return (
                type(header.series_count) is int
                and header.series_count == 1
                and type(header.id) is str
                and _SERIES_ID.fullmatch(header.id) is not None
                and header.unit == RESOURCE_METRIC_UNITS[header.metric]
                and end <= statistics_utc(header.observed_at) <= now
            )
        except (ValueError, TypeError, KeyError, AttributeError):
            return False

    async def read(
        self,
        actor: Actor,
        query: UsageResourceHourRequest,
        *,
        visible_pairs: frozenset[tuple[str, str]],
        source_checked_at: datetime,
        confirm: Callable[[], None],
    ) -> list[UsageResourceHourRow]:
        confirm()
        _canonical_actor(actor)
        now, monotonic = statistics_utc(self._clock.now()), self._clock.monotonic()
        if not math.isfinite(monotonic):
            raise ValueError("A finite resource statistics clock is required.")
        query = completed_resource_hour_request(query, now)
        pairs = validate_resource_pairs(visible_pairs)
        source_checked_at = statistics_utc(source_checked_at)
        end = query.hour_start + timedelta(hours=1)
        if not end <= source_checked_at <= now:
            raise ValueError("The source observation must follow the completed hour within the read clock.")
        previous = now, monotonic
        retained = defaultdict(list)
        if pairs:
            async with self._transaction() as session:
                previous = self._admit(query, previous, confirm)
                headers = (await session.execute(self._series_statement(actor, query, pairs))).all()
                previous = self._admit(query, previous, confirm)
                identifiers = tuple(
                    header.id for header in headers if self._valid_series(header, end, previous[0])
                )
                bucket_rows = []
                if identifiers:
                    bucket_rows = (
                        await session.execute(self._bucket_statement(identifiers, end, previous[0]))
                    ).all()
                    previous = self._admit(query, previous, confirm)
                by_series = {bucket.series_id: bucket for bucket in bucket_rows}
                for header in headers:
                    bucket = by_series.get(header.id)
                    retained[header.resource_ref].append(
                        RetainedHourStatistic(
                            metric=header.metric,
                            unit=header.unit,
                            series_observed_at=header.observed_at,
                            end_at=None if bucket is None else bucket.end_at,
                            observed_at=None if bucket is None else bucket.observed_at,
                            payload=None if bucket is None else bucket.payload,
                            invalid=not self._valid_series(header, end, previous[0])
                            or bucket is not None
                            and bucket.bucket_count != 1,
                        )
                    )
                previous = self._admit(query, previous, confirm)
        previous = self._admit(query, previous, confirm)
        by_resource = defaultdict(set)
        for resource, metric in pairs:
            by_resource[resource].add(metric)
        reports = []
        for resource, metrics in sorted(by_resource.items()):
            selected = UsageComparisonRequest(
                source=query.source,
                report_ref=query.report_ref,
                resource_ref=resource,
                hour_start=query.hour_start,
            )
            average_visible = "RequestAvgResponseTime" in metrics
            reports.append(
                UsageResourceHourRow(
                    resource_ref=resource,
                    statistics=build_hour_statistics(
                        selected,
                        [item for item in retained[resource] if item.metric in STATISTIC_UNITS],
                        visible_metrics=frozenset(metrics),
                        now=previous[0],
                        source_checked_at=source_checked_at,
                    ),
                    average_visible=average_visible,
                    average=resource_average_hour(
                        selected,
                        [item for item in retained[resource] if item.metric == "RequestAvgResponseTime"],
                        now=previous[0],
                    )
                    if average_visible
                    else None,
                )
            )
        previous = self._admit(query, previous, confirm)
        return [
            UsageResourceHourRow(
                resource_ref=report.resource_ref,
                statistics=mask_hour_statistics(
                    report.statistics, frozenset(by_resource[report.resource_ref]), now=previous[0]
                ),
                average_visible=report.average_visible,
                average=report.average,
            )
            for report in reports
        ]
