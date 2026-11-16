"""Owner-private change history against migrated temporary SQLite; no native requests."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta, timezone
from typing import get_args

import pytest
from pydantic import ValidationError
from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.sharing import PortalAuthenticationError
from app.monitoring.logs.log_debug_status import STAGES
from app.monitoring.logs.logging_change_models import (
    LoggingChangeEvent,
    LoggingChangeRequest,
    LoggingChangeStage,
    completed_change_hour,
)
from app.monitoring.logs.logging_change_storage import LoggingChangeStorage
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from tests.test_log_debug_recovery_storage import fresh, prepared
from tests.test_log_debug_status import no_private, snapshot
from tests.test_log_debug_storage import ALICE, AT, PRIVATE, SESSION, confirm, inspection, runtime

END = AT + timedelta(hours=1)


def request(hour=AT):
    return LoggingChangeRequest(hour_start=hour)


async def read(database, clock, *, actor=ALICE, query=None, admission=confirm):
    return await LoggingChangeStorage(database, clock=clock).read(
        actor, query or request(), confirm=admission
    )


async def reserved(store, clock, *, actor=ALICE, source="Portal"):
    clock.at = AT
    capture = inspection(source)
    preview = await store.create_preview(actor, SESSION, capture, confirm=confirm)
    return await store.reserve(actor, preview.id, SESSION, capture, confirm=confirm)


def is_history(statement):
    return hasattr(statement, "selected_columns") and "joined_action_id" in statement.selected_columns


def test_completed_change_hour_revalidates_constructed_inputs_and_exact_retention():
    now = AT + timedelta(days=90)
    assert completed_change_hour(request(), now).hour_start == AT
    assert completed_change_hour(request(), END).hour_start == AT
    assert get_args(LoggingChangeStage) and set(get_args(LoggingChangeStage)) == STAGES
    for query in (
        request(hour=END),
        request().model_copy(update={"hour_start": AT + timedelta(microseconds=1)}),
        LoggingChangeRequest.model_construct(hour_start=AT.replace(tzinfo=None)),
        LoggingChangeRequest.model_construct(hour_start="private-invalid-time"),
        {"hour_start": AT},
    ):
        with pytest.raises(ValueError, match="completed aligned UTC"):
            completed_change_hour(query, END)
    for value in (
        now + timedelta(microseconds=1),
        END.replace(tzinfo=None),
        END.astimezone(timezone(timedelta(hours=2))),
        AT,
        None,
    ):
        with pytest.raises(ValueError):
            completed_change_hour(request(), value)
    for value in (AT + timedelta(seconds=1), AT.astimezone(timezone(timedelta(hours=2)))):
        with pytest.raises(ValidationError):
            request(value)
    with pytest.raises(ValidationError):
        LoggingChangeRequest(hour_start=AT, source="hosting")


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_real_store_request_outcomes_and_observed_fine_remain_distinct_without_writes(
    isolated_operation_storage, source, outcome
):
    async def run():
        async with prepared(isolated_operation_storage, source=source, outcome=outcome) as (
            database,
            store,
            _,
            clock,
            record,
        ):
            await store.reconcile(ALICE, record.id, record.version, fresh(record, clock), confirm=confirm)
            clock.at = END
            before = await snapshot(database)
            history = await read(database, clock)
            assert {item.stage for item in history.events[:2]} == {"reserved", "dispatching"}
            assert [item.stage for item in history.events[2:]] == [outcome, "fine_confirmed"]
            assert all(item.source == source and item.action_id == record.id for item in history.events)
            assert history.hour_start == AT and history.hour_end == END and history.checked_at == END
            assert not history.truncated
            assert history.target_association == history.coverage == "not_established"
            text = history.model_dump_json()
            assert "unknown attempts remain unknown" in text and "cause of a slowdown" in text
            assert "Source aliases are displayed as recorded" in text
            assert await snapshot(database) == before
            no_private(history)
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


def test_empty_hour_and_preview_are_not_complete_change_coverage(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            await store.create_preview(ALICE, SESSION, inspection(), confirm=confirm)
            clock.at = END
            history = await read(database, clock)
            assert history.events == [] and not history.truncated
            assert history.coverage == history.target_association == "not_established"
            assert "Other operators" in history.model_dump_json()

    asyncio.run(run())


def test_exact_owner_case_portal_and_metadata_consistency_are_sql_scoped(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            expected = await reserved(store, clock)
            # Additional private owner metadata is deliberately seeded directly:
            # actual simultaneous native reservations correctly share a target lock.
            others = [
                Actor(ALICE.portal, "Alice"),
                Actor(ALICE.portal, "bob"),
                Actor("https://elsewhere.example/portal", "alice"),
                Actor(ALICE.portal, "temporary"),
            ]
            for other in others:
                preview = await store.create_preview(other, SESSION, inspection(), confirm=confirm)
                async with database.transaction() as session:
                    await session.execute(update(actions).where(actions.c.id == preview.id).values(version=1))
                    await session.execute(
                        insert(events).values(
                            id=new_id(), action_id=preview.id, stage="reserved", created_at=AT
                        )
                    )
            damaged = preview
            async with database.transaction() as session:
                await session.execute(
                    update(actions).where(actions.c.id == damaged.id).values(actor_key=ALICE.key)
                )
            clock.at = END
            history = await read(database, clock)
            assert [item.action_id for item in history.events] == [expected.id]
            assert not (await read(database, clock, actor=Actor(ALICE.portal, "nobody"))).events
            assert len((await read(database, clock, actor=Actor(ALICE.portal, "Alice"))).events) == 1
            with pytest.raises(ValueError, match="canonical"):
                await read(database, clock, actor=Actor(ALICE.portal + "/", ALICE.username))

    asyncio.run(run())


def test_half_open_hour_orders_by_event_time_then_id(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record = await reserved(store, clock)
            async with database.transaction() as session:
                await session.execute(
                    update(actions)
                    .where(actions.c.id == record.id)
                    .values(created_at=AT - timedelta(seconds=1), updated_at=END)
                )
                await session.execute(
                    update(events)
                    .where(events.c.action_id == record.id)
                    .values(created_at=AT - timedelta(microseconds=1))
                )
                for identifier, at in ((4, END), (3, END - timedelta(microseconds=1)), (2, AT), (1, AT)):
                    await session.execute(
                        insert(events).values(
                            id=f"{identifier:032x}",
                            action_id=record.id,
                            stage="restore_check_failed",
                            created_at=at,
                        )
                    )
            clock.at = END
            history = await read(database, clock)
            assert [item.id for item in history.events] == [f"{n:032x}" for n in (1, 2, 3)]
            assert [item.recorded_at for item in history.events] == [AT, AT, END - timedelta(microseconds=1)]

    asyncio.run(run())


@pytest.mark.parametrize("count", [199, 200, 201, 250])
def test_two_hundred_event_cap_and_explicit_truncation_include_ties(isolated_operation_storage, count):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record = await reserved(store, clock)
            async with database.transaction() as session:
                original_id = (await session.execute(select(events.c.id))).scalar_one()
                await session.execute(
                    insert(events),
                    [
                        dict(
                            id=f"{index:032x}",
                            action_id=record.id,
                            stage="restore_check_failed",
                            created_at=AT,
                        )
                        for index in range(1, count)
                    ],
                )
            clock.at = END
            history = await read(database, clock)
            expected = sorted([original_id, *(f"{index:032x}" for index in range(1, count))])[:200]
            assert [item.id for item in history.events] == expected
            assert history.truncated is (count > 200)
            assert len(history.events) == min(count, 200)

    asyncio.run(run())


def test_only_scalar_columns_are_loaded_and_private_action_snapshots_are_not_validated(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record = await reserved(store, clock)
            async with database.transaction() as session:
                await session.execute(
                    update(actions)
                    .where(actions.c.id == record.id)
                    .values(baseline=PRIVATE, identity=PRIVATE, session_ref=PRIVATE, physical_key=PRIVATE)
                )
            selected = []
            original = AsyncSession.execute

            async def tracked(self, statement, *args, **kwargs):
                if is_history(statement):
                    selected.extend(column.name for column in statement.selected_columns)
                return await original(self, statement, *args, **kwargs)

            monkeypatch.setattr(AsyncSession, "execute", tracked)
            clock.at = END
            history = await read(database, clock)
            assert len(history.events) == 1
            assert selected == [
                "id",
                "action_id",
                "stage",
                "created_at",
                "joined_action_id",
                "source",
                "action_created_at",
                "action_updated_at",
                "action_version",
            ]
            no_private(history)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["entry", "sql", "exit"])
@pytest.mark.parametrize("change", ["backward", "non_utc", "naive", "retention"])
def test_clock_and_retention_are_rechecked_after_storage_waits(
    isolated_operation_storage, monkeypatch, phase, change
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            clock.at = AT + timedelta(days=90)

            def changed():
                clock.at = {
                    "backward": clock.at - timedelta(microseconds=1),
                    "non_utc": clock.at.astimezone(timezone(timedelta(hours=2))),
                    "naive": clock.at.replace(tzinfo=None),
                    "retention": clock.at + timedelta(microseconds=1),
                }[change]

            transaction = database.transaction
            execute = AsyncSession.execute

            @asynccontextmanager
            async def waiting_transaction():
                async with transaction() as session:
                    if phase == "entry":
                        changed()
                    yield session
                if phase == "exit":
                    changed()

            async def waiting_sql(self, statement, *args, **kwargs):
                result = await execute(self, statement, *args, **kwargs)
                if phase == "sql" and is_history(statement):
                    changed()
                return result

            monkeypatch.setattr(database, "transaction", waiting_transaction)
            monkeypatch.setattr(AsyncSession, "execute", waiting_sql)
            with pytest.raises(OperationsError) as error:
                await read(database, clock)
            assert error.value.code == "LOGGING_CHANGE_CLOCK_CHANGED"
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["entry", "sql", "exit"])
def test_session_revocation_during_storage_withholds_history_and_releases_pool(
    isolated_operation_storage, monkeypatch, phase
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            await reserved(store, clock)
            clock.at = END
            live = True
            transaction = database.transaction
            execute = AsyncSession.execute

            def admission():
                if not live:
                    raise PortalAuthenticationError()

            @asynccontextmanager
            async def waiting_transaction():
                nonlocal live
                async with transaction() as session:
                    if phase == "entry":
                        live = False
                    yield session
                if phase == "exit":
                    live = False

            async def waiting_sql(self, statement, *args, **kwargs):
                nonlocal live
                result = await execute(self, statement, *args, **kwargs)
                if phase == "sql" and is_history(statement):
                    live = False
                return result

            monkeypatch.setattr(database, "transaction", waiting_transaction)
            monkeypatch.setattr(AsyncSession, "execute", waiting_sql)
            with pytest.raises(PortalAuthenticationError):
                await read(database, clock, admission=admission)
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


def test_cancellation_after_sql_does_not_leak_connection_or_change_obligation(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            await reserved(store, clock)
            clock.at = END
            before = await snapshot(database)
            entered, release = asyncio.Event(), asyncio.Event()
            execute = AsyncSession.execute

            async def waiting(self, statement, *args, **kwargs):
                result = await execute(self, statement, *args, **kwargs)
                if is_history(statement):
                    entered.set()
                    await release.wait()
                return result

            monkeypatch.setattr(AsyncSession, "execute", waiting)
            task = asyncio.create_task(read(database, clock))
            try:
                await asyncio.wait_for(entered.wait(), 2)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 2)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            assert database._engine.sync_engine.pool.checkedout() == 0
            assert await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "damage", ["stage", "source", "id", "version", "action_created", "action_updated", "event_before_action"]
)
def test_corrupt_scalar_metadata_returns_only_safe_error_without_loading_private_evidence(
    isolated_operation_storage, damage
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            await reserved(store, clock)
            async with database.transaction() as session:
                if damage == "stage":
                    await session.execute(update(events).values(stage=PRIVATE))
                elif damage == "source":
                    await session.execute(update(actions).values(source=PRIVATE))
                elif damage == "id":
                    await session.execute(update(events).values(id=PRIVATE))
                elif damage == "version":
                    await session.execute(update(actions).values(version=0))
                elif damage == "action_created":
                    await session.execute(update(actions).values(created_at=END + timedelta(seconds=1)))
                elif damage == "action_updated":
                    await session.execute(update(actions).values(updated_at=END + timedelta(seconds=1)))
                else:
                    await session.execute(
                        update(actions).values(created_at=AT + timedelta(seconds=1), updated_at=END)
                    )
            clock.at = END
            before = await snapshot(database)
            with pytest.raises(OperationsError) as error:
                await read(database, clock)
            assert error.value.status == 503 and error.value.code == "LOGGING_CHANGE_HISTORY_INVALID"
            assert PRIVATE not in str(error.value) and await snapshot(database) == before
            assert database._engine.sync_engine.pool.checkedout() == 0

    asyncio.run(run())


def test_public_event_model_cannot_accept_private_fields_or_unknown_stages():
    event = dict(id="a" * 32, action_id="b" * 32, source="Portal", stage="unknown", recorded_at=AT)
    assert LoggingChangeEvent(**event).stage == "unknown"
    for changes in ({"stage": PRIVATE}, {"executor": PRIVATE}, {"source": "https://private.example"}):
        with pytest.raises(ValidationError) as error:
            LoggingChangeEvent(**(event | changes))
        assert PRIVATE not in str(error.value)
