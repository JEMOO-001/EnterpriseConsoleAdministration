"""Bounded owned materialized-hour reads with cancellation-safe transaction completion."""

import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.monitoring.usage.comparison import (
    MAX_BUCKET_BYTES,
    MAX_CANDIDATES,
    RetainedComparisonHour,
    UsageComparisonBuilder,
    comparison_read_starts,
    completed_request,
)
from app.monitoring.usage.comparison_models import UsageComparisonReport, UsageComparisonRequest
from app.monitoring.usage.history_storage import UsageHistoryRepository
from app.operations.records import Actor
from app.storage.database import Database, shielded
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series


class UsageComparisonRepository:
    async def read(
        self,
        session: AsyncSession,
        actor: Actor,
        query: UsageComparisonRequest,
        history_source_ref: str,
        now: datetime,
    ) -> tuple[str | None, list[RetainedComparisonHour]]:
        cutoff = now - timedelta(days=UsageHistoryRepository.BUCKET_DAYS)
        selected = (
            await session.execute(
                select(series.c.id, series.c.unit).where(
                    UsageHistoryRepository.owner(actor),
                    series.c.source == query.source,
                    series.c.source_ref == history_source_ref,
                    series.c.report_ref == query.report_ref,
                    series.c.resource_ref == query.resource_ref,
                    series.c.metric == "RequestAvgResponseTime",
                    series.c.observed_at >= cutoff,
                )
            )
        ).one_or_none()
        if selected is None:
            return None, []
        endpoints = tuple(start + timedelta(hours=1) for start in comparison_read_starts(query))
        bounded_payload = case(
            (func.length(buckets.c.payload) <= MAX_BUCKET_BYTES, buckets.c.payload), else_=None
        )
        rows = (
            await session.execute(
                select(buckets.c.end_at, buckets.c.observed_at, bounded_payload.label("payload"))
                .where(
                    buckets.c.series_id == selected.id,
                    buckets.c.resolution == "hourly",
                    buckets.c.end_at.in_(endpoints),
                    buckets.c.end_at >= cutoff,
                )
                .order_by(buckets.c.end_at.desc())
                .limit(MAX_CANDIDATES)
            )
        ).all()
        return selected.unit, [
            RetainedComparisonHour(row.end_at, row.observed_at, row.payload) for row in rows
        ]


class UsageComparisonStorage:
    def __init__(
        self,
        database: Database,
        *,
        history_source_ref: str,
        clock: Clock | None = None,
        repository: UsageComparisonRepository | None = None,
    ) -> None:
        if (
            not isinstance(history_source_ref, str)
            or re.fullmatch(r"[a-f0-9]{64}", history_source_ref) is None
        ):
            raise ValueError("A verified configured source identity is required.")
        self._database, self._source_ref = database, history_source_ref
        self._clock, self._repository = clock or Clock(), repository or UsageComparisonRepository()
        self._builder = UsageComparisonBuilder()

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

    async def compare(
        self,
        actor: Actor,
        query: UsageComparisonRequest,
        *,
        source_checked_at: datetime,
        confirm: Callable[[], None],
    ) -> UsageComparisonReport:
        confirm()
        now = self._clock.now()
        query = completed_request(query, now)
        async with self._transaction() as session:
            confirm()
            unit, candidates = await self._repository.read(session, actor, query, self._source_ref, now)
            confirm()
            result = self._builder.build(
                query, candidates, unit=unit, now=now, source_checked_at=source_checked_at
            )
            confirm()
        confirm()
        return result
