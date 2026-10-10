"""Owned durable writes survive caller cancellation; ordinary work still rolls back."""

import asyncio
import threading
from datetime import UTC, datetime

import anyio
import pytest
from sqlalchemy import event, select, text

from app.operations.records import Actor
from app.operations.trace_store import TraceRepository
from app.storage.database import Database, StorageUnavailable, shielded
from app.storage.location import DatabaseLocation
from app.storage.schema import traces

ACTOR = Actor.of("https://synthetic.invalid/portal", "synthetic-owner")
TRACE = "a" * 32


@pytest.mark.parametrize("ending", ["native", "repeated", "anyio"])
def test_owned_write_drains_real_sqlite_statement_before_cancellation_and_disposal(tmp_path, ending):
    async def run():
        reached, release = asyncio.Event(), threading.Event()
        loop = asyncio.get_running_loop()
        store = Database(DatabaseLocation.sqlite_file(tmp_path / "shield.sqlite3"))
        store._engine = store._create_engine()

        def hold():
            loop.call_soon_threadsafe(reached.set)
            if not release.wait(3):
                raise RuntimeError("Synthetic statement was not released")
            return 1

        event.listen(
            store._engine.sync_engine,
            "connect",
            lambda connection, _: connection.create_function("synthetic_hold", 0, hold),
        )
        assert await store.open()
        scopes, returned = [], []

        async def write():
            async with store.transaction() as session:
                await TraceRepository().start(session, TRACE, ACTOR, "content.detail", datetime.now(UTC))
                await session.execute(text("SELECT synthetic_hold()"))
            return "stored"

        async def caller():
            if ending == "anyio":
                with anyio.CancelScope() as scope:
                    scopes.append(scope)
                    returned.append(await shielded(write()))
                    await anyio.lowlevel.checkpoint()
                assert scope.cancelled_caught
            else:
                returned.append(await shielded(write()))

        task = asyncio.create_task(caller())
        try:
            await asyncio.wait_for(reached.wait(), 2)
            if ending == "anyio":
                scopes[0].cancel()
            else:
                task.cancel()
            await asyncio.sleep(0)
            if ending == "repeated":
                task.cancel()
                await asyncio.sleep(0)
            assert not task.done(), "The owned SQL write must finish before the caller exits"
            release.set()
            async with asyncio.timeout(3):
                if ending == "anyio":
                    await task
                else:
                    with pytest.raises(asyncio.CancelledError):
                        await task
            assert returned == (["stored"] if ending == "anyio" else [])
            async with store.transaction() as session:
                [row] = (await session.execute(select(traces))).all()
                assert (row.id, row.actor, row.status) == (TRACE, ACTOR.username, "running")
            assert store._engine.pool.checkedout() == 0
        finally:
            release.set()
            if not task.done():
                task.cancel()
            async with asyncio.timeout(3):
                await asyncio.gather(task, return_exceptions=True)
                await store.close()

    asyncio.run(run())


def test_storage_deadline_rolls_back_and_leaves_no_owned_write_or_checked_out_connection(tmp_path):
    async def run():
        store = Database(DatabaseLocation.sqlite_file(tmp_path / "deadline.sqlite3"))
        assert await store.open()
        finished = asyncio.Event()

        async def write():
            try:
                async with store.transaction() as session:
                    await TraceRepository().start(session, TRACE, ACTOR, "content.detail", datetime.now(UTC))
                    await asyncio.Event().wait()
            finally:
                finished.set()

        try:
            async with asyncio.timeout(2):
                with pytest.raises(StorageUnavailable):
                    await shielded(write(), seconds=0.05)
            assert finished.is_set()
            async with store.transaction() as session:
                assert (await session.execute(select(traces))).all() == []
            assert store._engine.pool.checkedout() == 0
        finally:
            async with asyncio.timeout(2):
                await store.close()

    asyncio.run(run())


def test_ordinary_transaction_cancellation_rolls_back_and_keeps_storage_healthy(tmp_path):
    async def run():
        store = Database(DatabaseLocation.sqlite_file(tmp_path / "rollback.sqlite3"))
        assert await store.open()
        reached = asyncio.Event()

        async def ordinary():
            async with store.transaction() as session:
                await TraceRepository().start(session, TRACE, ACTOR, "content.detail", datetime.now(UTC))
                reached.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(ordinary())
        try:
            await asyncio.wait_for(reached.wait(), 2)
            task.cancel()
            async with asyncio.timeout(2):
                with pytest.raises(asyncio.CancelledError):
                    await task
            async with store.transaction() as session:
                assert (await session.execute(select(traces))).all() == []
            assert (await store.status()).available
            assert store._engine.pool.checkedout() == 0
        finally:
            if not task.done():
                task.cancel()
            async with asyncio.timeout(2):
                await asyncio.gather(task, return_exceptions=True)
                await store.close()

    asyncio.run(run())


def test_inner_timeout_is_not_reclassified_as_the_storage_deadline():
    async def unrelated_timeout():
        raise TimeoutError("Synthetic unrelated timeout")

    async def run():
        with pytest.raises(TimeoutError, match="Synthetic unrelated"):
            await shielded(unrelated_timeout())

    asyncio.run(run())


@pytest.mark.parametrize("coincident", [False, True])
def test_cancelled_caller_drains_owned_failure_without_replacing_cancellation_or_orphaning_error(
    tmp_path, coincident
):
    async def run():
        store = Database(DatabaseLocation.sqlite_file(tmp_path / "failure.sqlite3"))
        assert await store.open()
        reached, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()
        loop = asyncio.get_running_loop()
        prior_handler = loop.get_exception_handler()
        orphaned = []
        loop.set_exception_handler(lambda _, context: orphaned.append(context["message"]))

        async def write():
            try:
                async with store.transaction() as session:
                    await TraceRepository().start(session, TRACE, ACTOR, "content.detail", datetime.now(UTC))
                    reached.set()
                    await release.wait()
                    raise RuntimeError("Synthetic owned failure")
            finally:
                finished.set()
                if coincident:
                    # Run before the shield callback observes this completed failure.
                    loop.call_soon(task.cancel)

        task = asyncio.create_task(shielded(write()))
        try:
            await asyncio.wait_for(reached.wait(), 2)
            if not coincident:
                task.cancel()
                await asyncio.sleep(0)
            release.set()
            async with asyncio.timeout(2):
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert finished.is_set()
            async with store.transaction() as session:
                assert (await session.execute(select(traces))).all() == []
            assert store._engine.pool.checkedout() == 0 and orphaned == []
        finally:
            release.set()
            if not task.done():
                task.cancel()
            async with asyncio.timeout(2):
                await asyncio.gather(task, return_exceptions=True)
                await store.close()
            loop.set_exception_handler(prior_handler)

    asyncio.run(run())


def test_deadline_during_real_sqlite_statement_drains_cleanup_and_rolls_back(tmp_path):
    async def run():
        loop = asyncio.get_running_loop()
        reached, release = asyncio.Event(), threading.Event()
        store = Database(DatabaseLocation.sqlite_file(tmp_path / "statement-deadline.sqlite3"))
        store._engine = store._create_engine()

        def hold():
            loop.call_soon_threadsafe(reached.set)
            if not release.wait(3):
                raise RuntimeError("Synthetic statement deadline was not released")
            return 1

        event.listen(
            store._engine.sync_engine,
            "connect",
            lambda connection, _: connection.create_function("synthetic_hold", 0, hold),
        )
        assert await store.open()

        async def write():
            async with store.transaction() as session:
                await TraceRepository().start(session, TRACE, ACTOR, "content.detail", datetime.now(UTC))
                await session.execute(text("SELECT synthetic_hold()"))

        async def unblock():
            await asyncio.wait_for(reached.wait(), 2)
            # Keep the actual driver statement pending beyond the owned deadline.
            await asyncio.sleep(0.35)
            release.set()

        controller = asyncio.create_task(unblock())
        try:
            async with asyncio.timeout(2):
                with pytest.raises(StorageUnavailable):
                    await shielded(write(), seconds=0.3)
                await controller
            assert reached.is_set()
            async with store.transaction() as session:
                assert (await session.execute(select(traces))).all() == []
            assert (await store.status()).available
            assert store._engine.pool.checkedout() == 0
        finally:
            release.set()
            if not controller.done():
                controller.cancel()
            async with asyncio.timeout(2):
                await asyncio.gather(controller, return_exceptions=True)
                await store.close()

    asyncio.run(run())
