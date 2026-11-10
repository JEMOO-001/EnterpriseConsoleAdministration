"""Durable lifecycle on migrated temporary SQLite: single claim, irreversible fencing, bounds."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import Update, update

from app.inventory.client import Exchange
from app.inventory.data_validation_authority import NativeDataValidationAdmission
from app.inventory.data_validation_dispatch import DataValidationDispatch
from app.inventory.data_validation_models import DataValidationRecord, Settlement, ValidationFacts
from app.inventory.data_validation_store import (
    MAX_PREVIEWS_PER_ACTOR,
    DataValidationStore,
)
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.database import Database, StorageUnavailable
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import data_validation_actions as actions
from tests.data_validation_support import ADMIN, PORTAL
from tests.operations_support import ManualClock

ALICE = Actor(PORTAL, "alice")
BOB = Actor(PORTAL, "bob")
SESSION = "1" * 64
PHYSICAL = "2" * 64


def allow() -> None:
    return None


@asynccontextmanager
async def store(path):
    clock = ManualClock()
    database = Database(DatabaseLocation.sqlite_file(path), clock=clock)
    assert await database.open()
    try:
        yield DataValidationStore(database, clock, retention_days=30), clock, database
    finally:
        await database.close()


def preview(clock, actor=ALICE, physical=PHYSICAL, admission="3" * 64, kind=None) -> DataValidationRecord:
    now = clock.now()
    return DataValidationRecord(
        id=new_id(),
        portal=actor.portal,
        username=actor.username,
        session_ref=SESSION,
        operation="validate_all" if kind is None else "machine",
        source="hosting",
        selector=None if kind is None else kind,
        kind=kind,
        source_label="Hosting Server",
        selector_label=None if kind is None else "Store label",
        physical_ref=physical,
        admission_ref=admission,
        preview_trace=None,
        apply_trace=None,
        captured_at=now,
        created_at=now,
        expires_at=now + timedelta(seconds=120),
        updated_at=now,
        claimed_at=None,
        claim_until=None,
        intent_at=None,
        settled_at=None,
        observed_at=None,
        state="preview",
        version=0,
        abandon_reason=None,
        send_fence=None,
        outcome=None,
        unknown_reason=None,
        native_code=None,
        http_status=None,
        duration_ms=None,
        facts=None,
    )


async def claimed(actions_store, clock, **values):
    record = await actions_store.create_preview(preview(clock, **values), confirm=allow)
    actor = Actor(record.portal, record.username)
    return await actions_store.claim(actor, record.id, SESSION, None, confirm=allow)


def test_a_preview_is_claimed_once_and_a_lost_claim_cannot_return_to_preview(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            record = await records.create_preview(preview(clock), confirm=allow)
            first = records.claim(ALICE, record.id, SESSION, None, confirm=allow)
            second = records.claim(ALICE, record.id, SESSION, None, confirm=allow)
            results = await asyncio.gather(first, second, return_exceptions=True)
            winners = [result for result in results if not isinstance(result, BaseException)]
            losers = [result for result in results if isinstance(result, OperationsError)]
            assert len(winners) == 1 and [loser.code for loser in losers] == ["DATA_VALIDATION_PREVIEW_USED"]
            _, receipt = winners[0]
            await records.abandon(receipt, "admission_refused")
            status = await records.status(ALICE, record.id, confirm=allow)
            assert (status.state, status.progress, status.abandon_reason) == (
                "abandoned",
                "no_intent_recorded",
                "admission_refused",
            )
            with pytest.raises(OperationsError) as error:
                await records.claim(ALICE, record.id, SESSION, None, confirm=allow)
            assert error.value.code == "DATA_VALIDATION_PREVIEW_USED"
            with pytest.raises(OperationsError) as error:
                await records.claim(BOB, record.id, SESSION, None, confirm=allow)
            assert error.value.code == "NOT_FOUND"

    asyncio.run(run())


def test_unfenced_stale_claim_stays_unresolved_and_fencing_survives_clock_rewind(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            record, stale = await claimed(records, clock)
            clock.advance(121)
            # A read never settles: no permanent "never sent" while storage still admits the claimant.
            assert (await records.status(ALICE, record.id, confirm=allow)).progress == "claim_unresolved"
            # Another actor's claim on the same physical endpoint fences it irreversibly.
            other, _ = await claimed(records, clock, actor=BOB, admission="4" * 64)
            fenced = await records.status(ALICE, record.id, confirm=allow)
            assert (fenced.state, fenced.abandon_reason) == ("abandoned", "stale_claim")
            clock.advance(-300)  # A wall-clock rewind cannot revive the fenced claim.
            with pytest.raises(OperationsError) as error:
                await records.record_intent(
                    stale.model_copy(update={"claim_mono": clock.monotonic()}), confirm=allow
                )
            assert error.value.code == "DATA_VALIDATION_CLAIM_LOST"
            assert (await records.status(ALICE, record.id, confirm=allow)).state == "abandoned"
            assert (await records.status(BOB, other.id, confirm=allow)).state == "claimed"

    asyncio.run(run())


def test_intent_excludes_the_endpoint_only_within_its_observation_bound(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            record, receipt = await claimed(records, clock)
            await records.record_intent(receipt, confirm=allow)
            assert (await records.status(ALICE, record.id, confirm=allow)).progress == "observing"
            waiting = await records.create_preview(
                preview(clock, actor=BOB, admission="5" * 64), confirm=allow
            )
            with pytest.raises(OperationsError) as error:
                await records.claim(BOB, waiting.id, SESSION, None, confirm=allow)
            assert error.value.code == "DATA_VALIDATION_TARGET_BUSY"
            # The refused claim did not consume the other preview.
            assert (await records.status(BOB, waiting.id, confirm=allow)).state == "preview"
            clock.advance(121)
            status = await records.status(ALICE, record.id, confirm=allow)
            assert (status.state, status.progress, status.outcome) == (
                "intent_recorded",
                "outcome_not_established",
                None,
            )
            late = await records.create_preview(preview(clock, actor=BOB, admission="6" * 64), confirm=allow)
            freed, _ = await records.claim(BOB, late.id, SESSION, None, confirm=allow)
            assert freed.state == "claimed"

    asyncio.run(run())


def test_spacing_follows_intent_time_and_claim_monotonic_window_is_enforced(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            _, receipt = await claimed(records, clock)
            intent = await records.record_intent(receipt, confirm=allow)
            await records.settle(intent, Settlement(outcome="fence_refused", send_fence="not_passed"))
            # fence_refused stores no observation and no response facts.
            soon = await records.create_preview(preview(clock, admission="7" * 64), confirm=allow)
            with pytest.raises(OperationsError) as error:
                await records.claim(ALICE, soon.id, SESSION, None, confirm=allow)
            assert error.value.code == "DATA_VALIDATION_TARGET_RECENT"
            clock.advance(61)
            _, receipt = await records.claim(ALICE, soon.id, SESSION, None, confirm=allow)
            clock._monotonic += 121  # Local monotonic expiry refuses intent even if wall time stalls.
            with pytest.raises(OperationsError):
                await records.record_intent(receipt, confirm=allow)

    asyncio.run(run())


def test_receipts_require_exact_owner_session_and_digests(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            record, receipt = await claimed(records, clock)
            for change in ({"session_ref": "9" * 64}, {"admission_ref": "8" * 64}, {"username": "bob"}):
                with pytest.raises(OperationsError):
                    await records.abandon(receipt.model_copy(update=change), "storage")
                with pytest.raises(OperationsError):
                    await records.record_intent(receipt.model_copy(update=change), confirm=allow)
            intent = await records.record_intent(receipt, confirm=allow)
            facts = ValidationFacts(acknowledgement="acknowledged", association="not_applicable")
            admitted = Settlement(
                outcome="response_admitted",
                send_fence="passed",
                http_status=200,
                duration_ms=5,
                facts=facts,
                observed_at=clock.now(),
            )
            with pytest.raises(StorageUnavailable):
                await records.settle(intent.model_copy(update={"physical_ref": "0" * 64}), admitted)
            await records.settle(intent, admitted)
            with pytest.raises(StorageUnavailable):
                await records.settle(intent, admitted)  # Exactly one settlement.
            status = await records.status(ALICE, record.id, confirm=allow)
            assert (status.outcome, status.send_fence, status.facts) == ("response_admitted", "passed", facts)
            assert status.intent_at <= status.observed_at <= status.settled_at

    asyncio.run(run())


@pytest.mark.parametrize(
    "corruption",
    [
        {"facts": '{"acknowledgement":"acknowledged","association":"not_applicable","extra":1}'},
        {"facts": "x" * 600},
        {"state": "claimed"},
        {"version": 2},
        {"intent_at": None},
        {"claim_until": None},
    ],
)
def test_corrupt_records_are_withheld_and_never_repaired(isolated_operation_storage, corruption):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            record, receipt = await claimed(records, clock)
            intent = await records.record_intent(receipt, confirm=allow)
            await records.settle(
                intent,
                Settlement(
                    outcome="response_admitted",
                    send_fence="passed",
                    http_status=200,
                    facts=ValidationFacts(acknowledgement="acknowledged", association="not_applicable"),
                    observed_at=clock.now(),
                ),
            )
            async with database.transaction() as session:
                await session.execute(update(actions).where(actions.c.id == record.id).values(**corruption))
            with pytest.raises(StorageUnavailable):
                await records.status(ALICE, record.id, confirm=allow)
            with pytest.raises(StorageUnavailable):
                await records.history(ALICE, confirm=allow)

    asyncio.run(run())


MACHINE_FACTS = ValidationFacts(
    acknowledgement="acknowledged",
    association="machine_listed",
    role="PRIMARY",
    machine_status="Started",
    machine_health="Healthy",
)


@pytest.mark.parametrize(
    "corruption",
    [
        # A relational row cannot carry spatiotemporal node or cluster facts.
        {"facts": '{"acknowledgement":"not_reported","association":"node_listed","cluster_status":"GREEN"}'},
        {
            "facts": '{"acknowledgement":"acknowledged","association":"machine_listed","cluster_status":"GREEN"}'
        },
        {"facts": '{"acknowledgement":"acknowledged","association":"not_applicable"}'},
        # A spatiotemporal row cannot carry per-machine facts.
        {"kind": "spatiotemporal"},
        {"selector_label": "x" * 81},
    ],
)
def test_saved_machine_facts_must_fit_their_operation_and_declared_kind(
    isolated_operation_storage, corruption
):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            record = await records.create_preview(preview(clock, kind="relational"), confirm=allow)
            _, receipt = await records.claim(ALICE, record.id, SESSION, None, confirm=allow)
            intent = await records.record_intent(receipt, confirm=allow)
            settlement = Settlement(
                outcome="response_admitted",
                send_fence="passed",
                http_status=200,
                facts=MACHINE_FACTS,
                observed_at=clock.now(),
            )
            await records.settle(intent, settlement)
            assert (await records.status(ALICE, record.id, confirm=allow)).facts == MACHINE_FACTS
            async with database.transaction() as session:
                await session.execute(update(actions).where(actions.c.id == record.id).values(**corruption))
            with pytest.raises(StorageUnavailable):
                await records.status(ALICE, record.id, confirm=allow)

    asyncio.run(run())


def test_observation_keeps_the_response_instant_and_backwards_clocks_never_fabricate_order(
    isolated_operation_storage,
):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            record, receipt = await claimed(records, clock)
            intent = await records.record_intent(receipt, confirm=allow)
            observed = clock.now()
            clock.advance(5)  # A held storage write after the response arrived.
            facts = ValidationFacts(acknowledgement="acknowledged", association="not_applicable")
            settlement = Settlement(
                outcome="response_admitted",
                send_fence="passed",
                http_status=200,
                facts=facts,
                observed_at=observed,
            )
            await records.settle(intent, settlement)
            status = await records.status(ALICE, record.id, confirm=allow)
            assert status.observed_at == observed and status.settled_at == observed + timedelta(seconds=5)

            other, second = await claimed(records, clock, admission="5" * 64, physical="6" * 64)
            clock.advance(-10)  # Wall clock moved backwards before the claim was settled.
            with pytest.raises(OperationsError) as error:
                await records.abandon(second, "admission_refused")
            assert error.value.code == "DATA_VALIDATION_CLOCK_CHANGED"
            assert (await records.status(ALICE, other.id, confirm=allow)).state == "claimed"
            clock.advance(10)
            late = await records.record_intent(second, confirm=allow)
            ahead = Settlement(
                outcome="response_admitted",
                send_fence="passed",
                http_status=200,
                facts=facts,
                observed_at=clock.now() + timedelta(seconds=30),
            )
            with pytest.raises(OperationsError):
                await records.settle(late, ahead)
            assert (await records.status(ALICE, other.id, confirm=allow)).state == "intent_recorded"

    asyncio.run(run())


class InterruptedClient:
    """Passes the real intent hook and final fence, then the process is interrupted."""

    def __init__(self, error: BaseException):
        self.error = error

    def with_confirmation(self, confirm):
        return self

    async def server_validate_all_data_items(self, admin, token, *, before_dispatch):
        final = await before_dispatch()
        final()
        raise self.error


@pytest.mark.parametrize("error", [KeyboardInterrupt(), SystemExit(1)])
def test_process_control_after_send_is_audited_then_rethrown_not_settled_as_normal(
    isolated_operation_storage, error
):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            record, receipt = await claimed(records, clock)
            native = NativeDataValidationAdmission(
                PHYSICAL, "3" * 64, TrustedTarget(ADMIN), SecretStr("server"), clock.now(), allow
            )
            dispatch = DataValidationDispatch(InterruptedClient(error), records, allow, clock=clock)
            with pytest.raises(type(error)):
                await dispatch.run(receipt, native, "validate_all", None)
            status = await records.status(ALICE, record.id, confirm=allow)
            assert (status.outcome, status.unknown_reason, status.send_fence) == (
                "unknown",
                "console_failure",
                "passed",
            )

    asyncio.run(run())


class AfterUpdate:
    """Delegating Database: runs `then` once, right after the real awaited SQLite UPDATE that writes
    `column` returns and before its transaction commits. Every statement still runs for real."""

    def __init__(self, database: Database, column: str, then):
        self._database, self._column, self._then = database, column, then
        self.fired = False

    @asynccontextmanager
    async def transaction(self):
        async with self._database.transaction() as session:
            yield _HeldSession(session, self)


class _HeldSession:
    def __init__(self, session, owner: AfterUpdate):
        self._session, self._owner = session, owner

    def __getattr__(self, name):
        return getattr(self._session, name)

    async def execute(self, statement, *args, **kwargs):
        result = await self._session.execute(statement, *args, **kwargs)
        owner = self._owner
        if not owner.fired and isinstance(statement, Update) and owner._column in statement.compile().params:
            owner.fired = True
            owner._then()
        return result


class Revocable:
    """Current authority that a storage wait can end: grant, session or configuration."""

    def __init__(self):
        self.ended = False

    def __call__(self) -> None:
        if self.ended:
            raise OperationsError(403, "DATA_VALIDATION_NOT_AUTHORIZED", "Authority ended.")

    def end(self) -> None:
        self.ended = True


class RecordingClient:
    """Uses the real intent hook and final fence; counts what would have been sent."""

    def __init__(self):
        self.sent = 0

    def with_confirmation(self, confirm):
        return self

    async def server_validate_all_data_items(self, admin, token, *, before_dispatch):
        final = await before_dispatch()
        final()
        self.sent += 1
        return Exchange({"status": "success"}, 200, 1)


def native_for(clock) -> NativeDataValidationAdmission:
    return NativeDataValidationAdmission(
        PHYSICAL, "3" * 64, TrustedTarget(ADMIN), SecretStr("server"), clock.now(), allow
    )


def test_authority_ending_during_the_claim_update_rolls_the_reservation_back(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            record = await records.create_preview(preview(clock), confirm=allow)
            authority = Revocable()
            held = DataValidationStore(AfterUpdate(database, "claim_until", authority.end), clock)
            receipts = []
            with pytest.raises(OperationsError):
                await held.claim(ALICE, record.id, SESSION, None, confirm=authority, receipts=receipts)
            assert (await records.status(ALICE, record.id, confirm=allow)).state == "preview"
            # The pre-commit receipt names a claim that never committed: it settles nothing.
            with pytest.raises(OperationsError):
                await records.abandon(receipts[0], "configuration_changed")

    asyncio.run(run())


@pytest.mark.parametrize("delay", ["wall_and_monotonic", "monotonic_only"])
def test_a_claim_update_that_outlives_its_window_cannot_commit_a_fresh_claim(
    isolated_operation_storage, delay
):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            record = await records.create_preview(preview(clock), confirm=allow)

            def blocked() -> None:
                if delay == "wall_and_monotonic":
                    clock.advance(121)
                else:
                    clock._monotonic += 121

            held = DataValidationStore(AfterUpdate(database, "claim_until", blocked), clock)
            with pytest.raises(OperationsError):
                await held.claim(ALICE, record.id, SESSION, None, confirm=allow)
            assert (await records.status(ALICE, record.id, confirm=allow)).state == "preview"

    asyncio.run(run())


@pytest.mark.parametrize("delay", ["wall_and_monotonic", "monotonic_only", "authority_ended"])
def test_an_intent_update_that_outlives_the_claim_or_authority_never_sends(isolated_operation_storage, delay):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            record, receipt = await claimed(records, clock)
            authority = Revocable()

            def blocked() -> None:
                if delay == "wall_and_monotonic":
                    clock.advance(121)
                elif delay == "monotonic_only":
                    clock._monotonic += 121
                else:
                    authority.end()

            held = DataValidationStore(AfterUpdate(database, "intent_at", blocked), clock)
            client = RecordingClient()
            dispatch = DataValidationDispatch(client, held, authority, clock=clock)
            with pytest.raises(OperationsError):
                await dispatch.run(receipt, native_for(clock), "validate_all", None)
            assert client.sent == 0
            status = await records.status(ALICE, record.id, confirm=allow)
            # No intent committed, so the claim itself settles as having recorded none.
            assert (status.state, status.intent_at) == ("abandoned", None)

    asyncio.run(run())


def test_preview_bounds_retention_and_retained_history(isolated_operation_storage):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            for _ in range(MAX_PREVIEWS_PER_ACTOR):
                await records.create_preview(preview(clock), confirm=allow)
            with pytest.raises(OperationsError) as error:
                await records.create_preview(preview(clock), confirm=allow)
            assert error.value.code == "DATA_VALIDATION_PREVIEW_LIMIT"
            clock.advance(121)  # Expired previews are purged at the next preview.
            record, receipt = await claimed(records, clock)
            assert len((await records.history(ALICE, confirm=allow)).actions) == 1
            async with database.transaction() as session:
                await records.prune(session, PORTAL, clock.now() + timedelta(days=31))
            # Retention deletion is itself an irreversible fence for the old claimant.
            with pytest.raises(OperationsError):
                await records.record_intent(receipt, confirm=allow)
            assert (await records.history(ALICE, confirm=allow)).actions == []

    asyncio.run(run())


@pytest.mark.parametrize(
    "configured,canonical",
    [
        ("https://portal.example:443/portal", "https://portal.example/portal"),
        ("https://[2001:0db8:0000::1]:443/portal", "https://[2001:db8::1]/portal"),
    ],
)
def test_retention_matches_rows_through_the_canonical_configured_portal(
    isolated_operation_storage, configured, canonical
):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            owner, foreign = Actor(canonical, "alice"), Actor("https://other.example/portal", "alice")
            await records.create_preview(preview(clock, actor=owner), confirm=allow)
            kept = await records.create_preview(
                preview(clock, actor=foreign, physical="8" * 64), confirm=allow
            )
            old, _ = await claimed(records, clock, actor=owner, physical="9" * 64, admission="4" * 64)
            clock.advance(121)
            async with database.transaction() as session:
                await records.prune(session, configured, clock.now())
            # The expired preview is removed; the retained claim is not yet past retention.
            assert [item.id for item in (await records.history(owner, confirm=allow)).actions] == [old.id]
            async with database.transaction() as session:
                await records.prune(session, configured, clock.now() + timedelta(days=31))
            assert (await records.history(owner, confirm=allow)).actions == []
            # Another Portal's rows are never pruned by this Portal's retention.
            assert [item.id for item in (await records.history(foreign, confirm=allow)).actions] == [kept.id]

    asyncio.run(run())


class RewindAtNextTransaction:
    """Delegating Database that moves the wall clock back once, before the next storage unit."""

    def __init__(self, database: Database, clock: ManualClock, seconds: float):
        self._database, self._clock, self._seconds = database, clock, seconds
        self.armed = False

    @asynccontextmanager
    async def transaction(self):
        if self.armed:
            self.armed = False
            self._clock.advance(-self._seconds)
        async with self._database.transaction() as session:
            yield session


class ObservedLaterClient(RecordingClient):
    """Sends through the real hooks; the response arrives 5s after intent, then the clock rewinds."""

    def __init__(self, clock: ManualClock, rewind: RewindAtNextTransaction):
        super().__init__()
        self._clock, self._rewind = clock, rewind

    async def server_validate_all_data_items(self, admin, token, *, before_dispatch):
        result = await super().server_validate_all_data_items(admin, token, before_dispatch=before_dispatch)
        self._clock.advance(5)
        self._rewind.armed = True
        return result


def test_a_rewind_between_observation_and_storage_leaves_the_intent_unresolved_without_facts(
    isolated_operation_storage,
):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, database):
            record, receipt = await claimed(records, clock)
            rewind = RewindAtNextTransaction(database, clock, 3)  # observed T0+5, storage T0+2
            client = ObservedLaterClient(clock, rewind)
            dispatch = DataValidationDispatch(client, DataValidationStore(rewind, clock), allow, clock=clock)
            with pytest.raises(OperationsError) as error:
                await dispatch.run(receipt, native_for(clock), "validate_all", None)
            assert error.value.code == "DATA_VALIDATION_CLOCK_CHANGED" and client.sent == 1
            # Conservative: no second settlement, no fabricated order, no facts.
            status = await records.status(ALICE, record.id, confirm=allow)
            assert (status.state, status.outcome, status.facts, status.observed_at) == (
                "intent_recorded",
                None,
                None,
                None,
            )

    asyncio.run(run())


class CancelledBeforeFenceClient:
    """Records intent through the real hook, then is cancelled before the final send fence."""

    def __init__(self):
        self.sent = 0

    def with_confirmation(self, confirm):
        return self

    async def server_validate_all_data_items(self, admin, token, *, before_dispatch):
        await before_dispatch()
        raise asyncio.CancelledError()


def test_cancellation_after_intent_but_before_the_final_fence_records_that_nothing_was_opened(
    isolated_operation_storage,
):
    async def run():
        async with store(isolated_operation_storage) as (records, clock, _):
            record, receipt = await claimed(records, clock)
            client = CancelledBeforeFenceClient()
            dispatch = DataValidationDispatch(client, records, allow, clock=clock)
            with pytest.raises(asyncio.CancelledError):
                await dispatch.run(receipt, native_for(clock), "validate_all", None)
            assert client.sent == 0
            status = await records.status(ALICE, record.id, confirm=allow)
            # The fence did not pass (here interrupted, not refused): the request was never opened.
            assert (status.state, status.outcome, status.send_fence, status.http_status) == (
                "settled",
                "fence_refused",
                "not_passed",
                None,
            )

    asyncio.run(run())


def test_downgrade_waits_only_for_actions_inside_their_bounded_window(tmp_path):
    async def run():
        path = tmp_path / "downgrade.sqlite3"
        async with store(path) as (records, clock, database):
            clock._now = clock.now().replace(year=clock.now().year - 1)  # Old unresolved rows.
            _, receipt = await claimed(records, clock)
            await records.record_intent(receipt, confirm=allow)
            migrator = SchemaMigrator()
            async with database._engine.begin() as connection:
                await connection.run_sync(lambda sync: migrator.downgrade(sync, "0010_service_query_cohorts"))
                tables = await connection.run_sync(lambda sync: sync.dialect.get_table_names(sync))
                await connection.run_sync(lambda sync: migrator.upgrade(sync))
            assert "data_validation_actions" not in tables

        active = tmp_path / "active.sqlite3"
        async with store(active) as (records, clock, database):
            await claimed(records, clock)  # Claimed within its real bounded window.
            migrator = SchemaMigrator()
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError):
                    await connection.run_sync(
                        lambda sync: migrator.downgrade(sync, "0010_service_query_cohorts")
                    )

    asyncio.run(run())
