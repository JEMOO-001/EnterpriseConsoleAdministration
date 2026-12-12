"""Real SQLite collection transactions fence publication and drain cancelled work."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.clients.sharing import PortalAuthenticationError
from app.inventory.models import Observation
from app.monitoring.logs.log_models import LogSourceResult
from app.monitoring.models import LogInspection
from app.monitoring.storage import CollectionStorage
from app.operations.records import Actor
from app.storage.schema import monitoring_collections
from tests.operations_support import ManualClock
from tests.test_monitoring_console_logs import ACTOR, NOW, storage


def report():
    return LogInspection(
        checked_at=NOW,
        from_time=NOW - timedelta(minutes=2),
        to_time=NOW,
        scope="Synthetic private Console collection",
        result=LogSourceResult(
            target="Console",
            complete=True,
            observations=[
                Observation(
                    source="console/trace-history",
                    checked_at=NOW,
                    availability="observed",
                    message="Synthetic acquired empty history",
                )
            ],
        ),
        patterns=[],
        interpretation=[],
    )


async def count_rows(session):
    return (await session.execute(select(func.count()).select_from(monitoring_collections))).scalar_one()


def test_optional_fence_uses_same_session_before_and_after_insert_without_nested_transaction(
    isolated_operation_storage,
):
    async def run():
        async with storage(isolated_operation_storage) as database:
            sessions, rows = [], []

            async def fence(session):
                sessions.append(session)
                rows.append(await count_rows(session))

            collections = CollectionStorage(database, clock=ManualClock(NOW))
            saved = await asyncio.wait_for(
                collections.save(ACTOR, report(), confirm=lambda: None, before_commit=fence), 2
            )
            assert len(sessions) == 2 and sessions[0] is sessions[1]
            assert rows == [0, 1]
            latest = await collections.latest(ACTOR, "logs", "Console", confirm=lambda: None)
            assert latest is not None and latest.id == saved.id and latest.report.result.complete
            assert (
                await collections.latest(
                    Actor.of(ACTOR.portal, "privateoperator"), "logs", "Console", confirm=lambda: None
                )
                is None
            )
            assert database._engine.pool.checkedout() == 0

    asyncio.run(run())


@pytest.mark.parametrize("refuse_call", [1, 2])
def test_fence_refusal_before_or_after_insert_rolls_back_every_collection(
    isolated_operation_storage, refuse_call
):
    async def run():
        async with storage(isolated_operation_storage) as database:
            calls = 0

            async def fence(session):
                nonlocal calls
                calls += 1
                assert await count_rows(session) == calls - 1
                if calls == refuse_call:
                    raise PortalAuthenticationError()

            collections = CollectionStorage(database, clock=ManualClock(NOW))
            with pytest.raises(PortalAuthenticationError):
                await collections.save(ACTOR, report(), confirm=lambda: None, before_commit=fence)
            async with database.transaction() as session:
                assert await count_rows(session) == 0
            assert await collections.latest(ACTOR, "logs", "Console", confirm=lambda: None) is None
            assert database._engine.pool.checkedout() == 0

    asyncio.run(run())


@pytest.mark.parametrize("cancel_call", [1, 2])
def test_cancelled_async_fence_cannot_publish_and_returns_database_connection(
    isolated_operation_storage, cancel_call
):
    async def run():
        async with storage(isolated_operation_storage) as database:
            entered = asyncio.Event()
            calls = 0

            async def fence(session):
                nonlocal calls
                calls += 1
                assert await count_rows(session) == calls - 1
                if calls == cancel_call:
                    entered.set()
                    await asyncio.Event().wait()

            collections = CollectionStorage(database, clock=ManualClock(NOW))
            task = asyncio.create_task(
                collections.save(ACTOR, report(), confirm=lambda: None, before_commit=fence)
            )
            await asyncio.wait_for(entered.wait(), 2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 2)
            assert database._engine.pool.checkedout() == 0
            async with database.transaction() as session:
                assert await count_rows(session) == 0
            assert await collections.latest(ACTOR, "logs", "Console", confirm=lambda: None) is None

    asyncio.run(run())


def test_interactive_save_default_remains_compatible_and_private(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            collections = CollectionStorage(database, clock=ManualClock(NOW))
            saved = await collections.save(ACTOR, report(), confirm=lambda: None)
            latest = await collections.latest(ACTOR, "logs", "Console", confirm=lambda: None)
            assert latest is not None and latest.id == saved.id
            assert latest.report.result.logs == [] and latest.report.result.complete
            async with database.transaction() as session:
                assert await count_rows(session) == 1

    asyncio.run(run())
