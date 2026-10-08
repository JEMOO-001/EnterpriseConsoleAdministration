"""Store only projected inventory reports, with exact actor/Portal ownership and bounded retention."""

from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.inventory.models import InventoryReport
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.database import Database
from app.storage.schema import admission_gates
from app.storage.schema import inventory_snapshots as snapshots


class SnapshotRepository:
    RETENTION_DAYS = 30

    def __init__(self, clock: Clock | None = None):
        self._clock = clock or Clock()

    async def prune(self, session: AsyncSession, portal: str, now: datetime) -> None:
        await session.execute(
            delete(snapshots).where(
                snapshots.c.portal == portal,
                snapshots.c.checked_at < now - timedelta(days=self.RETENTION_DAYS),
            )
        )

    @staticmethod
    def owner(actor: Actor):
        return and_(snapshots.c.portal == actor.portal, snapshots.c.actor_key == actor.key)

    async def save(self, session: AsyncSession, actor: Actor, report: InventoryReport) -> InventoryReport:
        if Actor.of(report.portal_url, report.actor) != actor:
            raise ValueError("Inventory snapshot ownership does not match the verified actor.")
        # Serialize a DTO after projection, never an upstream object or arbitrary request body.
        saved = report.model_copy(update={"id": new_id()})
        payload = saved.model_dump_json()
        if len(payload.encode()) > 512 * 1024:
            raise OperationsError(503, "INVENTORY_LIMIT", "Inventory report exceeded its storage size bound.")
        # Serialize prune-after-insert across writers so retention caps hold on PostgreSQL too.
        await session.execute(
            select(admission_gates.c.name).where(admission_gates.c.name == "inventory").with_for_update()
        )
        await session.execute(
            insert(snapshots).values(
                id=saved.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                checked_at=report.checked_at,
                report=payload,
            )
        )
        # Keep at most 20 snapshots for this actor, and no snapshots older than 30 days.
        retained = (
            select(snapshots.c.id)
            .where(self.owner(actor))
            .order_by(snapshots.c.checked_at.desc(), snapshots.c.id.desc())
            .limit(20)
        )
        await session.execute(delete(snapshots).where(self.owner(actor), snapshots.c.id.not_in(retained)))
        portal_retained = (
            select(snapshots.c.id)
            .where(snapshots.c.portal == actor.portal)
            .order_by(snapshots.c.checked_at.desc(), snapshots.c.id.desc())
            .limit(1000)
        )
        await session.execute(
            delete(snapshots).where(
                snapshots.c.portal == actor.portal, snapshots.c.id.not_in(portal_retained)
            )
        )
        await self.prune(session, actor.portal, self._clock.now())
        return saved

    async def latest(self, session: AsyncSession, actor: Actor) -> InventoryReport | None:
        row = (
            await session.execute(
                select(snapshots.c.report)
                .where(
                    self.owner(actor),
                    snapshots.c.checked_at >= self._clock.now() - timedelta(days=self.RETENTION_DAYS),
                )
                .order_by(snapshots.c.checked_at.desc(), snapshots.c.id.desc())
                .limit(1)
            )
        ).scalar()
        return InventoryReport.model_validate_json(row) if row is not None else None


class SnapshotService:
    def __init__(
        self, database: Database, repository: SnapshotRepository | None = None, *, clock: Clock | None = None
    ):
        self._database, self._repository = database, repository or SnapshotRepository(clock)

    async def save(
        self, actor: Actor, report: InventoryReport, *, confirm: Callable[[], None] | None = None
    ) -> InventoryReport:
        async with self._database.transaction() as session:
            if confirm:
                confirm()
            saved = await self._repository.save(session, actor, report)
            if confirm:
                confirm()
            return saved

    async def latest(self, actor: Actor) -> InventoryReport | None:
        async with self._database.transaction() as session:
            return await self._repository.latest(session, actor)
