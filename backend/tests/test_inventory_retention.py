"""Private snapshot retention holds during idle time and rolls back expired persistence."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.clients.sharing import PortalAuthenticationError
from app.inventory.models import InventoryReport
from app.inventory.snapshots import SnapshotRepository, SnapshotService
from app.operations.records import Actor
from app.operations.runtime import operations_runtime
from app.storage.schema import inventory_snapshots
from tests.operations_support import PORTAL, ManualClock, console, settings


def report(actor, now):
    return InventoryReport(
        actor=actor.username,
        portal_url=actor.portal,
        checked_at=now,
        duration_ms=0,
        resources=[],
        catalogs=[],
        limited=False,
        request_count=0,
        scope="Synthetic storage fixture",
        limitations=[],
    )


def test_idle_worker_prunes_expired_snapshot_and_latest_never_returns_it():
    import httpx

    async def run():
        clock = ManualClock()
        async with (
            httpx.AsyncClient() as http,
            operations_runtime(settings(), http, asyncio.Semaphore(1), clock=clock) as ops,
        ):
            actor = Actor.of(PORTAL, "alice")
            snapshots = SnapshotService(ops.database, clock=clock)
            await snapshots.save(actor, report(actor, clock.now()))
            assert await snapshots.latest(actor) is not None
            clock.advance(31 * 86400)
            assert await snapshots.latest(actor) is None
            async with ops.database.transaction() as session:
                assert await session.scalar(select(func.count()).select_from(inventory_snapshots)) == 1
            await ops.worker.pump()  # No new save and no queued work.
            async with ops.database.transaction() as session:
                assert await session.scalar(select(func.count()).select_from(inventory_snapshots)) == 0

    asyncio.run(run())


def test_actor_caps_and_ownership_hold_across_interleaved_writes():
    async def run():
        async with console() as app:
            clock = ManualClock()
            snapshots = SnapshotService(app.state.operations.database, clock=clock)
            alice, other = Actor.of(PORTAL, "alice"), Actor.of(PORTAL, "Alice")
            saved_other = await snapshots.save(other, report(other, clock.now()))
            for i in range(23):
                await snapshots.save(alice, report(alice, clock.now() + timedelta(seconds=i)))
            assert (await snapshots.latest(other)).id == saved_other.id
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(inventory_snapshots)
                        .where(SnapshotRepository.owner(alice))
                    )
                    == 20
                )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(inventory_snapshots)
                        .where(SnapshotRepository.owner(other))
                    )
                    == 1
                )
            with pytest.raises(ValueError):
                await snapshots.save(alice, report(other, clock.now()))

    asyncio.run(run())


def test_credential_expiry_after_insert_rolls_back_the_snapshot():
    class ExpiringRepository(SnapshotRepository):
        expired = False

        async def save(self, session, actor, observation):
            saved = await super().save(session, actor, observation)
            self.expired = True
            return saved

    async def run():
        async with console() as app:
            repository = ExpiringRepository()
            snapshots = SnapshotService(app.state.operations.database, repository)
            actor = Actor.of(PORTAL, "alice")

            def confirm():
                if repository.expired:
                    raise PortalAuthenticationError()

            with pytest.raises(PortalAuthenticationError):
                await snapshots.save(actor, report(actor, ManualClock().now()), confirm=confirm)
            assert await snapshots.latest(actor) is None

    asyncio.run(run())
