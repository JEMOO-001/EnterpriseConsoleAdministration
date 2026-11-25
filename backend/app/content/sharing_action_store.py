"""Durable once-only sharing originals, recovery reservations and item fences.

No native transport is installed here. Only the future guarded dispatch service may turn
an intent receipt into one request; elapsed time never authorizes another request.

A fence is released only when its unshare completes accepted: the item is back to
Private, so nothing outstanding remains. A refused or unknown receipt never releases
it. A fence whose owning action is already a completed accepted unshare is stale
(it predates this release policy) and is released on the next share attempt.
A fence whose owning share completed accepted with a verified recheck is released
by the dispatch service at apply time (see GroupSharingActionStore.release_fence):
the share is in a known-good state, so an additive share can follow. The fence
row still anchors recovery: an unshare claim re-creates it when it was released.
A direct unshare with no Console reservation — the share came from Portal —
creates its own action row and fence instead of refusing: the dispatch service
proved the target is still in the item's groups with fresh evidence immediately
before the claim.
"""

import math
import re
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import and_, case, delete, func, insert, or_, select, update

from app.content.sharing_action_models import (
    MAX_ORIGINAL_BYTES,
    SharingActionOriginal,
    SharingClaim,
    SharingIntent,
    SharingStoredHistory,
    SharingStoredRecord,
)
from app.content.sharing_evidence import selected_id, text
from app.core.clock import Clock
from app.inventory.targets import TrustedTarget
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database, StorageUnavailable, shielded
from app.storage.schema import group_sharing_actions as actions
from app.storage.schema import group_sharing_item_fences as fences
from app.storage.schema import group_sharing_previews as previews

PREVIEW_SECONDS = 120
CLAIM_SECONDS = 120
MAX_PREVIEWS_OWNER = 20
MAX_PREVIEWS_GLOBAL = 512
MAX_PRIMARY_OWNER = 100
MAX_PRIMARY_GLOBAL = 1000
PAGE_SIZE = 20
# History pages are 20 rows; the oldest page starts at 180 (10 pages back).
HISTORY_MAX_START = 180
_DIGEST = re.compile(r"[0-9a-f]{64}")


def _owner(table, actor: Actor):
    return and_(table.c.portal == actor.portal, table.c.actor_key == actor.key)


def _actor(actor: Actor) -> None:
    if (
        not isinstance(actor, Actor)
        or TrustedTarget(actor.portal).base_url != actor.portal
        or len(actor.portal) > 512
    ):
        raise ValueError("A canonical verified actor is required.")
    text(actor.username, 128)


def _session(value: str) -> None:
    if type(value) is not str or not _DIGEST.fullmatch(value):
        raise ValueError("A hashed session reference is required.")


# One distinct detail per code: the UI shows the detail verbatim, so a
# shared generic line made an expired preview, a changed request, a missing
# recovery, and a fence indistinguishable without the server log.
_CONFLICT_DETAILS = {
    "GROUP_SHARING_REQUEST_CHANGED": (
        "This sharing request is unavailable or changed. Inspect its saved status."
    ),
    "GROUP_SHARING_TIME_CHANGED": ("This sharing request expired. Read a new preview before applying."),
    "GROUP_SHARING_RECOVERY_UNVERIFIED": (
        "This unshare has no verified recovery: the item is no longer observed "
        "in the shared group, or the share was never recorded by the Console. "
        "Inspect its saved status."
    ),
    "GROUP_SHARING_ITEM_FENCED": (
        "This item is fenced by an earlier sharing action and cannot be changed yet."
    ),
}


def _conflict(code: str = "GROUP_SHARING_REQUEST_CHANGED") -> OperationsError:
    return OperationsError(409, code, _CONFLICT_DETAILS[code])


def _columns(table):
    # Corrupt oversized originals are withheld before transferring their text from SQL.
    return [
        case((func.length(column) <= MAX_ORIGINAL_BYTES, column), else_=None).label("payload")
        if column.name == "payload"
        else column
        for column in table.c
    ]


def _record(row, *, preview: bool = False) -> SharingStoredRecord:
    try:
        original = SharingActionOriginal.decode(row.payload)
        if row.original_ref != original.fingerprint:
            raise ValueError("Changed original.")
        selected_id(row.id)
        _actor(Actor(row.portal, row.actor))
        _session(row.session_ref)
        if row.actor_key != row.actor or row.created_at.tzinfo is None:
            raise ValueError("Invalid owner or time.")
        if row.expires_at - row.created_at != timedelta(seconds=PREVIEW_SECONDS):
            raise ValueError("Invalid preview window.")
        if preview:
            return SharingStoredRecord(row.id, row.id, original, row.created_at, row.expires_at, "preview")
        selected_id(row.preview_id)
        if (
            row.item_id != original.item_id
            or row.group_id != original.group_id
            # A direct unshare original names no parent (recovery_of None), but
            # its claim occupies the reserved recovery row, whose recovery_of
            # is the completed accepted share it recovers.
            or (
                row.recovery_of != original.recovery_of
                and not (original.operation == "unshare" and original.recovery_of is None)
            )
            or row.state not in ("claimed", "intent", "completed")
            or not row.created_at <= row.claimed_at < row.expires_at
        ):
            raise ValueError("Invalid action binding.")
        if row.state == "claimed":
            if any(value is not None for value in (row.intent_at, row.completed_at, row.receipt)):
                raise ValueError("Invalid claim.")
        elif row.intent_at is None or not row.claimed_at <= row.intent_at < row.claimed_at + timedelta(
            seconds=CLAIM_SECONDS
        ):
            raise ValueError("Invalid intent time.")
        if row.state == "intent" and (row.completed_at is not None or row.receipt is not None):
            raise ValueError("Invalid unresolved intent.")
        if row.state == "completed" and (
            row.receipt not in ("accepted", "refused", "unknown")
            or row.completed_at is None
            or row.completed_at < row.intent_at
        ):
            raise ValueError("Invalid receipt time.")
        return SharingStoredRecord(
            row.id,
            row.preview_id,
            original,
            row.created_at,
            row.expires_at,
            row.state,
            row.claimed_at,
            row.intent_at,
            row.completed_at,
            row.receipt,
        )
    except (ValueError, TypeError, AttributeError, ValidationError, OverflowError, RecursionError):
        raise StorageUnavailable() from None


class GroupSharingActionStore:
    def __init__(self, database: Database, clock: Clock | None = None):
        self._database, self._clock = database, clock or Clock()

    def _window(self, began: datetime, mono: float, end: datetime) -> None:
        now, current_mono = self._clock.now(), self._clock.monotonic()
        if (
            not began <= now < end
            or not math.isfinite(mono)
            or not math.isfinite(current_mono)
            or not mono <= current_mono < mono + CLAIM_SECONDS
        ):
            raise _conflict("GROUP_SHARING_TIME_CHANGED")

    async def create_preview(
        self, actor: Actor, session_ref: str, original: SharingActionOriginal, *, confirm: Callable[[], None]
    ) -> SharingStoredRecord:
        _actor(actor)
        _session(session_ref)
        # Revalidate even if an internal caller used model_construct/model_copy.
        original = SharingActionOriginal.decode(original.encoded())
        payload = original.encoded()
        began, mono = self._clock.now(), self._clock.monotonic()
        expires = began + timedelta(seconds=PREVIEW_SECONDS)
        identifier = new_id()
        confirm()

        async def write():
            async with self._database.transaction() as session:
                await lock_admission(session)
                confirm()
                self._window(began, mono, expires)
                await session.execute(delete(previews).where(previews.c.expires_at <= self._clock.now()))
                # One aggregate query instead of one count(*) per cap: the
                # owner count is a conditional sum, the global count is count(*).
                owner_count, global_count = (
                    await session.execute(
                        select(
                            func.coalesce(func.sum(case((_owner(previews, actor), 1), else_=0)), 0),
                            func.count(),
                        ).select_from(previews)
                    )
                ).one()
                for count, limit in (
                    (owner_count, MAX_PREVIEWS_OWNER),
                    (global_count, MAX_PREVIEWS_GLOBAL),
                ):
                    if count >= limit:
                        raise OperationsError(
                            429, "GROUP_SHARING_PREVIEW_CAPACITY", "Too many sharing previews are open."
                        )
                await session.execute(
                    insert(previews).values(
                        id=identifier,
                        portal=actor.portal,
                        actor=actor.username,
                        actor_key=actor.key,
                        session_ref=session_ref,
                        created_at=began,
                        expires_at=expires,
                        original_ref=original.fingerprint,
                        payload=payload,
                    )
                )
                confirm()
                self._window(began, mono, expires)
            return SharingStoredRecord(identifier, identifier, original, began, expires, "preview")

        result = await shielded(write())
        confirm()
        return result

    async def _live_fence(self, session, actor: Actor, item_id: str, *, release: bool = True):
        """Return the fence row blocking a new share, or None if none blocks.

        A fence is stale when its owning action is a completed accepted unshare:
        that unshare returned the item to Private, so no action is outstanding
        and the fence no longer protects anything. The stale row is deleted in
        this same transaction when ``release`` is true. Any other fence — open,
        refused, unknown, or a completed accepted share whose recovery is still
        reserved — stays live.
        """
        fence = (
            await session.execute(
                select(fences).where(
                    fences.c.portal == actor.portal,
                    fences.c.item_id == item_id,
                )
            )
        ).first()
        if fence is None:
            return None
        row = (
            await session.execute(select(*_columns(actions)).where(actions.c.id == fence.action_id))
        ).first()
        if row is not None:
            record = _record(row)
            if (
                record.state == "completed"
                and record.receipt == "accepted"
                and record.original.operation == "unshare"
            ):
                if release:
                    await session.execute(
                        delete(fences).where(
                            fences.c.portal == actor.portal,
                            fences.c.item_id == item_id,
                            fences.c.action_id == fence.action_id,
                        )
                    )
                return None
        return fence

    async def fenced(self, actor: Actor, item_id: str) -> bool:
        """Read-only fence peek for planning: True when a live fence blocks a new share.

        Unlike ``check_shareable`` this never releases a stale fence and never
        raises, so a plan can report the block without changing stored state.
        """
        _actor(actor)
        selected_id(item_id)
        async with self._database.transaction() as session:
            return await self._live_fence(session, actor, item_id, release=False) is not None

    async def release_fence(self, actor: Actor, item_id: str, action_id: str) -> None:
        """Delete the fence for one completed accepted share, after its
        recheck verified. Only the dispatch service calls this, only after an
        accepted receipt with a verified recheck; anything else — in-flight,
        refused, unknown, unverified, or a different action — leaves the
        fence untouched, so the release never widens into a general un-fence.
        The reserved recovery for the share stays claimable: an unshare claim
        re-creates the fence row when it needs one.
        """
        _actor(actor)
        selected_id(item_id)
        selected_id(action_id)

        async def write():
            async with self._database.transaction() as session:
                await lock_admission(session)
                row = (
                    await session.execute(
                        select(*_columns(actions)).where(
                            actions.c.id == action_id,
                            _owner(actions, actor),
                        )
                    )
                ).first()
                if row is None:
                    return
                try:
                    record = _record(row)
                except StorageUnavailable:
                    return
                if (
                    record.state != "completed"
                    or record.receipt != "accepted"
                    or record.original.operation != "share"
                ):
                    return
                await session.execute(
                    delete(fences).where(
                        fences.c.portal == actor.portal,
                        fences.c.item_id == item_id,
                        fences.c.action_id == action_id,
                    )
                )

        await shielded(write())

    async def check_shareable(self, actor: Actor, item_id: str) -> None:
        """Fail fast for a share preview on a fenced item, before any Portal read.

        A stale fence (owning action a completed accepted unshare) is released
        here instead of refused, so an item fenced before the release policy
        existed becomes shareable again through this check alone.
        """
        _actor(actor)
        selected_id(item_id)

        async def write():
            async with self._database.transaction() as session:
                await lock_admission(session)
                if await self._live_fence(session, actor, item_id) is not None:
                    raise OperationsError(
                        409,
                        "GROUP_SHARING_ITEM_FENCED",
                        "This item is fenced by an earlier sharing action and cannot be shared again yet.",
                    )

        await shielded(write())

    async def _check_action_capacity(self, session, actor: Actor, *, rows: int, detail: str) -> None:
        """Refuse a new primary action row once the action table is full.

        One aggregate query for all four counts (primary and physical rows,
        owner-scoped and global) instead of four count(*) queries: each count
        is a conditional sum. The share branch inserts two rows (the action
        and its reserved recovery); a direct unshare inserts one.
        """
        owner_primary, owner_physical, global_primary, global_physical = (
            await session.execute(
                select(
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    and_(
                                        actions.c.recovery_of.is_(None),
                                        _owner(actions, actor),
                                    ),
                                    1,
                                ),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                    func.coalesce(func.sum(case((_owner(actions, actor), 1), else_=0)), 0),
                    func.coalesce(
                        func.sum(case((actions.c.recovery_of.is_(None), 1), else_=0)),
                        0,
                    ),
                    func.count(),
                ).select_from(actions)
            )
        ).one()
        for count, physical, limit in (
            (owner_primary, owner_physical, MAX_PRIMARY_OWNER),
            (global_primary, global_physical, MAX_PRIMARY_GLOBAL),
        ):
            if count >= limit or physical + rows > 2 * limit:
                raise OperationsError(429, "GROUP_SHARING_ACTION_CAPACITY", detail)

    async def _claim_direct_unshare(
        self, session, actor: Actor, identifier: str, expected: SharingActionOriginal, values: dict
    ) -> str:
        """Claim a direct unshare for an item the Console never shared.

        No reserved recovery exists — the share came from Portal, or from
        another Console that never recorded it — so there is no reservation
        to consume. The dispatch service proved the target is still in the
        item's groups with fresh evidence immediately before this claim (see
        GroupSharingDispatchService.apply), so the action row is created
        directly, mirroring the share branch: one primary row, owned by the
        claiming operator, fenced for this claim. An administrator unsharing
        on behalf is therefore not blocked by a reservation owned by someone
        else. A live fence still refuses, and a refused or unknown receipt
        still keeps the fence, exactly as for a reserved unshare.
        """
        await self._check_action_capacity(
            session,
            actor,
            rows=1,
            detail="Sharing action capacity is full; try again after older sharing actions settle.",
        )
        if await self._live_fence(session, actor, expected.item_id) is not None:
            raise _conflict("GROUP_SHARING_ITEM_FENCED")
        await session.execute(
            insert(actions).values(
                id=identifier,
                portal=actor.portal,
                actor=actor.username,
                actor_key=actor.key,
                item_id=expected.item_id,
                group_id=expected.group_id,
                **values,
            )
        )
        await session.execute(
            insert(fences).values(
                portal=actor.portal,
                item_id=expected.item_id,
                action_id=identifier,
            )
        )
        return identifier

    async def _claim_reserved_unshare(
        self, session, actor: Actor, expected: SharingActionOriginal, values: dict, at, fence, parent_row
    ) -> str:
        """Consume the reserved recovery of a completed accepted Console share.

        The parent must be that completed accepted share for this exact item,
        group, and subject; the reservation must be pristine and owned by the
        claiming operator. The fence is re-created when it was released after
        the parent share, then moved to this claim.
        """
        if parent_row is None:
            raise not_found()
        parent = _record(parent_row)
        if (
            parent.original.operation != "share"
            or parent.receipt != "accepted"
            or parent.state != "completed"
            or parent.completed_at > at
            or parent.original.item_id != expected.item_id
            or parent.original.group_id != expected.group_id
            or parent.original.subject != expected.subject
        ):
            raise _conflict("GROUP_SHARING_RECOVERY_UNVERIFIED")
        if fence is None:
            # The fence was released after the parent share completed
            # accepted with a verified recheck. The in-flight unshare still
            # needs its anchor, so re-create the fence pointing at the
            # parent; the update below then moves it to this claim.
            await session.execute(
                insert(fences).values(
                    portal=actor.portal,
                    item_id=expected.item_id,
                    action_id=parent.id,
                )
            )
        elif fence.action_id != parent.id:
            raise _conflict("GROUP_SHARING_RECOVERY_UNVERIFIED")
        reserved = (
            await session.execute(
                select(actions).where(
                    actions.c.recovery_of == parent.id,
                    actions.c.state == "reserved",
                    _owner(actions, actor),
                )
            )
        ).first()
        if (
            reserved is None
            or reserved.actor != actor.username
            or reserved.item_id != expected.item_id
            or reserved.group_id != expected.group_id
            or any(
                getattr(reserved, name) is not None
                for name in (
                    "preview_id",
                    "session_ref",
                    "expires_at",
                    "original_ref",
                    "payload",
                    "claimed_at",
                    "intent_at",
                    "completed_at",
                    "receipt",
                )
            )
        ):
            raise _conflict()
        selected_id(reserved.id)
        action_id = reserved.id
        await session.execute(
            update(actions).where(actions.c.id == action_id, actions.c.state == "reserved").values(**values)
        )
        await session.execute(
            update(fences)
            .where(
                fences.c.portal == actor.portal,
                fences.c.item_id == expected.item_id,
                fences.c.action_id == parent.id,
            )
            .values(action_id=action_id)
        )
        return action_id

    async def claim(
        self,
        actor: Actor,
        session_ref: str,
        identifier: str,
        expected: SharingActionOriginal,
        *,
        confirmed: bool,
        confirm: Callable[[], None],
    ) -> SharingClaim:
        _actor(actor)
        _session(session_ref)
        selected_id(identifier)
        if confirmed is not True:
            raise OperationsError(422, "CONFIRMATION_REQUIRED", "Explicit sharing confirmation is required.")
        expected = SharingActionOriginal.decode(expected.encoded())
        confirm()

        async def write():
            async with self._database.transaction() as session:
                await lock_admission(session)
                confirm()
                row = (
                    await session.execute(
                        select(*_columns(previews)).where(
                            previews.c.id == identifier,
                            _owner(previews, actor),
                            previews.c.session_ref == session_ref,
                        )
                    )
                ).first()
                if row is None:
                    raise not_found()
                record = _record(row, preview=True)
                at, mono = self._clock.now(), self._clock.monotonic()
                self._window(record.created_at, mono, record.expires_at)
                if record.original != expected:
                    raise _conflict()
                fence = (
                    await session.execute(
                        select(fences).where(
                            fences.c.portal == actor.portal,
                            fences.c.item_id == expected.item_id,
                        )
                    )
                ).first()
                values = dict(
                    preview_id=identifier,
                    session_ref=session_ref,
                    created_at=record.created_at,
                    expires_at=record.expires_at,
                    original_ref=expected.fingerprint,
                    payload=expected.encoded(),
                    state="claimed",
                    claimed_at=at,
                )
                if expected.operation == "share":
                    # A stale fence (owning action a completed accepted unshare)
                    # is released here, so an item fenced before the release
                    # policy existed can be shared again through the claim alone.
                    if await self._live_fence(session, actor, expected.item_id) is not None:
                        raise _conflict("GROUP_SHARING_ITEM_FENCED")
                    await self._check_action_capacity(
                        session,
                        actor,
                        rows=2,
                        detail=("Sharing action capacity is full; reserved recovery remains available."),
                    )
                    action_id = identifier
                    owned = dict(
                        portal=actor.portal,
                        actor=actor.username,
                        actor_key=actor.key,
                        item_id=expected.item_id,
                        group_id=expected.group_id,
                    )
                    await session.execute(insert(actions).values(id=action_id, **owned, **values))
                    await session.execute(
                        insert(actions).values(
                            id=new_id(),
                            **owned,
                            recovery_of=action_id,
                            state="reserved",
                            created_at=at,
                        )
                    )
                    await session.execute(
                        insert(fences).values(
                            portal=actor.portal,
                            item_id=expected.item_id,
                            action_id=action_id,
                        )
                    )
                else:
                    if expected.recovery_of is None:
                        # Direct unshare preview: no parent is named, so resolve
                        # the reserved recovery for this exact item and group.
                        direct_reserved = (
                            await session.execute(
                                select(actions).where(
                                    actions.c.recovery_of.is_not(None),
                                    actions.c.state == "reserved",
                                    actions.c.item_id == expected.item_id,
                                    actions.c.group_id == expected.group_id,
                                    _owner(actions, actor),
                                )
                            )
                        ).first()
                        if direct_reserved is None:
                            action_id = await self._claim_direct_unshare(
                                session, actor, identifier, expected, values
                            )
                        else:
                            parent_row = (
                                await session.execute(
                                    select(*_columns(actions)).where(
                                        actions.c.id == direct_reserved.recovery_of,
                                        _owner(actions, actor),
                                    )
                                )
                            ).first()
                            action_id = await self._claim_reserved_unshare(
                                session, actor, expected, values, at, fence, parent_row
                            )
                    else:
                        parent_row = (
                            await session.execute(
                                select(*_columns(actions)).where(
                                    actions.c.id == expected.recovery_of,
                                    _owner(actions, actor),
                                )
                            )
                        ).first()
                        action_id = await self._claim_reserved_unshare(
                            session, actor, expected, values, at, fence, parent_row
                        )
                await session.execute(delete(previews).where(previews.c.id == identifier))
                confirm()
                self._window(at, mono, record.expires_at)
            return SharingClaim(action_id, identifier, actor, session_ref, expected.fingerprint, at, mono)

        result = await shielded(write())
        confirm()
        return result

    async def history(
        self, actor: Actor, *, start: int = 0, confirm: Callable[[], None]
    ) -> SharingStoredHistory:
        _actor(actor)
        if type(start) is not int or not 0 <= start <= HISTORY_MAX_START or start % PAGE_SIZE:
            raise OperationsError(422, "INVALID_PAGE", "Choose an explicit sharing-history page.")
        confirm()
        async with self._database.transaction() as session:
            rows = (
                await session.execute(
                    select(*_columns(actions))
                    .where(
                        _owner(actions, actor),
                        actions.c.state != "reserved",
                    )
                    .order_by(actions.c.created_at.desc(), actions.c.id.desc())
                    .offset(start)
                    .limit(PAGE_SIZE + 1)
                )
            ).all()
            result, limited = [], False
            for row in rows[:PAGE_SIZE]:
                try:
                    result.append(_record(row))
                except StorageUnavailable:
                    limited = True
        confirm()
        more = len(rows) > PAGE_SIZE
        capped = more and start == HISTORY_MAX_START
        return SharingStoredHistory(
            tuple(result), start + PAGE_SIZE if more and not capped else None, limited or capped
        )

    def _claim_match(self, receipt: SharingClaim):
        return and_(
            actions.c.id == receipt.id,
            actions.c.preview_id == receipt.preview_id,
            _owner(actions, receipt.actor),
            actions.c.session_ref == receipt.session_ref,
            actions.c.original_ref == receipt.original_ref,
            actions.c.claimed_at == receipt.claimed_at,
        )

    async def record_intent(self, receipt: SharingClaim, *, confirm: Callable[[], None]) -> SharingIntent:
        if type(receipt) is not SharingClaim:
            raise not_found()
        confirm()
        end = receipt.claimed_at + timedelta(seconds=CLAIM_SECONDS)

        async def write():
            async with self._database.transaction() as session:
                await lock_admission(session)
                confirm()
                self._window(receipt.claimed_at, receipt.claim_mono, end)
                row = (
                    await session.execute(select(*_columns(actions)).where(self._claim_match(receipt)))
                ).first()
                if row is None or _record(row).state != "claimed":
                    raise _conflict()
                fence = await session.scalar(
                    select(fences.c.action_id).where(
                        fences.c.portal == receipt.actor.portal,
                        fences.c.item_id == row.item_id,
                    )
                )
                if fence != receipt.id:
                    raise _conflict()
                at = self._clock.now()
                changed = await session.execute(
                    update(actions)
                    .where(
                        self._claim_match(receipt),
                        actions.c.state == "claimed",
                    )
                    .values(state="intent", intent_at=at)
                )
                if changed.rowcount != 1:
                    raise _conflict()
                confirm()
                self._window(at, receipt.claim_mono, end)
            return SharingIntent(receipt, at)

        return await shielded(write())

    async def complete(self, intent: SharingIntent, receipt: str) -> None:
        """Private receipt admission after dispatch, independent of browser authority.

        No current sharing observation, health verdict or cause is inferred.
        Uncertain completion can only be saved as Unknown, never upgraded by a later guess.
        A completed accepted unshare releases the item fence in this same
        transaction: the item is back to Private, so the exclusion it enforced
        is over and the item can be shared again. A refused or unknown receipt
        never releases a fence, and an accepted share keeps its fence so its
        reserved recovery remains claimable.
        """
        if type(intent) is not SharingIntent or receipt not in ("accepted", "refused", "unknown"):
            raise ValueError("A valid private receipt admission is required.")

        async def write():
            async with self._database.transaction() as session:
                await lock_admission(session)
                at = self._clock.now()
                if at < intent.intent_at:
                    raise _conflict("GROUP_SHARING_TIME_CHANGED")
                row = (
                    await session.execute(select(*_columns(actions)).where(self._claim_match(intent.claim)))
                ).first()
                if row is None or _record(row).state != "intent" or row.intent_at != intent.intent_at:
                    raise _conflict()
                changed = await session.execute(
                    update(actions)
                    .where(
                        self._claim_match(intent.claim),
                        actions.c.state == "intent",
                        actions.c.intent_at == intent.intent_at,
                    )
                    .values(state="completed", completed_at=at, receipt=receipt)
                )
                if changed.rowcount != 1:
                    raise StorageUnavailable()
                if receipt == "accepted" and _record(row).original.operation == "unshare":
                    await session.execute(
                        delete(fences).where(
                            fences.c.portal == intent.claim.actor.portal,
                            fences.c.item_id == row.item_id,
                            fences.c.action_id == intent.claim.id,
                        )
                    )
                if self._clock.now() < at:
                    raise _conflict("GROUP_SHARING_TIME_CHANGED")

        await shielded(write())

    async def owned(
        self, actor: Actor, identifier: str, *, confirm: Callable[[], None]
    ) -> SharingStoredRecord:
        _actor(actor)
        selected_id(identifier)
        confirm()
        async with self._database.transaction() as session:
            row = (
                await session.execute(
                    select(*_columns(actions)).where(
                        or_(actions.c.id == identifier, actions.c.preview_id == identifier),
                        actions.c.state != "reserved",
                        _owner(actions, actor),
                    )
                )
            ).first()
            preview = row is None
            if preview:
                row = (
                    await session.execute(
                        select(*_columns(previews)).where(
                            previews.c.id == identifier,
                            _owner(previews, actor),
                        )
                    )
                ).first()
            if row is None:
                raise not_found()
            result = _record(row, preview=preview)
        confirm()
        return result
