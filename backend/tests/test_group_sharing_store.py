"""Real migrated SQLite; internal storage only, no native sharing dispatch or API."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from sqlalchemy import Insert, Update, func, insert, inspect, select, update

from app.content.sharing_action_models import SharingActionOriginal
from app.content.sharing_action_store import GroupSharingActionStore
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database, StorageUnavailable
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import alert_previews, notice_archive_claims, notice_archive_requests, notice_archives
from app.storage.schema import group_sharing_actions as actions
from app.storage.schema import group_sharing_item_fences as fences
from app.storage.schema import group_sharing_previews as previews
from tests.operations_support import ManualClock

PORTAL = "https://example.test/portal"
ALICE, BOB = Actor(PORTAL, "alice"), Actor(PORTAL, "bob")
SESSION = "f" * 64
ITEM, GROUP = "a" * 32, "b" * 32


def allow():
    pass


def original(**changes):
    values = dict(
        operation="share",
        item_id=ITEM,
        group_id=GROUP,
        subject="reader",
        item_title="Saved synthetic map",
        item_type="Web Map",
        item_modified_ms=100,
        group_modified_ms=90,
        group_title="Synthetic group",
        group_owner="alice",
        group_access="org",
        caller_membership="owner",
        before_groups=(),
        membership="not_reported",
        memberships_truncated=True,
        dependencies=(),
        dependency_edges=0,
        dependencies_truncated=True,
        policy_ref="1" * 64,
        evidence_ref="2" * 64,
    )
    values.update(changes)
    return SharingActionOriginal(**values)


@asynccontextmanager
async def storage(path):
    clock = ManualClock()
    database = Database(DatabaseLocation.sqlite_file(path), clock=clock)
    assert await database.open()
    try:
        yield GroupSharingActionStore(database, clock), clock, database
    finally:
        await database.close()


async def claimed(store, actor=ALICE, **changes):
    proposal = original(**changes)
    preview = await store.create_preview(actor, SESSION, proposal, confirm=allow)
    claim = await store.claim(actor, SESSION, preview.id, proposal, confirmed=True, confirm=allow)
    return preview, claim


async def counts(database):
    async with database.transaction() as session:
        return tuple(
            [
                await session.scalar(select(func.count()).select_from(table))
                for table in (previews, actions, fences)
            ]
        )


def test_claim_reserves_recovery_and_restart_never_expires_the_item_fence(tmp_path):
    async def run():
        path = tmp_path / "sharing.sqlite3"
        async with storage(path) as (store, clock, database):
            preview, claim = await claimed(store)
            assert await counts(database) == (0, 2, 1)
            intent = await store.record_intent(claim, confirm=allow)
            clock.advance(60 * 60 * 24 * 90)
            assert (await store.owned(ALICE, claim.id, confirm=allow)).state == "intent"
            with pytest.raises(OperationsError):
                await store.claim(ALICE, SESSION, preview.id, preview.original, confirmed=True, confirm=allow)
            # No settlement is inferred when a process loses the native reply.
        async with storage(path) as (reopened, _, database):
            saved = await reopened.owned(ALICE, claim.id, confirm=allow)
            assert saved.intent_at == intent.intent_at and saved.receipt is None
            assert saved.original == preview.original
            assert await counts(database) == (0, 2, 1)
            fresh = await reopened.create_preview(BOB, SESSION, original(group_id="c" * 32), confirm=allow)
            with pytest.raises(OperationsError, match="fenced") as error:
                await reopened.claim(BOB, SESSION, fresh.id, fresh.original, confirmed=True, confirm=allow)
            assert error.value.code == "GROUP_SHARING_ITEM_FENCED"

    asyncio.run(run())


@pytest.mark.parametrize("confirmed", [False, 1, "true", None])
def test_literal_consent_is_required_before_any_reservation(tmp_path, confirmed):
    async def run():
        async with storage(tmp_path / "consent.sqlite3") as (store, _, database):
            proposal = original()
            preview = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            with pytest.raises(OperationsError) as error:
                await store.claim(ALICE, SESSION, preview.id, proposal, confirmed=confirmed, confirm=allow)
            assert error.value.code == "CONFIRMATION_REQUIRED"
            assert await counts(database) == (1, 0, 0)

    asyncio.run(run())


def test_exact_owner_session_and_full_original_binding(tmp_path):
    async def run():
        async with storage(tmp_path / "binding.sqlite3") as (store, _, database):
            preview = await store.create_preview(ALICE, SESSION, original(), confirm=allow)
            for actor, session_ref in (
                (BOB, SESSION),
                (Actor(PORTAL, "Alice"), SESSION),
                (Actor("https://other.test/portal", "alice"), SESSION),
                (ALICE, "e" * 64),
            ):
                with pytest.raises(OperationsError) as error:
                    await store.claim(
                        actor, session_ref, preview.id, preview.original, confirmed=True, confirm=allow
                    )
                assert error.value.status == 404
            for change in (
                dict(subject="other"),
                dict(evidence_ref="9" * 64),
                dict(policy_ref="8" * 64),
                dict(dependencies_truncated=False),
                dict(item_modified_ms=101),
            ):
                with pytest.raises(OperationsError):
                    await store.claim(
                        ALICE, SESSION, preview.id, original(**change), confirmed=True, confirm=allow
                    )
            assert await counts(database) == (1, 0, 0)
            for actor in (BOB, Actor(PORTAL, "Alice"), Actor("https://other.test/portal", "alice")):
                with pytest.raises(OperationsError) as error:
                    await store.owned(actor, preview.id, confirm=allow)
                assert error.value.status == 404

    asyncio.run(run())


@pytest.mark.parametrize("receipt", ["unknown", "refused"])
def test_unknown_or_refused_receipt_cannot_open_recovery_or_release_a_fence(tmp_path, receipt):
    async def run():
        async with storage(tmp_path / "unknown.sqlite3") as (store, _, database):
            _, claim = await claimed(store)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, receipt)
            with pytest.raises(OperationsError):
                await store.complete(intent, "accepted")
            proposal = original(operation="unshare", before_groups=(GROUP,), recovery_of=claim.id)
            preview = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            with pytest.raises(OperationsError) as error:
                await store.claim(ALICE, SESSION, preview.id, proposal, confirmed=True, confirm=allow)
            assert error.value.code == "GROUP_SHARING_RECOVERY_UNVERIFIED"
            assert await counts(database) == (1, 2, 1)

    asyncio.run(run())


def test_reserved_recovery_still_claims_when_owner_and_global_primary_capacity_are_full(tmp_path):
    async def run():
        async with storage(tmp_path / "capacity.sqlite3") as (store, clock, database):
            preview, claim = await claimed(store)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            # Structural count fixtures, not 999 native/public action lifecycles.
            async with database.transaction() as session:
                for number in range(1, 1000):
                    actor = ALICE if number < 100 else BOB
                    primary_id, recovery_id = f"{number:032x}", f"{number + 2000:032x}"
                    values = dict(
                        portal=PORTAL,
                        actor_key=actor.key,
                        actor=actor.username,
                        item_id=f"{number + 4000:032x}",
                        group_id=GROUP,
                        created_at=clock.now(),
                    )
                    await session.execute(insert(actions).values(id=primary_id, state="claimed", **values))
                    await session.execute(
                        insert(actions).values(
                            id=recovery_id, recovery_of=primary_id, state="reserved", **values
                        )
                    )
            new = await store.create_preview(ALICE, SESSION, original(item_id="d" * 32), confirm=allow)
            with pytest.raises(OperationsError) as error:
                await store.claim(ALICE, SESSION, new.id, new.original, confirmed=True, confirm=allow)
            assert error.value.code == "GROUP_SHARING_ACTION_CAPACITY"
            proposal = original(
                operation="unshare", before_groups=(GROUP,), recovery_of=claim.id, evidence_ref="3" * 64
            )
            recovery = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            recovered = await store.claim(
                ALICE, SESSION, recovery.id, proposal, confirmed=True, confirm=allow
            )
            assert recovered.id != claim.id
            assert (await store.owned(ALICE, claim.id, confirm=allow)).original == preview.original
            assert (await store.owned(ALICE, recovered.id, confirm=allow)).original == proposal
            assert (await store.owned(ALICE, recovery.id, confirm=allow)).id == recovered.id
            assert await counts(database) == (1, 2000, 1)
            recovery_intent = await store.record_intent(recovered, confirm=allow)
            await store.complete(recovery_intent, "accepted")
            # An accepted recovery unshare releases the fence: the item is back
            # to Private, so the exclusion it enforced is over. A refused or
            # unknown receipt never releases one (see
            # test_unknown_or_refused_receipt_cannot_open_recovery_or_release_a_fence).
            assert await counts(database) == (1, 2000, 0)

    asyncio.run(run())


def test_direct_unshare_without_a_console_share_claims_and_releases_the_fence(tmp_path):
    """A Portal-shared item has no reserved recovery row, so a direct
    unshare creates its own action row and fence instead of refusing.

    This is the maintainer's 2026-11-25 live failure: a Web Map shared with two
    groups from Portal, unshared from one group through the Console, got a
    409 before any Portal POST because claim() required a reservation that
    only a Console share creates.
    """

    async def run():
        path = tmp_path / "portal-unshare.sqlite3"
        async with storage(path) as (store, _, database):
            proposal = original(operation="unshare", before_groups=(GROUP,))
            preview = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            claim = await store.claim(ALICE, SESSION, preview.id, proposal, confirmed=True, confirm=allow)
            assert claim.id == preview.id
            assert await counts(database) == (0, 1, 1)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            assert await counts(database) == (0, 1, 0)
            saved = await store.owned(ALICE, claim.id, confirm=allow)
            assert saved.state == "completed" and saved.receipt == "accepted"
            assert saved.original == proposal

    asyncio.run(run())


def test_direct_unshare_by_another_operator_after_the_fence_is_released(tmp_path):
    """A direct unshare is owned by its claiming operator, so an
    administrator unsharing on behalf is not blocked by a reservation
    owned by the user who shared through the Console."""

    async def run():
        path = tmp_path / "admin-unshare.sqlite3"
        async with storage(path) as (store, _, database):
            _, claim = await claimed(store)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            await store.release_fence(ALICE, ITEM, claim.id)
            assert await store.fenced(ALICE, ITEM) is False
            proposal = original(operation="unshare", before_groups=(GROUP,))
            preview = await store.create_preview(BOB, SESSION, proposal, confirm=allow)
            direct = await store.claim(BOB, SESSION, preview.id, proposal, confirmed=True, confirm=allow)
            assert direct.id == preview.id and direct.actor == BOB
            assert await counts(database) == (0, 3, 1)
            direct_intent = await store.record_intent(direct, confirm=allow)
            await store.complete(direct_intent, "accepted")
            assert await counts(database) == (0, 3, 0)

    asyncio.run(run())


def test_direct_unshare_refuses_when_a_live_fence_blocks_the_item(tmp_path):
    """A share still in flight fences the item: a direct unshare of any
    group waits until that action settles, instead of racing its POST."""

    async def run():
        path = tmp_path / "fenced-unshare.sqlite3"
        async with storage(path) as (store, _, database):
            _, claim = await claimed(store)
            assert await store.fenced(ALICE, ITEM) is True
            proposal = original(operation="unshare", before_groups=("c" * 32,), group_id="c" * 32)
            preview = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            with pytest.raises(OperationsError) as error:
                await store.claim(ALICE, SESSION, preview.id, proposal, confirmed=True, confirm=allow)
            assert error.value.code == "GROUP_SHARING_ITEM_FENCED"
            assert "fenced" in error.value.message
            assert await counts(database) == (1, 2, 1)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            assert await store.fenced(ALICE, ITEM) is True

    asyncio.run(run())


def test_expired_preview_reports_a_distinct_expiry_reason(tmp_path):
    """The store's conflict details differ per code, so the UI can tell an
    expired preview from a changed request without the server log."""

    async def run():
        async with storage(tmp_path / "expired.sqlite3") as (store, clock, database):
            preview = await store.create_preview(ALICE, SESSION, original(), confirm=allow)
            clock.advance(121)
            with pytest.raises(OperationsError) as error:
                await store.claim(ALICE, SESSION, preview.id, preview.original, confirmed=True, confirm=allow)
            assert error.value.code == "GROUP_SHARING_TIME_CHANGED"
            assert "expired" in error.value.message
            assert await counts(database) == (1, 0, 0)

    asyncio.run(run())


def test_accepted_unshare_releases_fence_and_full_cycle_can_share_again(tmp_path):
    async def run():
        async with storage(tmp_path / "cycle.sqlite3") as (store, _, database):
            _, claim = await claimed(store)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            assert await counts(database) == (0, 2, 1)
            # While the accepted share is outstanding the item is fenced: a
            # share preview is refused at the store gate before any claim.
            with pytest.raises(OperationsError) as error:
                await store.check_shareable(ALICE, ITEM)
            assert error.value.code == "GROUP_SHARING_ITEM_FENCED"
            proposal = original(operation="unshare", before_groups=(GROUP,), recovery_of=claim.id)
            recovery = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            recovered = await store.claim(
                ALICE, SESSION, recovery.id, proposal, confirmed=True, confirm=allow
            )
            recovery_intent = await store.record_intent(recovered, confirm=allow)
            await store.complete(recovery_intent, "accepted")
            # The accepted unshare returns the item to Private and releases the fence.
            assert await counts(database) == (0, 2, 0)
            await store.check_shareable(ALICE, ITEM)
            _, second = await claimed(store)
            assert second.id != claim.id
            assert await counts(database) == (0, 4, 1)

    asyncio.run(run())


def test_stale_fence_from_completed_accepted_unshare_is_released_on_next_share(tmp_path):
    async def run():
        async with storage(tmp_path / "stale.sqlite3") as (store, _, database):
            _, claim = await claimed(store)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            proposal = original(operation="unshare", before_groups=(GROUP,), recovery_of=claim.id)
            recovery = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            recovered = await store.claim(
                ALICE, SESSION, recovery.id, proposal, confirmed=True, confirm=allow
            )
            recovery_intent = await store.record_intent(recovered, confirm=allow)
            await store.complete(recovery_intent, "accepted")
            assert await counts(database) == (0, 2, 0)
            # A database written before the release policy existed: the fence
            # row survived the completed accepted unshare, as on the maintainer's local
            # database for Sample Web Map after the 2026-11-15 cycle.
            async with database.transaction() as session:
                await session.execute(
                    insert(fences).values(portal=PORTAL, item_id=ITEM, action_id=recovered.id)
                )
            assert await counts(database) == (0, 2, 1)
            # The preview gate releases the stale fence; no hand-deleted row
            # and no further unshare is needed to make the item shareable.
            await store.check_shareable(ALICE, ITEM)
            assert await counts(database) == (0, 2, 0)
            # The same stale state is also released by the claim itself, so a
            # share that reaches claim without the preview gate still succeeds.
            async with database.transaction() as session:
                await session.execute(
                    insert(fences).values(portal=PORTAL, item_id=ITEM, action_id=recovered.id)
                )
            _, second = await claimed(store)
            assert second.id != claim.id
            assert await counts(database) == (0, 4, 1)

    asyncio.run(run())


def test_two_stores_compete_once_and_cross_owner_same_item_is_excluded(tmp_path):
    async def run():
        async with storage(tmp_path / "race.sqlite3") as (store, clock, database):
            second = GroupSharingActionStore(database, clock)
            preview = await store.create_preview(ALICE, SESSION, original(), confirm=allow)
            results = await asyncio.gather(
                *(
                    worker.claim(ALICE, SESSION, preview.id, preview.original, confirmed=True, confirm=allow)
                    for worker in (store, second)
                ),
                return_exceptions=True,
            )
            assert sum(not isinstance(value, BaseException) for value in results) == 1
            assert isinstance(
                next(value for value in results if isinstance(value, BaseException)), OperationsError
            )
            assert await counts(database) == (0, 2, 1)

    asyncio.run(run())


def test_preview_cleanup_never_removes_claimed_originals_or_unresolved_fences(tmp_path):
    async def run():
        async with storage(tmp_path / "cleanup.sqlite3") as (store, clock, database):
            _, claim = await claimed(store)
            expired = await store.create_preview(BOB, SESSION, original(item_id="c" * 32), confirm=allow)
            clock.advance(121)
            await store.create_preview(BOB, SESSION, original(item_id="d" * 32), confirm=allow)
            with pytest.raises(OperationsError) as error:
                await store.claim(BOB, SESSION, expired.id, expired.original, confirmed=True, confirm=allow)
            assert error.value.status == 404
            with pytest.raises(OperationsError):
                await store.record_intent(claim, confirm=allow)
            assert (await store.owned(ALICE, claim.id, confirm=allow)).state == "claimed"
            assert await counts(database) == (1, 2, 1)

    asyncio.run(run())


class AfterWrite:
    def __init__(self, database, table_name, statement_type, callback):
        self.database, self.table_name, self.statement_type, self.callback = (
            database,
            table_name,
            statement_type,
            callback,
        )

    @asynccontextmanager
    async def transaction(self):
        async with self.database.transaction() as session:
            yield HeldSession(session, self)


class HeldSession:
    def __init__(self, session, hook):
        self.session, self.hook = session, hook

    def __getattr__(self, name):
        return getattr(self.session, name)

    async def execute(self, statement, *args, **kwargs):
        result = await self.session.execute(statement, *args, **kwargs)
        if isinstance(statement, self.hook.statement_type) and statement.table.name == self.hook.table_name:
            callback, self.hook.callback = self.hook.callback, None
            if callback is not None:
                outcome = callback()
                if asyncio.iscoroutine(outcome):
                    await outcome
        return result


@pytest.mark.parametrize("stage", ["preview", "claim", "intent"])
@pytest.mark.parametrize("failure", ["authority", "expiry", "rewind"])
def test_final_authority_and_time_roll_back_each_storage_transition(tmp_path, stage, failure):
    async def run():
        async with storage(tmp_path / "final.sqlite3") as (store, clock, database):
            active = True

            def confirm():
                if not active:
                    raise OperationsError(401, "SESSION_EXPIRED", "Sign in again.")

            def expire():
                nonlocal active
                if failure == "authority":
                    active = False
                else:
                    clock.advance(121 if failure == "expiry" else -1)

            table_name = previews.name if stage == "preview" else actions.name
            kind = Update if stage == "intent" else Insert
            wrapped = GroupSharingActionStore(AfterWrite(database, table_name, kind, expire), clock)
            proposal = original()
            if stage == "preview":
                with pytest.raises(OperationsError):
                    await wrapped.create_preview(ALICE, SESSION, proposal, confirm=confirm)
                assert await counts(database) == (0, 0, 0)
                return
            preview = await store.create_preview(ALICE, SESSION, proposal, confirm=allow)
            if stage == "claim":
                with pytest.raises(OperationsError):
                    await wrapped.claim(ALICE, SESSION, preview.id, proposal, confirmed=True, confirm=confirm)
                assert await counts(database) == (1, 0, 0)
                return
            claim = await store.claim(ALICE, SESSION, preview.id, proposal, confirmed=True, confirm=allow)
            with pytest.raises(OperationsError):
                await wrapped.record_intent(claim, confirm=confirm)
            assert (await store.owned(ALICE, claim.id, confirm=allow)).state == "claimed"

    asyncio.run(run())


def test_cancelled_claim_is_drained_and_remains_once_only(tmp_path):
    async def run():
        async with storage(tmp_path / "cancel.sqlite3") as (store, clock, database):
            entered, release = asyncio.Event(), asyncio.Event()

            async def hold():
                entered.set()
                await release.wait()

            wrapped = GroupSharingActionStore(AfterWrite(database, actions.name, Insert, hold), clock)
            preview = await store.create_preview(ALICE, SESSION, original(), confirm=allow)
            task = asyncio.create_task(
                wrapped.claim(ALICE, SESSION, preview.id, preview.original, confirmed=True, confirm=allow)
            )
            await entered.wait()
            task.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await counts(database) == (0, 2, 1)
            assert (await store.owned(ALICE, preview.id, confirm=allow)).state == "claimed"
            with pytest.raises(OperationsError):
                await store.claim(ALICE, SESSION, preview.id, preview.original, confirmed=True, confirm=allow)

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    [dict(payload="{}"), dict(original_ref="0" * 64), dict(state="completed"), dict(receipt="accepted")],
    ids=["payload", "original-witness", "state", "receipt"],
)
def test_corrupt_action_is_withheld_and_cannot_become_sendable(tmp_path, change):
    async def run():
        async with storage(tmp_path / "corrupt.sqlite3") as (store, _, database):
            _, claim = await claimed(store)
            async with database.transaction() as session:
                await session.execute(update(actions).where(actions.c.id == claim.id).values(**change))
            with pytest.raises(StorageUnavailable):
                await store.owned(ALICE, claim.id, confirm=allow)
            if "original_ref" in change:
                with pytest.raises(OperationsError) as error:
                    await store.record_intent(claim, confirm=allow)
                assert error.value.code == "GROUP_SHARING_REQUEST_CHANGED"
            else:
                with pytest.raises(StorageUnavailable):
                    await store.record_intent(claim, confirm=allow)
            page = await store.history(ALICE, confirm=allow)
            assert page.records == () and page.limited
            assert await counts(database) == (0, 2, 1)

    asyncio.run(run())


def test_exact_receipt_witness_and_final_read_authority(tmp_path):
    async def run():
        async with storage(tmp_path / "receipt.sqlite3") as (store, _, database):
            _, claim = await claimed(store)
            for wrong in (
                replace(claim, session_ref="0" * 64),
                replace(claim, original_ref="0" * 64),
                replace(claim, actor=BOB),
                replace(claim, claimed_at=claim.claimed_at + timedelta(microseconds=1)),
            ):
                with pytest.raises(OperationsError):
                    await store.record_intent(wrong, confirm=allow)
            intent = await store.record_intent(claim, confirm=allow)
            with pytest.raises(OperationsError):
                await store.complete(
                    replace(intent, intent_at=intent.intent_at + timedelta(microseconds=1)), "accepted"
                )
            calls = 0

            def confirm():
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OperationsError(401, "SESSION_EXPIRED", "Sign in again.")

            with pytest.raises(OperationsError):
                await store.owned(ALICE, claim.id, confirm=confirm)
            assert await counts(database) == (0, 2, 1)

    asyncio.run(run())


def test_downgrade_drops_diagnostics_then_refuses_older_duties(tmp_path):
    """A downgrade drops the 0033 approvals table, the 0032 webhook-secret column and the diagnostics-only 0031 snapshots, then 0030 refuses: the governed
    sharing duties (a claimed preview) must survive, so the revision stops at 0030."""

    async def run():
        async with storage(tmp_path / "downgrade.sqlite3") as (store, _, database):
            await claimed(store)
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="sharing recovery duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0027_notice_archives")
                    )
                tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
                assert all(table.name in tables for table in (actions, previews, fences))
                assert "config_snapshots" not in tables
                assert "group_sharing_approvals" not in tables
                assert (
                    await connection.run_sync(SchemaMigrator.current)
                    == "0030_alert_quiet_hours_notifications"
                )

    asyncio.run(run())


def test_offline_downgrade_refuses_without_requesting_a_bind(monkeypatch):
    module = import_module("migrations.versions.0028_group_sharing_actions")
    monkeypatch.setattr(module.op, "get_context", lambda: SimpleNamespace(as_sql=True))

    def no_bind():
        pytest.fail("Offline downgrade requested a connection.")

    monkeypatch.setattr(module.op, "get_bind", no_bind)
    with pytest.raises(RuntimeError, match="inspected online"):
        module.downgrade()


def test_preview_capacity_is_bounded_and_only_expired_unconsumed_rows_make_room(tmp_path):
    async def run():
        async with storage(tmp_path / "previews.sqlite3") as (store, clock, database):
            opened = [
                await store.create_preview(ALICE, SESSION, original(), confirm=allow) for _ in range(20)
            ]
            with pytest.raises(OperationsError) as error:
                await store.create_preview(ALICE, SESSION, original(), confirm=allow)
            assert error.value.code == "GROUP_SHARING_PREVIEW_CAPACITY"
            async with database.transaction() as session:
                # Count fixture for other owners; not 492 public preview lifecycles.
                await session.execute(
                    insert(previews),
                    [
                        dict(
                            id=f"{number:032x}",
                            portal=PORTAL,
                            actor="bob",
                            actor_key="bob",
                            session_ref=SESSION,
                            created_at=clock.now(),
                            expires_at=clock.now() + timedelta(seconds=120),
                            payload=original().encoded(),
                            original_ref=original().fingerprint,
                        )
                        for number in range(1, 493)
                    ],
                )
            with pytest.raises(OperationsError):
                await store.create_preview(Actor(PORTAL, "third"), SESSION, original(), confirm=allow)
            clock.advance(120)
            await store.create_preview(ALICE, SESSION, original(), confirm=allow)
            assert await counts(database) == (1, 0, 0)
            with pytest.raises(OperationsError) as error:
                await store.claim(ALICE, SESSION, opened[0].id, original(), confirmed=True, confirm=allow)
            assert error.value.status == 404

    asyncio.run(run())


def test_empty_limited_history_can_continue_and_reads_remain_owner_only(tmp_path):
    async def run():
        async with storage(tmp_path / "pages.sqlite3") as (store, clock, database):
            _, claim = await claimed(store)
            clock.advance(1)
            async with database.transaction() as session:
                # Twenty corrupt structural rows occupy actual inspected positions.
                await session.execute(
                    insert(actions),
                    [
                        dict(
                            id=f"{number:032x}",
                            portal=PORTAL,
                            actor="alice",
                            actor_key="alice",
                            item_id=ITEM,
                            group_id=GROUP,
                            created_at=clock.now(),
                            state="claimed",
                            payload="{}",
                        )
                        for number in range(1, 21)
                    ],
                )
            page = await store.history(ALICE, confirm=allow)
            assert page.records == () and page.limited and page.next_start == 20
            second = await store.history(ALICE, start=20, confirm=allow)
            assert [row.id for row in second.records] == [claim.id]
            assert second.next_start is None and not second.limited
            assert (await store.history(BOB, confirm=allow)).records == ()
            for invalid in (-1, 1, True, 200, "20"):
                with pytest.raises(OperationsError) as error:
                    await store.history(ALICE, start=invalid, confirm=allow)
                assert error.value.status == 422

    asyncio.run(run())


@pytest.mark.parametrize(
    "payload",
    [
        '{"operation":"share","operation":"unshare"}',
        '{"operation":"share","operat\\u0069on":"unshare"}',
        '{"unexpected":NaN}',
        "x" * (64 * 1024 + 1),
    ],
    ids=["duplicate-key", "escaped-duplicate-key", "non-json-constant", "oversized"],
)
def test_ambiguous_non_json_and_oversized_originals_are_never_admitted(tmp_path, payload):
    async def run():
        async with storage(tmp_path / "raw.sqlite3") as (store, _, database):
            preview = await store.create_preview(ALICE, SESSION, original(), confirm=allow)
            async with database.transaction() as session:
                await session.execute(
                    update(previews).where(previews.c.id == preview.id).values(payload=payload)
                )
            with pytest.raises(StorageUnavailable):
                await store.claim(ALICE, SESSION, preview.id, original(), confirmed=True, confirm=allow)
            assert await counts(database) == (1, 0, 0)

    asyncio.run(run())


def test_independent_database_instances_cannot_both_claim_one_item(tmp_path):
    async def run():
        path = tmp_path / "workers.sqlite3"
        async with storage(path) as (store, clock, database):
            other_database = Database(DatabaseLocation.sqlite_file(path), migrate_on_start=False, clock=clock)
            assert await other_database.open()
            try:
                other = GroupSharingActionStore(other_database, clock)
                left = await store.create_preview(ALICE, SESSION, original(), confirm=allow)
                right = await other.create_preview(BOB, SESSION, original(group_id="c" * 32), confirm=allow)
                results = await asyncio.gather(
                    store.claim(ALICE, SESSION, left.id, left.original, confirmed=True, confirm=allow),
                    other.claim(BOB, SESSION, right.id, right.original, confirmed=True, confirm=allow),
                    return_exceptions=True,
                )
                assert sum(not isinstance(row, BaseException) for row in results) == 1
                assert (
                    next(row for row in results if isinstance(row, OperationsError)).code
                    == "GROUP_SHARING_ITEM_FENCED"
                )
                assert await counts(database) == (1, 2, 1)
            finally:
                await other_database.close()

    asyncio.run(run())


def test_upgrade_preserves_physical_0027_payloads_indexes_and_foreign_keys_and_preflights_old_duties(
    tmp_path,
):
    class OldSchema(SchemaMigrator):
        @property
        def head(self):
            return "0027_notice_archives"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head if target == "head" else target)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "physical0027.sqlite3")
        old = Database(location, migrator=OldSchema())
        assert await old.open()
        tables = (notice_archives, notice_archive_requests, alert_previews, notice_archive_claims)
        now = ManualClock().now()
        owner = dict(portal=PORTAL, actor="alice", actor_key="alice")
        async with old.transaction() as session:
            await session.execute(
                insert(notice_archives).values(
                    id="1" * 32,
                    **owner,
                    family="job",
                    revision=1,
                    archived_at=now,
                    payload='{"physical0027-archive":true}',
                )
            )
            await session.execute(
                insert(notice_archive_requests).values(
                    id="2" * 32,
                    **owner,
                    family="job",
                    requested_at=now,
                    payload='{"physical0027-request":true}',
                )
            )
            await session.execute(
                insert(alert_previews).values(
                    id="3" * 32,
                    **owner,
                    kind="notice_archive",
                    session_ref=SESSION,
                    created_at=now,
                    expires_at=now + timedelta(seconds=120),
                    witness="4" * 64,
                    payload='{"physical0027-parent":true}',
                )
            )
            await session.execute(
                insert(notice_archive_claims).values(
                    id="3" * 32,
                    **owner,
                    requested_at=now,
                    witness="4" * 64,
                )
            )
            before = [(await session.execute(select(table))).all() for table in tables]
        await old.close()
        upgraded = Database(location)
        assert await upgraded.open()
        try:
            async with upgraded.transaction() as session:
                assert [(await session.execute(select(table))).all() for table in tables] == before
            async with upgraded._engine.begin() as connection:
                indexes = await connection.run_sync(
                    lambda sync: inspect(sync).get_indexes("notice_archive_requests")
                )
                keys = await connection.run_sync(
                    lambda sync: inspect(sync).get_foreign_keys("notice_archive_claims")
                )
                assert any(row["name"] == "ix_notice_archive_requests_owner" for row in indexes)
                assert keys[0]["options"]["ondelete"] == "CASCADE"
                with pytest.raises(RuntimeError, match="notice archive duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0027_notice_archives")
                    )
                names = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
                assert all(table.name in names for table in (actions, previews, fences))
            async with upgraded.transaction() as session:
                assert [(await session.execute(select(table))).all() for table in tables] == before
        finally:
            await upgraded.close()

    asyncio.run(run())
