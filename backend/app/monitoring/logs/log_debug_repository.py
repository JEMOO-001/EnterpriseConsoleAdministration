"""Atomic SQL for bounded private previews and pre-dispatch restoration obligations."""

from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.monitoring.logs.log_debug_baseline import LogDebugSnapshot
from app.monitoring.logs.log_debug_identity import LogDebugInspection, LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_reconciliation import LogDebugRecheck, compare_logging
from app.monitoring.logs.log_debug_records import LogDebugDispatchReceipt, LogDebugRecord
from app.monitoring.logs.log_debug_recovery_records import LogDebugRecoveryClaim
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import StorageUnavailable
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks
from app.storage.schema import log_debug_recovery as recovery
from app.storage.schema import log_debug_recovery_checks as recovery_checks

MAX_PREVIEWS_PER_ACTOR = 20
MAX_PREVIEWS = 512
WINDOW_SECONDS = 15 * 60
MAX_SNAPSHOT_BYTES = 4096


def _owner(actor: Actor):
    return and_(actions.c.portal == actor.portal, actions.c.actor_key == actor.key)


def _record(row) -> LogDebugRecord:
    try:
        if (
            len(row.baseline.encode("utf-8")) > MAX_SNAPSHOT_BYTES
            or len(row.identity.encode("utf-8")) > MAX_SNAPSHOT_BYTES
        ):
            raise ValueError("Stored snapshot exceeds its bound.")
        baseline = LogDebugSnapshot.model_validate_json(row.baseline)
        identity = LogDebugSourceSnapshot.model_validate_json(row.identity)
        if row.physical_key != identity.physical_key or row.actor_key != row.actor:
            raise ValueError("Stored logging identity is inconsistent.")
        return LogDebugRecord(
            id=row.id,
            portal=row.portal,
            username=row.actor,
            session_ref=row.session_ref,
            source=row.source,
            baseline=baseline,
            identity=identity,
            captured_at=row.captured_at,
            created_at=row.created_at,
            expires_at=row.expires_at,
            updated_at=row.updated_at,
            state=row.state,
            version=row.version,
            restore_due_at=row.restore_due_at,
        )
    except (ValueError, TypeError, AttributeError):
        raise StorageUnavailable() from None


class LogDebugRepository:
    async def owned(self, session: AsyncSession, actor: Actor, action_id: str) -> LogDebugRecord | None:
        row = (await session.execute(select(actions).where(actions.c.id == action_id, _owner(actor)))).first()
        return _record(row) if row is not None else None

    async def create(
        self, session: AsyncSession, record: LogDebugRecord, now: Callable[[], datetime]
    ) -> None:
        await lock_admission(session)
        at = now()
        if record.expires_at <= at:
            raise OperationsError(
                409,
                "LOG_DEBUG_PREVIEW_EXPIRED",
                "This temporary logging preview expired. Read a new preview.",
            )
        # Unused expired previews have no mutation/recovery obligation; reservations never purge.
        await session.execute(delete(actions).where(actions.c.state == "preview", actions.c.expires_at <= at))
        actor = Actor(record.portal, record.username)
        for predicate, limit in ((_owner(actor), MAX_PREVIEWS_PER_ACTOR), (True, MAX_PREVIEWS)):
            count = (
                await session.execute(
                    select(func.count()).select_from(actions).where(actions.c.state == "preview", predicate)
                )
            ).scalar_one()
            if count >= limit:
                raise OperationsError(
                    429,
                    "LOG_DEBUG_PREVIEW_LIMIT",
                    "Too many temporary logging previews are open. Wait for one to expire.",
                )
        await session.execute(
            insert(actions).values(
                id=record.id,
                portal=record.portal,
                actor_key=record.username,
                actor=record.username,
                session_ref=record.session_ref,
                source=record.source,
                physical_key=record.identity.physical_key,
                baseline=record.baseline.model_dump_json(),
                identity=record.identity.model_dump_json(),
                captured_at=record.captured_at,
                created_at=record.created_at,
                expires_at=record.expires_at,
                updated_at=record.updated_at,
                state="preview",
                version=0,
            )
        )

    async def reserve(
        self,
        session: AsyncSession,
        actor: Actor,
        action_id: str,
        session_ref: str,
        inspection: LogDebugInspection,
        now: Callable[[], datetime],
    ) -> LogDebugRecord:
        await lock_admission(session)
        record = await self.owned(session, actor, action_id)
        if record is None or record.session_ref != session_ref:
            raise not_found()
        if record.state != "preview":
            raise OperationsError(
                409, "LOG_DEBUG_PREVIEW_USED", "This temporary logging preview was already consumed."
            )
        if inspection.identity != record.identity or inspection.baseline.snapshot() != record.baseline:
            raise OperationsError(
                409,
                "LOG_DEBUG_PREVIEW_DRIFT",
                "Current source or logging settings differ from the preview. Read a new preview.",
            )
        occupied = (
            await session.execute(
                select(locks.c.action_id).where(locks.c.physical_key == record.identity.physical_key)
            )
        ).first()
        # Sample after SQL admission and validation reads, immediately before reservation.
        at = now()
        if record.expires_at <= at:
            raise OperationsError(
                409,
                "LOG_DEBUG_PREVIEW_EXPIRED",
                "This temporary logging preview expired. Read a new preview.",
            )
        if occupied is not None:
            raise OperationsError(
                409,
                "LOG_DEBUG_TARGET_BUSY",
                "This native logging target has an unresolved temporary logging obligation.",
            )
        if at < record.updated_at:
            raise OperationsError(
                409,
                "LOG_DEBUG_CLOCK_CHANGED",
                "The server clock changed since this preview. Read a new preview.",
            )
        due = at + timedelta(seconds=WINDOW_SECONDS)
        reserved = LogDebugRecord.model_validate(
            {
                **record.__dict__,
                "state": "reserved",
                "version": record.version + 1,
                "updated_at": at,
                "restore_due_at": due,
            }
        )
        changed = await session.execute(
            update(actions)
            .where(
                actions.c.id == record.id,
                _owner(actor),
                actions.c.state == "preview",
                actions.c.version == record.version,
            )
            .values(state="reserved", version=record.version + 1, updated_at=at, restore_due_at=due)
        )
        if changed.rowcount != 1:
            raise OperationsError(
                409, "LOG_DEBUG_PREVIEW_USED", "This temporary logging preview was already consumed."
            )
        await session.execute(
            insert(locks).values(physical_key=record.identity.physical_key, action_id=record.id)
        )
        await session.execute(
            insert(events).values(id=new_id(), action_id=record.id, stage="reserved", created_at=at)
        )
        return reserved

    async def expired_reservations(
        self, session: AsyncSession, portal: str, limit: int, now: Callable[[], datetime]
    ) -> tuple[LogDebugRecord, ...]:
        cutoff = now()
        rows = (
            await session.execute(
                select(actions)
                .where(
                    actions.c.portal == portal,
                    actions.c.state == "reserved",
                    actions.c.expires_at <= cutoff,
                    actions.c.updated_at <= cutoff,
                )
                .order_by(actions.c.expires_at, actions.c.id)
                .limit(limit)
            )
        ).all()
        result = tuple(_record(row) for row in rows)
        if now() < cutoff:
            raise OperationsError(
                409, "LOG_DEBUG_CLOCK_CHANGED", "The server clock changed; recovery duties remain."
            )
        return result

    async def abandon_reservation(
        self,
        session: AsyncSession,
        actor: Actor,
        expected: LogDebugRecord,
        now: Callable[[], datetime],
    ) -> LogDebugRecord:
        """Release only an expired reservation whose durable facts prove no native intent."""
        await lock_admission(session)
        record = await self.owned(session, actor, expected.id)
        if record is None:
            raise not_found()
        if record != expected or record.state != "reserved":
            raise OperationsError(
                409, "LOG_DEBUG_RESERVATION_CHANGED", "This reservation can no longer be abandoned."
            )
        await self._confirm_lock(session, record)
        audit = (await session.execute(select(events).where(events.c.action_id == record.id).limit(2))).all()
        claim = (
            await session.execute(select(recovery.c.action_id).where(recovery.c.action_id == record.id))
        ).first()
        progress = (
            await session.execute(
                select(recovery_checks.c.action_id).where(recovery_checks.c.action_id == record.id)
            )
        ).first()
        if (
            record.version != 1
            or record.updated_at >= record.expires_at
            or len(audit) != 1
            or audit[0].stage != "reserved"
            or audit[0].executor is not None
            or audit[0].created_at != record.updated_at
            or claim is not None
            or progress is not None
        ):
            raise StorageUnavailable()
        # Every sender takes the same gate and commits intent before native HTTP.
        # Sampling after all SQL facts also handles expiry reached while waiting.
        at = now()
        if at < record.updated_at:
            raise OperationsError(
                409, "LOG_DEBUG_CLOCK_CHANGED", "The server clock changed; the reservation remains."
            )
        if at < record.expires_at:
            raise OperationsError(
                409, "LOG_DEBUG_RESERVATION_NOT_EXPIRED", "This reservation has not expired."
            )
        result = await self._transition(session, actor, record, "not_applied", "reservation_abandoned", at)
        released = await session.execute(
            delete(locks).where(
                locks.c.physical_key == record.identity.physical_key, locks.c.action_id == record.id
            )
        )
        if released.rowcount != 1:
            raise StorageUnavailable()
        return result

    async def begin_dispatch(
        self,
        session: AsyncSession,
        actor: Actor,
        action_id: str,
        session_ref: str,
        inspection: LogDebugInspection,
        now: Callable[[], datetime],
    ) -> LogDebugRecord:
        """Commit one dispatch intent; a caller must not send before this unit completes."""
        await lock_admission(session)
        record = await self.owned(session, actor, action_id)
        if record is None or record.session_ref != session_ref:
            raise not_found()
        if record.state != "reserved":
            raise OperationsError(
                409, "LOG_DEBUG_DISPATCH_ALREADY_CLAIMED", "This action cannot start another native attempt."
            )
        if inspection.identity != record.identity or inspection.baseline.snapshot() != record.baseline:
            raise OperationsError(
                409, "LOG_DEBUG_PREVIEW_DRIFT", "Current source or logging settings differ from the preview."
            )
        await self._confirm_lock(session, record)
        at = now()
        if record.expires_at <= at or record.restore_due_at <= at:
            raise OperationsError(
                409, "LOG_DEBUG_PREVIEW_EXPIRED", "This logging action expired before native dispatch."
            )
        return await self._transition(session, actor, record, "dispatching", "dispatching", at)

    async def record_dispatch(
        self,
        session: AsyncSession,
        actor: Actor,
        receipt: LogDebugDispatchReceipt,
        outcome: str,
        now: Callable[[], datetime],
    ) -> LogDebugRecord:
        """Reported/refused/unknown transport outcomes all require a fresh native recheck."""
        await lock_admission(session)
        record = await self.owned(session, actor, receipt.action_id)
        if record is None or record.session_ref != receipt.session_ref:
            raise not_found()
        if record.identity.physical_key != receipt.physical_key:
            raise not_found()
        if record.state != "dispatching" or record.version != receipt.dispatch_version:
            raise OperationsError(
                409, "LOG_DEBUG_DISPATCH_NOT_PENDING", "This action has no pending native attempt to record."
            )
        await self._confirm_lock(session, record)
        return await self._transition(session, actor, record, "needs_recheck", outcome, now())

    async def _confirm_lock(self, session: AsyncSession, record: LogDebugRecord) -> None:
        row = (
            await session.execute(
                select(locks.c.action_id).where(locks.c.physical_key == record.identity.physical_key)
            )
        ).first()
        if row is None or row.action_id != record.id:
            raise StorageUnavailable()

    async def recovery(self, session: AsyncSession, record: LogDebugRecord):
        """The saved recovery claim for a record, or None; the public read used
        by the recovery store, checks and status views."""
        row = (await session.execute(select(recovery).where(recovery.c.action_id == record.id))).first()
        if row is None:
            return None
        try:
            LogDebugRecoveryClaim(
                record=record,
                owner=row.owner,
                generation=row.generation,
                executor=Actor(record.portal, row.executor),
                lease_until=row.lease_until,
            )
            if (
                row.state not in ("claimed", "restoring", "restore_recheck", "blocked", "complete")
                or type(row.action_version) is not int
                or row.action_version < 0
                or not isinstance(row.updated_at, datetime)
                or row.updated_at.tzinfo is None
                or row.updated_at.utcoffset() is None
                or row.updated_at < record.created_at
                or row.state in ("claimed", "restoring")
                and row.lease_until <= row.updated_at
            ):
                raise ValueError("Invalid stored recovery facts.")
        except (ValueError, TypeError, AttributeError):
            raise StorageUnavailable() from None
        return row

    async def reconcile(
        self,
        session: AsyncSession,
        actor: Actor,
        action_id: str,
        expected_version: int,
        inspection: LogDebugInspection,
        now: Callable[[], datetime],
        *,
        executor: str | None = None,
    ) -> LogDebugRecheck:
        await lock_admission(session)
        record = await self.owned(session, actor, action_id)
        if record is None:
            raise not_found()
        # Never release a lock while a native attempt is still owned/in flight.
        if record.version != expected_version or record.state not in (
            "needs_recheck",
            "active",
            "conflict",
            "restore_recheck",
        ):
            raise OperationsError(
                409,
                "LOG_DEBUG_RECHECK_STATE_CHANGED",
                "Read the current action before rechecking its settings.",
            )
        await self._confirm_lock(session, record)
        outcomes = (
            (
                await session.execute(
                    select(events.c.stage)
                    .where(
                        events.c.action_id == record.id,
                        events.c.stage.in_(("reported", "refused", "unknown")),
                    )
                    .limit(2)
                )
            )
            .scalars()
            .all()
        )
        if len(outcomes) != 1:
            raise StorageUnavailable()
        claim = await self.recovery(session, record)
        restoration = (
            await session.execute(
                select(events.c.stage, events.c.executor)
                .where(
                    events.c.action_id == record.id,
                    events.c.stage.in_(
                        ("restore_dispatching", "restore_reported", "restore_refused", "restore_unknown")
                    ),
                )
                .limit(4)
            )
        ).all()
        restore_settled = True
        if claim is not None:
            if claim.state == "restoring":
                raise OperationsError(
                    409, "LOG_DEBUG_RECHECK_STATE_CHANGED", "A native restoration attempt remains in flight."
                )
        if restoration:
            intents = [row for row in restoration if row.stage == "restore_dispatching"]
            completed = [row for row in restoration if row.stage != "restore_dispatching"]
            if (
                claim is None
                or claim.state not in ("restore_recheck", "blocked", "complete")
                or len(intents) != 1
                or len(completed) != 1
                or any(row.executor != claim.executor for row in restoration)
                or claim.action_version != record.version
            ):
                raise StorageUnavailable()
            restore_settled = completed[0].stage != "restore_unknown"
        elif record.state == "restore_recheck" or claim is not None and claim.state == "restore_recheck":
            raise StorageUnavailable()
        at = now()
        checked = inspection.checked_at
        if (
            not isinstance(checked, datetime)
            or checked.tzinfo is None
            or checked.utcoffset() is None
            or checked <= record.updated_at
            or checked > at
            or (at - checked).total_seconds() > 90
        ):
            raise OperationsError(
                409, "LOG_DEBUG_RECHECK_STALE", "A fresh native settings read is required for this action."
            )
        comparison = compare_logging(
            record, inspection, dispatch_settled=outcomes[0] != "unknown" and restore_settled
        )
        result = await self._transition(
            session, actor, record, comparison.state, comparison.stage, at, executor=executor
        )
        if claim is not None and (restoration or comparison.state in ("restored", "conflict")):
            changed = await session.execute(
                update(recovery)
                .where(
                    recovery.c.action_id == record.id,
                    recovery.c.generation == claim.generation,
                    recovery.c.state == claim.state,
                )
                .values(
                    state="complete" if comparison.state == "restored" else "blocked",
                    action_version=result.version,
                    updated_at=at,
                )
            )
            if changed.rowcount != 1:
                raise StorageUnavailable()
        if comparison.state == "restored":
            released = await session.execute(
                delete(locks).where(
                    locks.c.physical_key == record.identity.physical_key, locks.c.action_id == record.id
                )
            )
            if released.rowcount != 1:
                raise StorageUnavailable()
        return LogDebugRecheck(result, comparison, checked)

    async def _transition(
        self,
        session: AsyncSession,
        actor: Actor,
        record: LogDebugRecord,
        state: str,
        stage: str,
        at: datetime,
        *,
        executor: str | None = None,
    ) -> LogDebugRecord:
        if at < record.updated_at:
            raise OperationsError(
                409, "LOG_DEBUG_CLOCK_CHANGED", "The server clock changed; the recovery obligation remains."
            )
        result = LogDebugRecord.model_validate(
            {**record.__dict__, "state": state, "version": record.version + 1, "updated_at": at}
        )
        changed = await session.execute(
            update(actions)
            .where(
                actions.c.id == record.id,
                _owner(actor),
                actions.c.state == record.state,
                actions.c.version == record.version,
            )
            .values(state=state, version=result.version, updated_at=at)
        )
        if changed.rowcount != 1:
            raise OperationsError(409, "LOG_DEBUG_STATE_CHANGED", "This logging action changed concurrently.")
        await session.execute(
            insert(events).values(
                id=new_id(), action_id=record.id, stage=stage, created_at=at, executor=executor
            )
        )
        # Release needs baseline proof for dispatched actions, or proven zero intent
        # for an expired reservation, in the same transaction.
        return result
