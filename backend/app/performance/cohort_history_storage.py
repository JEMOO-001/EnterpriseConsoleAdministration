"""Read one scalar-only, actor-private saved capture index without native requests."""

import asyncio
import math
from collections import Counter
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import get_args

from pydantic import ValidationError
from sqlalchemy import LargeBinary, and_, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.inventory.targets import TrustedTarget
from app.operations.models import TraceStatus
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.performance.cohort_history_models import (
    MAX_COHORT_HISTORY_DAYS,
    MAX_COHORT_HISTORY_ITEMS,
    CohortHistory,
    CohortHistoryItem,
    CohortHistoryRequest,
    completed_history_request,
    history_utc,
)
from app.performance.cohort_models import COHORT_VERSION
from app.storage.database import Database, shielded
from app.storage.schema import service_query_cohort_attempts as attempts
from app.storage.schema import traces

_OPERATION = "performance.observed_service_query"
_STATUSES = get_args(TraceStatus)
_READ_SECONDS = 15


def _canonical_actor(actor: Actor) -> None:
    if (
        not isinstance(actor, Actor)
        or type(actor.username) is not str
        or not 1 <= len(actor.username) <= 128
        or not actor.username.isprintable()
        or actor.username != actor.username.strip()
        or type(actor.portal) is not str
        or len(actor.portal) > 512
        or TrustedTarget(actor.portal).base_url != actor.portal
    ):
        raise ValueError("A canonical verified private owner is required.")


def _owner(table, actor: Actor):
    return and_(
        table.c.portal == actor.portal,
        table.c.actor_key == actor.key,
        table.c.actor == actor.username,
    )


class CohortHistoryStorage:
    def __init__(self, database: Database, clock: Clock, retention_days: int):
        if type(retention_days) is not int or not 1 <= retention_days <= 365:
            raise ValueError("Capture history requires bounded retention.")
        self._database, self._clock = database, clock
        self._retention_days = min(retention_days, MAX_COHORT_HISTORY_DAYS)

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
        self,
        query: CohortHistoryRequest,
        previous: tuple[datetime, float],
        deadline: float,
        confirm: Callable[[], None],
    ) -> tuple[datetime, float]:
        confirm()
        try:
            now, monotonic = history_utc(self._clock.now()), self._clock.monotonic()
            if (
                type(monotonic) not in (int, float)
                or not math.isfinite(monotonic)
                or now < previous[0]
                or monotonic < previous[1]
            ):
                raise ValueError("The capture history clock changed.")
        except (ValueError, TypeError, OverflowError):
            raise OperationsError(
                409, "COHORT_HISTORY_CLOCK_CHANGED", "The UTC history clock could not be confirmed."
            ) from None
        if monotonic > deadline:
            raise OperationsError(
                503, "COHORT_HISTORY_UNAVAILABLE", "The private capture history read could not finish."
            )
        completed_history_request(query, now, self._retention_days)
        return now, monotonic

    @staticmethod
    def _bounded_text(column, maximum: int, engine: str):
        byte_length = (
            func.length(cast(column, LargeBinary))
            if engine == "sqlite"
            else func.octet_length(func.convert_to(column, "UTF8"))
        )
        return case((byte_length <= maximum, column), else_=None).label(column.name)

    def _statement(self, actor: Actor, query: CohortHistoryRequest):
        return (
            select(
                self._bounded_text(attempts.c.trace_id, 32, self._database.engine),
                self._bounded_text(attempts.c.probe, 48, self._database.engine),
                self._bounded_text(attempts.c.source, 48, self._database.engine),
                attempts.c.started_at,
                attempts.c.finished_at.label("attempt_finished_at"),
                traces.c.started_at.label("trace_started_at"),
                traces.c.finished_at,
                case((traces.c.status.in_(_STATUSES), traces.c.status), else_=None).label("status"),
            )
            .join(traces, traces.c.id == attempts.c.trace_id)
            .where(
                _owner(attempts, actor),
                _owner(traces, actor),
                traces.c.operation == _OPERATION,
                attempts.c.version == COHORT_VERSION,
                attempts.c.started_at >= query.hour_start,
                attempts.c.started_at < query.hour_start + timedelta(hours=1),
            )
            .order_by(attempts.c.started_at, attempts.c.trace_id)
            .limit(MAX_COHORT_HISTORY_ITEMS + 1)
        )

    def _item(self, row, now: datetime) -> CohortHistoryItem | None:
        try:
            started, trace_start = history_utc(row.started_at), history_utc(row.trace_started_at)
            if not trace_start <= started <= now:
                return None
            finish = row.finished_at
            if row.status == "running":
                if finish is not None or row.attempt_finished_at is not None:
                    return None
            else:
                finish = history_utc(finish)
                if not started <= finish <= now or finish < now - timedelta(days=self._retention_days):
                    return None
                if row.attempt_finished_at is not None and history_utc(row.attempt_finished_at) != finish:
                    return None
            return CohortHistoryItem(
                trace_id=row.trace_id,
                probe=row.probe,
                source=row.source,
                started_at=started,
                finished_at=finish,
                status=row.status,
            )
        except (ValidationError, ValueError, TypeError, AttributeError):
            return None

    async def read(
        self, actor: Actor, query: CohortHistoryRequest, *, confirm: Callable[[], None]
    ) -> CohortHistory:
        confirm()
        _canonical_actor(actor)
        now, monotonic = history_utc(self._clock.now()), self._clock.monotonic()
        if type(monotonic) not in (int, float) or not math.isfinite(monotonic):
            raise ValueError("Capture history requires a finite recording clock.")
        query = completed_history_request(query, now, self._retention_days)
        previous, deadline = (now, monotonic), monotonic + _READ_SECONDS
        try:
            async with asyncio.timeout(_READ_SECONDS):
                async with self._transaction() as session:
                    previous = self._admit(query, previous, deadline, confirm)
                    rows = (await session.execute(self._statement(actor, query))).all()
                    previous = self._admit(query, previous, deadline, confirm)
                previous = self._admit(query, previous, deadline, confirm)
        except TimeoutError:
            raise OperationsError(
                503, "COHORT_HISTORY_UNAVAILABLE", "The private capture history read could not finish."
            ) from None
        duplicate_ids = Counter(row.trace_id for row in rows)
        items, unverified = [], False
        for index, row in enumerate(rows):
            item = self._item(row, previous[0])
            if item is None or duplicate_ids[row.trace_id] != 1:
                unverified = True
            elif index < MAX_COHORT_HISTORY_ITEMS:
                items.append(item)
        previous = self._admit(query, previous, deadline, confirm)
        return CohortHistory(
            hour_start=query.hour_start,
            hour_end=query.hour_start + timedelta(hours=1),
            checked_at=previous[0],
            retention_days=self._retention_days,
            items=items,
            truncated=len(rows) > MAX_COHORT_HISTORY_ITEMS,
            unverified_records=unverified,
        )
