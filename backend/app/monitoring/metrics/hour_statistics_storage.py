"""Scalar-first owner/source reads; at most five bounded retained hourly payloads."""

import math
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from sqlalchemy import LargeBinary, and_, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.inventory.targets import TrustedTarget
from app.monitoring.metrics.hour_statistics import (
    MAX_STATISTIC_BYTES,
    STATISTICS_DAYS,
    RetainedHourStatistic,
    build_hour_statistics,
    completed_statistics_request,
    mask_hour_statistics,
)
from app.monitoring.metrics.hour_statistics_models import (
    HOUR_STATISTIC_METRICS,
    STATISTIC_UNITS,
    UsageHourStatistics,
    statistics_utc,
)
from app.monitoring.usage.comparison_models import UsageComparisonRequest
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database, shielded
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series


def _canonical_actor(actor: Actor) -> None:
    if (
        not isinstance(actor, Actor)
        or not isinstance(actor.username, str)
        or not 1 <= len(actor.username) <= 128
        or not actor.username.isprintable()
        or actor.username != actor.username.strip()
        or TrustedTarget(actor.portal).base_url != actor.portal
        or len(actor.portal) > 512
    ):
        raise ValueError("A canonical verified private owner is required.")


class UsageHourStatisticsStorage:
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
            # Commit/rollback must release the owned connection before cancellation escapes.
            await shielded(
                transaction.__aexit__(
                    None if error is None else type(error),
                    error,
                    None if error is None else error.__traceback__,
                )
            )

    def _admit(
        self,
        query: UsageComparisonRequest,
        previous: tuple[datetime, float],
        confirm: Callable[[], None],
    ) -> tuple[datetime, float]:
        confirm()
        now, monotonic = statistics_utc(self._clock.now()), self._clock.monotonic()
        if not math.isfinite(monotonic) or monotonic < previous[1] or now < previous[0]:
            raise OperationsError(
                409,
                "HOUR_STATISTICS_CLOCK_CHANGED",
                "The selected hour or UTC clock changed during the read.",
            )
        completed_statistics_request(query, now)
        return now, monotonic

    @staticmethod
    def _payload_column(engine: str):
        payload_bytes = (
            func.length(cast(buckets.c.payload, LargeBinary))
            if engine == "sqlite"
            else func.octet_length(func.convert_to(buckets.c.payload, "UTF8"))
        )
        # Group first: duplicated buckets expose no payload. Five groups cap output at 20 KiB.
        return case(
            (
                and_(func.count() == 1, func.max(payload_bytes) <= MAX_STATISTIC_BYTES),
                func.min(buckets.c.payload),
            ),
            else_=None,
        ).label("payload")

    def _series_statement(self, actor: Actor, query: UsageComparisonRequest, visible: tuple[str, ...]):
        return (
            select(
                series.c.metric,
                func.count().label("series_count"),
                func.min(series.c.id).label("id"),
                func.min(series.c.unit).label("unit"),
                func.min(series.c.observed_at).label("observed_at"),
            )
            .where(
                series.c.portal == actor.portal,
                series.c.actor_key == actor.key,
                series.c.actor == actor.username,
                series.c.source == query.source,
                series.c.source_ref == self._source_ref,
                series.c.report_ref == query.report_ref,
                series.c.resource_ref == query.resource_ref,
                series.c.metric.in_(visible),
            )
            .group_by(series.c.metric)
            .limit(5)
        )

    def _bucket_statement(self, identifiers: tuple[str, ...], end: datetime, now: datetime):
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
            .limit(5)
        )

    @staticmethod
    def _valid_series(header, end: datetime, now: datetime) -> bool:
        try:
            return (
                header.series_count == 1
                and header.unit == STATISTIC_UNITS[header.metric]
                and end <= statistics_utc(header.observed_at) <= now
            )
        except (ValueError, TypeError, AttributeError):
            return False

    async def read(
        self,
        actor: Actor,
        query: UsageComparisonRequest,
        *,
        visible_metrics: frozenset[str],
        source_checked_at: datetime,
        confirm: Callable[[], None],
    ) -> UsageHourStatistics:
        confirm()
        _canonical_actor(actor)
        now, monotonic = statistics_utc(self._clock.now()), self._clock.monotonic()
        if not math.isfinite(monotonic):
            raise ValueError("A finite statistics clock is required.")
        query = completed_statistics_request(query, now)
        source_checked_at = statistics_utc(source_checked_at)
        if not query.hour_start + timedelta(hours=1) <= source_checked_at <= now:
            raise ValueError("The source observation must follow the completed hour within the read clock.")
        previous = now, monotonic
        visible = tuple(metric for metric in HOUR_STATISTIC_METRICS if metric in visible_metrics)
        retained = []
        if visible:
            async with self._transaction() as session:
                previous = self._admit(query, previous, confirm)
                headers = (await session.execute(self._series_statement(actor, query, visible))).all()
                previous = self._admit(query, previous, confirm)
                end = query.hour_start + timedelta(hours=1)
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
                    retained.append(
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
        report = build_hour_statistics(
            query,
            retained,
            visible_metrics=visible_metrics,
            now=previous[0],
            source_checked_at=source_checked_at,
        )
        previous = self._admit(query, previous, confirm)
        return mask_hour_statistics(report, visible_metrics, now=previous[0])
