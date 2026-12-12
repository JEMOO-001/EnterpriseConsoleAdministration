"""Bounded actor-private native snapshots; overlapping reads never form an additive ledger."""

import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.monitoring.hosts.database_models import DatabaseMetricResult
from app.monitoring.hosts.host_models import HostMetricResult
from app.monitoring.metrics.metric_collector_models import (
    MetricCollectionKind,
    MetricReport,
    StoredMetricCollection,
)
from app.monitoring.metrics.metric_schema import metric_collections as collections
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.database import Database
from app.storage.schema import admission_gates

RETENTION_NOTE = "Native metric snapshots retain at most 14 days of source evidence, 80 snapshots per account and kind, and 1000 per Portal and kind. Caps can shorten available history."
SNAPSHOT_NOTE = "Each saved read is a snapshot. Counter totals and repeated IIS windows must not be summed; no historical rates or coverage windows are inferred."
OMITTED_NOTE = "Retention omitted expired, future or undated native evidence; remaining values do not establish complete coverage."


class MetricCollectionRepository:
    DAYS = 14
    MAX_BYTES = 2 * 1024 * 1024
    ACTOR_CAP = 80
    PORTAL_CAP = 1000

    def __init__(self, clock: Clock | None = None):
        self._clock = clock or Clock()

    @staticmethod
    def owner(actor: Actor):
        return and_(collections.c.portal == actor.portal, collections.c.actor_key == actor.key)

    @classmethod
    def retained(cls, stored: StoredMetricCollection, now: datetime) -> StoredMetricCollection:
        saved = stored.model_copy(deep=True)
        report = saved.report
        cutoff, ceiling = now - timedelta(days=cls.DAYS), now + timedelta(seconds=60)

        def allowed(value: datetime | None) -> bool:
            return value is not None and value.tzinfo is not None and cutoff <= value <= ceiling

        omitted = False
        if isinstance(report, DatabaseMetricResult):
            if report.metrics and not allowed(report.sampled_at):
                report.metrics.clear()
                report.sampled_at = None
                omitted = True
        elif report.telemetry is not None:
            telemetry = report.telemetry
            if not allowed(report.sampled_at) or not allowed(telemetry.checked_at):
                report.telemetry, report.sampled_at = None, None
                # The clock's accepted-sample state described this omitted telemetry. A
                # freshness-only clock never had telemetry and is not reached here.
                report.clock = None
                omitted = True
            else:
                windows, iis, pools = telemetry.windows, telemetry.iis, telemetry.iis_pools
                if windows is not None and not allowed(windows.checked_at):
                    windows, omitted = None, True
                if pools is not None and not allowed(pools.checked_at):
                    pools, omitted = None, True
                if iis is not None:
                    if not allowed(iis.checked_at):
                        iis, omitted = None, True
                    else:
                        files = []
                        for file in iis.files:
                            records = tuple(record for record in file.records if allowed(record.timestamp))
                            changed = len(records) != len(file.records)
                            omitted = omitted or changed
                            files.append(
                                file.model_copy(update={"records": records, "completeness": "partial"})
                                if changed
                                else file
                            )
                        iis = iis.model_copy(update={"files": tuple(files)})
                report.telemetry = telemetry.model_copy(
                    update={"windows": windows, "iis": iis, "iis_pools": pools}
                )
        if omitted:
            report.complete = False
            report.availability = (
                "partial"
                if (
                    report.metrics
                    if isinstance(report, DatabaseMetricResult)
                    else report.telemetry is not None
                )
                else "unavailable"
            )
            report.message = "Retained metric evidence is incomplete because native values were omitted."
            if OMITTED_NOTE not in saved.limitations:
                saved.limitations.append(OMITTED_NOTE)
        if isinstance(saved.report, HostMetricResult):
            # In-place retention edits bypass validation; recheck the complete carrier.
            saved.report = HostMetricResult.model_validate(saved.report)
        return saved

    @staticmethod
    def oldest(report: MetricReport) -> datetime | None:
        if isinstance(report, DatabaseMetricResult):
            return report.sampled_at if report.metrics else None
        if report.telemetry is None:
            return None
        telemetry = report.telemetry
        times = [telemetry.checked_at]
        if telemetry.windows is not None:
            times.append(telemetry.windows.checked_at)
        if telemetry.iis_pools is not None:
            times.append(telemetry.iis_pools.checked_at)
        if telemetry.iis is not None:
            times.append(telemetry.iis.checked_at)
            times.extend(record.timestamp for file in telemetry.iis.files for record in file.records)
        return min(times)

    async def prune(self, session: AsyncSession, portal: str, now: datetime) -> None:
        # Idle pruning and snapshot admission share one lock on PostgreSQL;
        # SQLite already serializes these transactions with BEGIN IMMEDIATE.
        await session.execute(
            select(admission_gates.c.name).where(admission_gates.c.name == "metrics").with_for_update()
        )
        cutoff = now - timedelta(days=self.DAYS)
        await session.execute(
            delete(collections).where(collections.c.portal == portal, collections.c.collected_at < cutoff)
        )
        rows = (
            await session.execute(
                select(collections.c.id, collections.c.report).where(
                    collections.c.portal == portal, collections.c.oldest_at < cutoff
                )
            )
        ).all()
        for identifier, payload in rows:
            saved = self.retained(StoredMetricCollection.model_validate_json(payload), now)
            await session.execute(
                update(collections)
                .where(collections.c.id == identifier)
                .values(
                    report=saved.model_dump_json(exclude_computed_fields=True),
                    oldest_at=self.oldest(saved.report),
                )
            )

    async def save(
        self, session: AsyncSession, actor: Actor, report: MetricReport, source_fingerprint: str
    ) -> StoredMetricCollection:
        now = self._clock.now()
        saved = self.retained(
            StoredMetricCollection(
                id=new_id(),
                kind="database" if isinstance(report, DatabaseMetricResult) else "host",
                source=report.source_ref,
                checked_at=report.checked_at,
                collected_at=now,
                report=report,
                limitations=[RETENTION_NOTE, SNAPSHOT_NOTE],
            ),
            now,
        )
        payload = saved.model_dump_json(exclude_computed_fields=True)
        if len(payload.encode()) > self.MAX_BYTES:
            raise OperationsError(
                503, "METRIC_STORAGE_LIMIT", "The projected metric snapshot exceeded its storage size bound."
            )
        await session.execute(
            select(admission_gates.c.name).where(admission_gates.c.name == "metrics").with_for_update()
        )
        await session.execute(
            insert(collections).values(
                id=saved.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                kind=saved.kind,
                source=saved.source,
                source_fingerprint=source_fingerprint,
                collected_at=now,
                oldest_at=self.oldest(saved.report),
                report=payload,
            )
        )
        for scope, cap in (
            (self.owner(actor), self.ACTOR_CAP),
            (collections.c.portal == actor.portal, self.PORTAL_CAP),
        ):
            retained = (
                select(collections.c.id)
                .where(scope, collections.c.kind == saved.kind)
                .order_by(collections.c.collected_at.desc(), collections.c.id.desc())
                .limit(cap)
            )
            await session.execute(
                delete(collections).where(
                    scope, collections.c.kind == saved.kind, collections.c.id.not_in(retained)
                )
            )
        await self.prune(session, actor.portal, now)
        return saved

    async def latest(
        self,
        session: AsyncSession,
        actor: Actor,
        kind: MetricCollectionKind,
        source: str,
        source_fingerprint: str,
    ) -> StoredMetricCollection | None:
        payload = (
            await session.execute(
                select(collections.c.report)
                .where(
                    self.owner(actor),
                    collections.c.kind == kind,
                    collections.c.source == source,
                    collections.c.source_fingerprint == source_fingerprint,
                    collections.c.collected_at >= self._clock.now() - timedelta(days=self.DAYS),
                )
                .order_by(collections.c.collected_at.desc(), collections.c.id.desc())
                .limit(1)
            )
        ).scalar()
        return (
            None
            if payload is None
            else self.retained(StoredMetricCollection.model_validate_json(payload), self._clock.now())
        )


class MetricCollectionStorage:
    def __init__(
        self,
        database: Database,
        repository: MetricCollectionRepository | None = None,
        *,
        clock: Clock | None = None,
    ):
        self._database, self._repository = database, repository or MetricCollectionRepository(clock)

    async def save(
        self,
        actor: Actor,
        report: MetricReport,
        *,
        source_fingerprint: str,
        confirm: Callable[[], None],
        before_commit: Callable[[AsyncSession], Awaitable[None]] | None = None,
    ) -> StoredMetricCollection:
        self._validate_fingerprint(source_fingerprint)
        async with self._database.transaction() as session:
            confirm()
            if before_commit is not None:
                # Fence the job before acquiring the metric gate; use this transaction
                # so SQLite cannot deadlock by opening another BEGIN IMMEDIATE.
                await before_commit(session)
            saved = await self._repository.save(session, actor, report, source_fingerprint)
            if before_commit is not None:
                await before_commit(session)
            confirm()
            return saved

    async def latest(
        self,
        actor: Actor,
        kind: MetricCollectionKind,
        source: str,
        *,
        source_fingerprint: str,
        confirm: Callable[[], None],
    ) -> StoredMetricCollection | None:
        # Grant checks belong in confirm and therefore precede even opening storage.
        confirm()
        self._validate_fingerprint(source_fingerprint)
        async with self._database.transaction() as session:
            confirm()
            saved = await self._repository.latest(session, actor, kind, source, source_fingerprint)
            confirm()
            return saved

    @staticmethod
    def _validate_fingerprint(value: str) -> None:
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
            raise ValueError("A bounded backend source identity is required.")
