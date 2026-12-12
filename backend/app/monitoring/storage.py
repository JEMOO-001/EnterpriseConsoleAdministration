"""Actor-private projected collections with independent log/metric retention.

Each row is a collection snapshot, never an event total across overlapping reads.
Only the bounded canonical native code selection is retained as filter metadata.
Subject/free-text filters, upstream messages, report names, resource URIs and credentials are withheld.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import and_, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.monitoring.logs.log_projection import group_logs
from app.monitoring.models import LogInspection
from app.monitoring.usage.history_storage import UsageHistoryRepository
from app.monitoring.usage.usage_models import UsageReportResult
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.database import Database, shielded
from app.storage.schema import admission_gates
from app.storage.schema import monitoring_collections as collections

CollectionKind = Literal["logs", "usage"]


class StoredCollection(BaseModel):
    id: str
    kind: CollectionKind
    source: str
    checked_at: datetime
    report: LogInspection | UsageReportResult


class CollectionRepository:
    LOG_DAYS = 90
    METRIC_DAYS = 14
    MAX_BYTES = 2 * 1024 * 1024
    ACTOR_CAP = 80
    PORTAL_CAP = 1000

    def __init__(
        self, clock: Clock | None = None, *, history_repository: UsageHistoryRepository | None = None
    ):
        self._clock = clock or Clock()
        self._history = history_repository or UsageHistoryRepository(self._clock)

    @staticmethod
    def owner(actor: Actor):
        return and_(collections.c.portal == actor.portal, collections.c.actor_key == actor.key)

    async def prune(self, session: AsyncSession, portal: str, now: datetime) -> None:
        await self._history.prune(session, portal, now)
        for kind, days in (("logs", self.LOG_DAYS), ("usage", self.METRIC_DAYS)):
            await session.execute(
                delete(collections).where(
                    collections.c.portal == portal,
                    collections.c.kind == kind,
                    collections.c.checked_at < now - timedelta(days=days),
                )
            )
            # Native event/slice time controls value retention as well as collection age.
            rows = (
                await session.execute(
                    select(collections.c.id, collections.c.report).where(
                        collections.c.portal == portal,
                        collections.c.kind == kind,
                        collections.c.oldest_at < now - timedelta(days=days),
                    )
                )
            ).all()
            for identifier, payload in rows:
                saved = StoredCollection.model_validate_json(payload)
                saved.report = self._retained(saved.report, now)
                await session.execute(
                    update(collections)
                    .where(collections.c.id == identifier)
                    .values(report=saved.model_dump_json(), oldest_at=self._oldest(saved.report))
                )

    def _retained(self, report: LogInspection | UsageReportResult, now: datetime):
        safe = report.model_copy(deep=True)
        if isinstance(safe, LogInspection):
            original_count = len(safe.result.logs)
            safe.result.logs = [
                log
                for log in safe.result.logs
                if log.level in ("SEVERE", "WARNING")
                and now - timedelta(days=self.LOG_DAYS) <= log.time <= now + timedelta(minutes=1)
            ]
            if len(safe.result.logs) != original_count:
                safe.result.complete = False
                limitation = "Retention omitted events from the original query; this saved view does not establish that no events matched."
                if limitation not in safe.result.limitations:
                    safe.result.limitations.append(limitation)
            safe.patterns = group_logs(safe.result.logs)
            note = "Retained collections store errors and warnings for 90 days by event time. Repeated collections are snapshots; do not sum their event counts."
        else:
            original_count = sum(len(series.points) for series in safe.series)
            for series in safe.series:
                series.points = [
                    point
                    for point in series.points
                    if now - timedelta(days=self.METRIC_DAYS) <= point.end_at <= now + timedelta(minutes=1)
                ]
            if sum(len(series.points) for series in safe.series) != original_count:
                safe.complete = False
                limitation = "Retention omitted native slices from the original report; coverage is limited to the remaining saved values."
                if limitation not in safe.limitations:
                    safe.limitations.append(limitation)
            note = "Retained raw metrics are limited to 14 days by native slice ending, with future values omitted."
        if note not in safe.interpretation:
            safe.interpretation.append(note)
        return safe

    @staticmethod
    def _oldest(report: LogInspection | UsageReportResult) -> datetime | None:
        times = (
            [log.time for log in report.result.logs]
            if isinstance(report, LogInspection)
            else [point.end_at for series in report.series for point in series.points]
        )
        return min(times) if times else None

    async def save(
        self,
        session: AsyncSession,
        actor: Actor,
        report: LogInspection | UsageReportResult,
        *,
        persist_usage_history: bool = True,
    ) -> StoredCollection:
        kind: CollectionKind = "logs" if isinstance(report, LogInspection) else "usage"
        safe = self._retained(report, self._clock.now())
        if kind == "logs":
            source = safe.result.target
        else:
            source = safe.target
        saved = StoredCollection(
            id=new_id(), kind=kind, source=source, checked_at=report.checked_at, report=safe
        )
        payload = saved.model_dump_json()
        if len(payload.encode()) > self.MAX_BYTES:
            raise OperationsError(
                503, "MONITORING_LIMIT", "The projected collection exceeded its storage size bound."
            )
        await session.execute(
            select(admission_gates.c.name).where(admission_gates.c.name == "monitoring").with_for_update()
        )
        if isinstance(report, UsageReportResult) and persist_usage_history:
            # Project the full native report before snapshot retention removes predecessor endings.
            try:
                await self._history.save(session, actor, report)
            except ValueError:
                raise OperationsError(
                    503,
                    "MONITORING_HISTORY_LIMIT",
                    "The native usage evidence could not fit the bounded history projection. No collection was committed.",
                ) from None
        await session.execute(
            insert(collections).values(
                id=saved.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                kind=kind,
                source=source,
                checked_at=saved.checked_at,
                oldest_at=self._oldest(safe),
                report=payload,
            )
        )
        # Separate caps per kind keep a frequently read source from displacing all log history.
        for scope, cap in (
            (self.owner(actor), self.ACTOR_CAP),
            (collections.c.portal == actor.portal, self.PORTAL_CAP),
        ):
            retained = (
                select(collections.c.id)
                .where(scope, collections.c.kind == kind)
                .order_by(collections.c.checked_at.desc(), collections.c.id.desc())
                .limit(cap)
            )
            await session.execute(
                delete(collections).where(
                    scope, collections.c.kind == kind, collections.c.id.not_in(retained)
                )
            )
        await self.prune(session, actor.portal, self._clock.now())
        return saved

    async def latest(
        self, session: AsyncSession, actor: Actor, kind: CollectionKind, source: str
    ) -> StoredCollection | None:
        days = self.LOG_DAYS if kind == "logs" else self.METRIC_DAYS
        payload = (
            await session.execute(
                select(collections.c.report)
                .where(
                    self.owner(actor),
                    collections.c.kind == kind,
                    collections.c.source == source,
                    collections.c.checked_at >= self._clock.now() - timedelta(days=days),
                )
                .order_by(collections.c.checked_at.desc(), collections.c.id.desc())
                .limit(1)
            )
        ).scalar()
        if payload is None:
            return None
        saved = StoredCollection.model_validate_json(payload)
        saved.report = self._retained(saved.report, self._clock.now())
        return saved


class CollectionStorage:
    def __init__(
        self,
        database: Database,
        repository: CollectionRepository | None = None,
        *,
        clock: Clock | None = None,
    ):
        self._database, self._repository = database, repository or CollectionRepository(clock)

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
            # Only transaction completion is shielded; source reads, projection
            # and retention work remain cancellable and cannot outlive their lease.
            await shielded(
                transaction.__aexit__(
                    None if error is None else type(error),
                    error,
                    None if error is None else error.__traceback__,
                )
            )

    async def save(
        self,
        actor: Actor,
        report: LogInspection | UsageReportResult,
        *,
        confirm: Callable[[], None],
        persist_usage_history: bool = True,
        before_commit: Callable[[AsyncSession], Awaitable[None]] | None = None,
    ) -> StoredCollection:
        confirm()
        async with self._transaction() as session:
            confirm()
            if before_commit is not None:
                # Lock the job before the monitoring gate, using this same transaction.
                # A nested SQLite transaction here could deadlock.
                await before_commit(session)
            saved = await self._repository.save(
                session, actor, report, persist_usage_history=persist_usage_history
            )
            if before_commit is not None:
                await before_commit(session)
            confirm()
        confirm()
        return saved

    async def latest(
        self, actor: Actor, kind: CollectionKind, source: str, *, confirm: Callable[[], None]
    ) -> StoredCollection | None:
        confirm()
        async with self._transaction() as session:
            confirm()
            saved = await self._repository.latest(session, actor, kind, source)
            confirm()
        confirm()
        return saved
