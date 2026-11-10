"""Durable Data Store validation lifecycle: preview, single claim, dispatch intent, settlement.

Every transition is a compare-and-set on exact owner, session, digests, state and version. An
intent row is committed before any native byte may leave; its time is intent time, not proof
of sending. A stale claim is fenced irreversibly (abandoned or deleted) by the next claim on the
same physical endpoint or by retention, after which its claimant can never record intent. Until
that fence, a stale claim is reported as unresolved, never as "never sent". Releasing the
bounded Console exclusion establishes nothing about remote completion.
"""

import re
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.inventory.data_validation_models import (
    ClaimReceipt,
    DataValidationHistory,
    DataValidationRecord,
    DataValidationStatus,
    IntentReceipt,
    Settlement,
    ValidationFacts,
    facts_consistent,
)
from app.inventory.targets import TrustedTarget
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor
from app.storage.database import Database, StorageUnavailable, shielded
from app.storage.schema import data_validation_actions as actions

PREVIEW_SECONDS = 120
CLAIM_SECONDS = 120
# Intent rows stop excluding their endpoint after this Console observation bound. The final
# send fence closes 15s after admission, so no send can start later than that.
OBSERVE_SECONDS = 120
SPACING_SECONDS = 60
MAX_PREVIEWS_PER_ACTOR = 20
MAX_PREVIEWS = 512
MAX_ACTIONS_PER_ACTOR = 200
MAX_ACTIONS = 10_000
MAX_FACTS_BYTES = 512
HISTORY = 20
TERMINAL = ("abandoned", "settled")


def _owner(actor: Actor):
    return and_(actions.c.portal == actor.portal, actions.c.actor_key == actor.key)


def _require(condition: bool) -> None:
    if not condition:
        raise StorageUnavailable()


def session_ref(value: object) -> str:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise OperationsError(
            422, "DATA_VALIDATION_SESSION_CONTEXT_INVALID", "Original backend session context is required."
        )
    return value


def action_id(value: object) -> str:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{32}", value) is None:
        raise not_found()
    return value


def _validated(record: DataValidationRecord) -> DataValidationRecord:
    """Exact stored invariants; any violation is withheld as corrupt storage, never repaired."""
    r = record
    stages = (r.claimed_at, r.claim_until, r.intent_at, r.settled_at)
    outcome = (r.outcome, r.send_fence, r.unknown_reason, r.native_code, r.http_status, r.duration_ms)
    _require(r.captured_at <= r.created_at <= r.updated_at)
    _require(r.expires_at == r.created_at + timedelta(seconds=PREVIEW_SECONDS))
    _require((r.operation == "machine") == (r.selector is not None) == (r.kind is not None))
    _require(r.selector is not None or r.selector_label is None)
    _require((r.abandon_reason is not None) == (r.state == "abandoned"))
    if r.state == "preview":
        _require(r.version == 0 and r.updated_at == r.created_at and r.apply_trace is None)
        _require(all(value is None for value in stages) and all(value is None for value in outcome))
        _require(r.facts is None and r.observed_at is None)
        return r
    _require(r.claimed_at is not None and r.created_at <= r.claimed_at < r.expires_at)
    _require(r.claim_until == r.claimed_at + timedelta(seconds=CLAIM_SECONDS))
    if r.state == "claimed":
        _require(r.version == 1 and r.updated_at == r.claimed_at)
        _require(r.intent_at is None and r.settled_at is None and all(value is None for value in outcome))
        _require(r.facts is None and r.observed_at is None)
    elif r.state == "abandoned":
        _require(r.version == 2 and r.intent_at is None and r.settled_at == r.updated_at >= r.claimed_at)
        _require(all(value is None for value in outcome) and r.facts is None and r.observed_at is None)
    elif r.state == "intent_recorded":
        _require(r.version == 2 and r.intent_at is not None and r.updated_at == r.intent_at)
        _require(r.claimed_at <= r.intent_at < r.claim_until)
        _require(r.settled_at is None and all(value is None for value in outcome) and r.facts is None)
        _require(r.observed_at is None)
    else:
        _require(r.version == 3 and r.intent_at is not None and r.claimed_at <= r.intent_at < r.claim_until)
        _require(r.settled_at is not None and r.intent_at <= r.settled_at == r.updated_at)
        try:
            Settlement(
                outcome=r.outcome,
                send_fence=r.send_fence,
                unknown_reason=r.unknown_reason,
                native_code=r.native_code,
                http_status=r.http_status,
                duration_ms=r.duration_ms,
                facts=r.facts,
                observed_at=r.observed_at,
            )
        except (ValidationError, TypeError):
            raise StorageUnavailable() from None
        _require(r.observed_at is None or r.intent_at <= r.observed_at <= r.settled_at)
        _require(r.facts is None or facts_consistent(r.operation, r.kind, r.facts))
    return r


def _record(row) -> DataValidationRecord:
    try:
        facts = None
        if row.facts is not None:
            _require(len(row.facts.encode("utf-8")) <= MAX_FACTS_BYTES)
            facts = ValidationFacts.model_validate_json(row.facts)
        _require(row.actor_key == row.actor)
        record = DataValidationRecord(
            id=row.id,
            portal=row.portal,
            username=row.actor,
            session_ref=row.session_ref,
            operation=row.operation,
            source=row.source,
            selector=row.selector,
            kind=row.kind,
            source_label=row.source_label,
            selector_label=row.selector_label,
            physical_ref=row.physical_ref,
            admission_ref=row.admission_ref,
            preview_trace=row.preview_trace,
            apply_trace=row.apply_trace,
            captured_at=row.captured_at,
            created_at=row.created_at,
            expires_at=row.expires_at,
            updated_at=row.updated_at,
            claimed_at=row.claimed_at,
            claim_until=row.claim_until,
            intent_at=row.intent_at,
            settled_at=row.settled_at,
            observed_at=row.observed_at,
            state=row.state,
            version=row.version,
            abandon_reason=row.abandon_reason,
            send_fence=row.send_fence,
            outcome=row.outcome,
            unknown_reason=row.unknown_reason,
            native_code=row.native_code,
            http_status=row.http_status,
            duration_ms=row.duration_ms,
            facts=facts,
        )
    except (ValidationError, ValueError, TypeError, AttributeError):
        raise StorageUnavailable() from None
    return _validated(record)


def progress(record: DataValidationRecord, now: datetime) -> str:
    """Read-only presentation of stored facts; never a settlement."""
    if record.state == "preview":
        return "awaiting_apply" if now < record.expires_at else "preview_expired"
    if record.state == "claimed":
        return "claim_pending" if now < record.claim_until else "claim_unresolved"
    if record.state == "abandoned":
        return "no_intent_recorded"
    if record.state == "intent_recorded":
        return (
            "observing"
            if now < record.intent_at + timedelta(seconds=OBSERVE_SECONDS)
            else "outcome_not_established"
        )
    return "settled"


def public(record: DataValidationRecord, now: datetime) -> DataValidationStatus:
    return DataValidationStatus(
        id=record.id,
        operation=record.operation,
        source=record.source,
        selector=record.selector,
        kind=record.kind,
        source_label=record.source_label,
        selector_label=record.selector_label,
        state=record.state,
        progress=progress(record, now),
        created_at=record.created_at,
        expires_at=record.expires_at,
        claimed_at=record.claimed_at,
        intent_at=record.intent_at,
        settled_at=record.settled_at,
        observed_at=record.observed_at,
        abandon_reason=record.abandon_reason,
        send_fence=record.send_fence,
        outcome=record.outcome,
        unknown_reason=record.unknown_reason,
        native_code=record.native_code,
        http_status=record.http_status,
        duration_ms=record.duration_ms,
        facts=record.facts,
        preview_trace=record.preview_trace,
        apply_trace=record.apply_trace,
    )


class DataValidationStore:
    """Short owned storage units. confirm repeats the caller's admission around SQL waits."""

    def __init__(self, database: Database, clock: Clock | None = None, *, retention_days: int = 30):
        self._database, self._clock = database, clock or Clock()
        self._retention = timedelta(days=retention_days)

    async def _owned(
        self, session: AsyncSession, actor: Actor, identifier: str
    ) -> DataValidationRecord | None:
        row = (
            await session.execute(select(actions).where(actions.c.id == identifier, _owner(actor)))
        ).first()
        return _record(row) if row is not None else None

    async def create_preview(
        self, record: DataValidationRecord, *, confirm: Callable[[], None]
    ) -> DataValidationRecord:
        confirm()
        actor = Actor(record.portal, record.username)

        async def write() -> DataValidationRecord:
            async with self._database.transaction() as session:
                await lock_admission(session)
                confirm()
                at = self._clock.now()
                if record.expires_at <= at or at < record.created_at:
                    raise OperationsError(
                        409, "DATA_VALIDATION_PREVIEW_EXPIRED", "Read a new Data Store validation preview."
                    )
                await session.execute(
                    delete(actions).where(actions.c.state == "preview", actions.c.expires_at <= at)
                )
                for predicate, limit in ((_owner(actor), MAX_PREVIEWS_PER_ACTOR), (True, MAX_PREVIEWS)):
                    count = await session.scalar(
                        select(func.count())
                        .select_from(actions)
                        .where(actions.c.state == "preview", predicate)
                    )
                    if count >= limit:
                        raise OperationsError(
                            429,
                            "DATA_VALIDATION_PREVIEW_LIMIT",
                            "Too many Data Store validation previews are open. Wait for one to expire.",
                        )
                await session.execute(insert(actions).values(**_row(_validated(record))))
                confirm()
            return record

        result = await shielded(write())
        confirm()
        return result

    async def owned(
        self, actor: Actor, identifier: str, *, confirm: Callable[[], None]
    ) -> DataValidationRecord:
        confirm()
        identifier = action_id(identifier)
        async with self._database.transaction() as session:
            record = await self._owned(session, actor, identifier)
            confirm()
        if record is None:
            raise not_found()
        return record

    async def claim(
        self,
        actor: Actor,
        identifier: str,
        reference: str,
        apply_trace: str | None,
        *,
        confirm: Callable[[], None],
        receipts: list[ClaimReceipt] | None = None,
    ) -> tuple[DataValidationRecord, ClaimReceipt]:
        """Consume a preview once, fence stale claims and enforce one bounded native run per endpoint.

        The private receipt is appended before commit, so a caller interrupted after the commit
        can still settle the claim; a receipt for an uncommitted claim matches no row.
        """
        receipts = [] if receipts is None else receipts
        confirm()
        identifier, reference = action_id(identifier), session_ref(reference)

        async def write() -> tuple[DataValidationRecord, ClaimReceipt]:
            async with self._database.transaction() as session:
                await lock_admission(session)
                record = await self._owned(session, actor, identifier)
                if record is None or record.session_ref != reference:
                    raise not_found()
                if record.state != "preview":
                    raise OperationsError(
                        409,
                        "DATA_VALIDATION_PREVIEW_USED",
                        "This Data Store validation preview was already used.",
                    )
                confirm()
                at = self._clock.now()
                if at < record.updated_at:
                    raise OperationsError(
                        409, "DATA_VALIDATION_CLOCK_CHANGED", "The server clock changed. Read a new preview."
                    )
                if record.expires_at <= at:
                    raise OperationsError(
                        409, "DATA_VALIDATION_PREVIEW_EXPIRED", "Read a new Data Store validation preview."
                    )
                same = actions.c.physical_ref == record.physical_ref
                # Irreversible fence: a stale claimant can never record intent afterwards.
                await session.execute(
                    update(actions)
                    .where(same, actions.c.state == "claimed", actions.c.claim_until <= at)
                    .values(
                        state="abandoned",
                        version=2,
                        abandon_reason="stale_claim",
                        settled_at=at,
                        updated_at=at,
                    )
                )
                active = await session.scalar(
                    select(func.count())
                    .select_from(actions)
                    .where(
                        same,
                        or_(
                            actions.c.state == "claimed",
                            and_(
                                actions.c.state == "intent_recorded",
                                actions.c.intent_at > at - timedelta(seconds=OBSERVE_SECONDS),
                            ),
                        ),
                    )
                )
                if active:
                    raise OperationsError(
                        409,
                        "DATA_VALIDATION_TARGET_BUSY",
                        "Another Data Store validation on this Server is in progress. Read its saved status.",
                    )
                latest = await session.scalar(select(func.max(actions.c.intent_at)).where(same))
                if latest is not None and at < latest + timedelta(seconds=SPACING_SECONDS):
                    raise OperationsError(
                        409,
                        "DATA_VALIDATION_TARGET_RECENT",
                        "This Server was asked to validate less than a minute ago. Wait before another run.",
                    )
                await self._make_room(session, actor)
                # Current session, grant and configuration immediately before reservation, and
                # one wall/monotonic claim witness taken together after every SQL wait.
                confirm()
                claimed_at, claim_mono = self._clock.now(), self._clock.monotonic()
                if claimed_at < at or record.expires_at <= claimed_at:
                    raise OperationsError(
                        409, "DATA_VALIDATION_CLOCK_CHANGED", "The server clock changed. Read a new preview."
                    )
                changed = await session.execute(
                    update(actions)
                    .where(
                        actions.c.id == record.id,
                        _owner(actor),
                        actions.c.session_ref == reference,
                        actions.c.state == "preview",
                        actions.c.version == 0,
                    )
                    .values(
                        state="claimed",
                        version=1,
                        claimed_at=claimed_at,
                        claim_until=claimed_at + timedelta(seconds=CLAIM_SECONDS),
                        updated_at=claimed_at,
                        apply_trace=apply_trace,
                    )
                )
                if changed.rowcount != 1:
                    raise OperationsError(
                        409,
                        "DATA_VALIDATION_PREVIEW_USED",
                        "This Data Store validation preview was already used.",
                    )
                receipt = ClaimReceipt(
                    action_id=record.id,
                    portal=record.portal,
                    username=record.username,
                    session_ref=record.session_ref,
                    physical_ref=record.physical_ref,
                    admission_ref=record.admission_ref,
                    claimed_at=claimed_at,
                    claim_mono=claim_mono,
                )
                receipts.append(receipt)
                claimed = await self._owned(session, actor, record.id)
                _require(claimed is not None and claimed.state == "claimed")
                # After the last awaited SQL, immediately before commit: current authority and the
                # claim's own wall/monotonic window. A blocked update cannot extend consent.
                confirm()
                self._claim_current(receipt)
                at = self._clock.now()
                if not claimed_at <= at < record.expires_at:
                    raise OperationsError(
                        409, "DATA_VALIDATION_PREVIEW_EXPIRED", "Read a new Data Store validation preview."
                    )
            return claimed, receipt

        return await shielded(write())

    async def _make_room(self, session: AsyncSession, actor: Actor) -> None:
        """Bounded history: only the actor's oldest terminal rows are removed; unresolved work never."""
        used = await session.scalar(
            select(func.count()).select_from(actions).where(_owner(actor), actions.c.state != "preview")
        )
        if used >= MAX_ACTIONS_PER_ACTOR:
            oldest = (
                (
                    await session.execute(
                        select(actions.c.id)
                        .where(_owner(actor), actions.c.state.in_(TERMINAL))
                        .order_by(actions.c.created_at, actions.c.id)
                        .limit(used - MAX_ACTIONS_PER_ACTOR + 1)
                    )
                )
                .scalars()
                .all()
            )
            if len(oldest) != used - MAX_ACTIONS_PER_ACTOR + 1:
                raise OperationsError(
                    429,
                    "DATA_VALIDATION_ACTION_LIMIT",
                    "Too many unresolved Data Store validations are retained. Read their saved status.",
                )
            await session.execute(delete(actions).where(actions.c.id.in_(oldest)))
        total = await session.scalar(
            select(func.count()).select_from(actions).where(actions.c.state != "preview")
        )
        if total >= MAX_ACTIONS:
            raise OperationsError(
                429, "DATA_VALIDATION_ACTION_LIMIT", "Data Store validation storage is full. Try again later."
            )

    def _receipt_match(self, receipt: ClaimReceipt | IntentReceipt):
        return and_(
            actions.c.id == receipt.action_id,
            actions.c.portal == receipt.portal,
            actions.c.actor_key == receipt.username,
            actions.c.session_ref == receipt.session_ref,
            actions.c.physical_ref == receipt.physical_ref,
            actions.c.admission_ref == receipt.admission_ref,
        )

    async def abandon(self, receipt: ClaimReceipt, reason: str) -> None:
        """Private settlement of a claim that recorded no intent; no browser authority needed."""
        if not isinstance(receipt, ClaimReceipt):
            raise not_found()

        async def write() -> None:
            async with self._database.transaction() as session:
                await lock_admission(session)
                at = self._clock.now()
                if at < receipt.claimed_at:
                    # No fabricated time: the claim stays unresolved until a later honest fence.
                    raise OperationsError(
                        409, "DATA_VALIDATION_CLOCK_CHANGED", "The server clock changed; the claim remains."
                    )
                changed = await session.execute(
                    update(actions)
                    .where(
                        self._receipt_match(receipt),
                        actions.c.state == "claimed",
                        actions.c.version == 1,
                        actions.c.claimed_at == receipt.claimed_at,
                    )
                    .values(state="abandoned", version=2, abandon_reason=reason, settled_at=at, updated_at=at)
                )
                if changed.rowcount != 1:
                    raise OperationsError(
                        409, "DATA_VALIDATION_CLAIM_LOST", "This Data Store validation claim changed."
                    )

        await shielded(write())

    def _claim_current(self, receipt: ClaimReceipt) -> None:
        elapsed = self._clock.monotonic() - receipt.claim_mono
        if not 0 <= elapsed < CLAIM_SECONDS:
            raise OperationsError(
                409, "DATA_VALIDATION_CLAIM_LOST", "This Data Store validation claim expired."
            )

    async def record_intent(
        self,
        receipt: ClaimReceipt,
        *,
        confirm: Callable[[], None],
        intents: list[IntentReceipt] | None = None,
    ) -> IntentReceipt:
        """Commit dispatch intent. Nothing may be sent unless this unit completes.

        Authority and the claim's local monotonic lifetime are checked again after every blocking
        wait, immediately before the irreversible update. The receipt is appended before commit.
        """
        if not isinstance(receipt, ClaimReceipt):
            raise not_found()
        intents = [] if intents is None else intents
        confirm()
        self._claim_current(receipt)

        async def write() -> IntentReceipt:
            async with self._database.transaction() as session:
                await lock_admission(session)
                confirm()
                self._claim_current(receipt)
                at = self._clock.now()
                changed = await session.execute(
                    update(actions)
                    .where(
                        self._receipt_match(receipt),
                        actions.c.state == "claimed",
                        actions.c.version == 1,
                        actions.c.claimed_at == receipt.claimed_at,
                        actions.c.claimed_at <= at,
                        actions.c.claim_until > at,
                    )
                    .values(state="intent_recorded", version=2, intent_at=at, updated_at=at)
                )
                if changed.rowcount != 1:
                    raise OperationsError(
                        409,
                        "DATA_VALIDATION_CLAIM_LOST",
                        "This Data Store validation claim expired or changed.",
                    )
                intent = IntentReceipt(
                    action_id=receipt.action_id,
                    portal=receipt.portal,
                    username=receipt.username,
                    session_ref=receipt.session_ref,
                    physical_ref=receipt.physical_ref,
                    admission_ref=receipt.admission_ref,
                    intent_at=at,
                )
                intents.append(intent)
                # After the awaited update, immediately before commit: authority and the claim's
                # wall/monotonic lifetime again, so a delayed update cannot outlive the claim.
                confirm()
                self._claim_current(receipt)
                if not at <= self._clock.now() < receipt.claimed_at + timedelta(seconds=CLAIM_SECONDS):
                    raise OperationsError(
                        409, "DATA_VALIDATION_CLAIM_LOST", "This Data Store validation claim expired."
                    )
            return intent

        return await shielded(write())

    async def settle(self, receipt: IntentReceipt, settlement: Settlement) -> None:
        """Private outcome after intent, even when browser authority has ended."""
        if not isinstance(receipt, IntentReceipt) or not isinstance(settlement, Settlement):
            raise not_found()
        facts = settlement.facts.model_dump_json() if settlement.facts is not None else None
        _require(facts is None or len(facts.encode("utf-8")) <= MAX_FACTS_BYTES)

        async def write() -> None:
            async with self._database.transaction() as session:
                await lock_admission(session)
                at = self._clock.now()
                observed = settlement.observed_at
                if at < receipt.intent_at or (
                    observed is not None and not receipt.intent_at <= observed <= at
                ):
                    # Never fabricate an ordering; the intent stays visibly unresolved.
                    raise OperationsError(
                        409,
                        "DATA_VALIDATION_CLOCK_CHANGED",
                        "The server clock changed; the outcome is unsaved.",
                    )
                changed = await session.execute(
                    update(actions)
                    .where(
                        self._receipt_match(receipt),
                        actions.c.state == "intent_recorded",
                        actions.c.version == 2,
                        actions.c.intent_at == receipt.intent_at,
                    )
                    .values(
                        state="settled",
                        version=3,
                        settled_at=at,
                        updated_at=at,
                        observed_at=observed,
                        outcome=settlement.outcome,
                        send_fence=settlement.send_fence,
                        unknown_reason=settlement.unknown_reason,
                        native_code=settlement.native_code,
                        http_status=settlement.http_status,
                        duration_ms=settlement.duration_ms,
                        facts=facts,
                    )
                )
                if changed.rowcount != 1:
                    raise StorageUnavailable()

        await shielded(write())

    async def status(
        self, actor: Actor, identifier: str, *, confirm: Callable[[], None]
    ) -> DataValidationStatus:
        record = await self.owned(actor, identifier, confirm=confirm)
        return public(record, self._clock.now())

    async def history(self, actor: Actor, *, confirm: Callable[[], None]) -> DataValidationHistory:
        confirm()
        async with self._database.transaction() as session:
            rows = (
                await session.execute(
                    select(actions)
                    .where(_owner(actor))
                    .order_by(actions.c.created_at.desc(), actions.c.id.desc())
                    .limit(HISTORY)
                )
            ).all()
            records = [_record(row) for row in rows]
            confirm()
        now = self._clock.now()
        return DataValidationHistory(actions=[public(record, now) for record in records])

    async def prune(self, session: AsyncSession, portal: str, now: datetime) -> None:
        """Explicit retention: deletion is also an irreversible fence for any stale claimant.

        Rows are owned by the canonical configured Portal base URL, so the supplied worker Portal
        is canonicalized the same way (for example an explicit :443 or an expanded IPv6 host).
        """
        cutoff = now - self._retention
        await session.execute(
            delete(actions).where(
                actions.c.portal == TrustedTarget(portal).base_url,
                or_(
                    and_(actions.c.state == "preview", actions.c.expires_at <= now),
                    actions.c.created_at < cutoff,
                ),
            )
        )


def _row(record: DataValidationRecord) -> dict:
    return {
        "id": record.id,
        "portal": record.portal,
        "actor_key": record.username,
        "actor": record.username,
        "session_ref": record.session_ref,
        "operation": record.operation,
        "source": record.source,
        "selector": record.selector,
        "kind": record.kind,
        "source_label": record.source_label,
        "selector_label": record.selector_label,
        "physical_ref": record.physical_ref,
        "admission_ref": record.admission_ref,
        "preview_trace": record.preview_trace,
        "apply_trace": record.apply_trace,
        "captured_at": record.captured_at,
        "created_at": record.created_at,
        "expires_at": record.expires_at,
        "updated_at": record.updated_at,
        "claimed_at": record.claimed_at,
        "claim_until": record.claim_until,
        "intent_at": record.intent_at,
        "settled_at": record.settled_at,
        "observed_at": record.observed_at,
        "state": record.state,
        "version": record.version,
        "abandon_reason": record.abandon_reason,
        "send_fence": record.send_fence,
        "outcome": record.outcome,
        "unknown_reason": record.unknown_reason,
        "native_code": record.native_code,
        "http_status": record.http_status,
        "duration_ms": record.duration_ms,
        "facts": record.facts.model_dump_json() if record.facts is not None else None,
    }
