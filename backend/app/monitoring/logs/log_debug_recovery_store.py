"""Owned SQL recovery claims and irreversible restoration intent; no native worker or API."""

import re
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.monitoring.logs.log_debug_identity import LogDebugInspection
from app.monitoring.logs.log_debug_reconciliation import LogDebugRecheck
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_debug_recovery_checks import confirm_claim_progress
from app.monitoring.logs.log_debug_recovery_records import (
    MAX_RECOVERY_CLAIMS,
    LogDebugRecoveryClaim,
    LogDebugRestoreReceipt,
    recovery_actor,
)
from app.monitoring.logs.log_debug_repository import LogDebugRepository
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database, StorageUnavailable, shielded
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_recovery as recovery

RECOVERY_LEASE_SECONDS = 30


def _changed() -> OperationsError:
    return OperationsError(
        409, "LOG_DEBUG_RECOVERY_CLAIM_CHANGED", "This recovery claim is no longer current."
    )


def _clock_changed() -> OperationsError:
    return OperationsError(
        409, "LOG_DEBUG_CLOCK_CHANGED", "The server clock changed; the recovery obligation remains."
    )


class LogDebugRecoveryStore:
    """Private storage capabilities, independent of original browser authorization.

    The caller's confirm must retain separately configured recovery admission and a
    freshly verified native executor. Neither stored claims nor captured settings
    confer authority. Only pre-intent expired claims may be replaced. After intent,
    completion records evidence even when current admission or the lease has ended.
    """

    def __init__(self, database: Database, *, clock: Clock | None = None):
        self._database, self._clock = database, clock or Clock()
        self._repository = LogDebugRepository()

    async def claim(
        self, record: LogDebugRecord, owner: str, executor: Actor, *, confirm: Callable[[], None]
    ) -> LogDebugRecoveryClaim:
        confirm()
        if (
            not isinstance(record, LogDebugRecord)
            or not isinstance(owner, str)
            or re.fullmatch(r"[0-9a-f]{32}", owner) is None
        ):
            raise not_found()
        try:
            executor = recovery_actor(executor)
            recovery_actor(Actor(record.portal, record.username))
            if executor.portal != record.portal:
                raise ValueError("Recovery target changed.")
        except ValueError:
            raise not_found() from None

        async def write() -> LogDebugRecoveryClaim:
            async with self._database.transaction() as session:
                confirm()
                result = await self._claim(session, record, owner, executor)
                confirm()
            return result

        result = await shielded(write())
        confirm()
        return result

    async def begin_restore(
        self, claim: LogDebugRecoveryClaim, inspection: LogDebugInspection, *, confirm: Callable[[], None]
    ) -> LogDebugRestoreReceipt:
        confirm()
        if not isinstance(claim, LogDebugRecoveryClaim):
            raise not_found()
        try:
            claim = LogDebugRecoveryClaim.model_validate(claim.__dict__)
        except ValueError:
            raise not_found() from None

        async def write() -> LogDebugRestoreReceipt:
            async with self._database.transaction() as session:
                confirm()
                result = await self._begin_restore(session, claim, inspection)
                confirm()
            return result

        result = await shielded(write())
        confirm()
        return result

    async def record_restore(
        self, receipt: LogDebugRestoreReceipt, outcome: Literal["reported", "refused", "unknown"]
    ) -> LogDebugRecord:
        """Audit one intent without current credential, grant, browser session or lease checks."""
        if outcome not in ("reported", "refused", "unknown"):
            raise OperationsError(422, "LOG_DEBUG_INVALID_OUTCOME", "Choose a recognized dispatch outcome.")
        if not isinstance(receipt, LogDebugRestoreReceipt):
            raise not_found()
        try:
            receipt = LogDebugRestoreReceipt.model_validate(receipt.__dict__)
        except ValueError:
            raise not_found() from None

        async def write() -> LogDebugRecord:
            async with self._database.transaction() as session:
                return await self._record_restore(session, receipt, outcome)

        return await shielded(write())

    async def recheck(
        self,
        record: LogDebugRecord,
        inspection: LogDebugInspection,
        executor: Actor,
        *,
        confirm: Callable[[], None],
    ) -> LogDebugRecheck:
        """Audit a separately admitted read under original ownership; it grants no native mutation."""
        confirm()
        if not isinstance(record, LogDebugRecord):
            raise not_found()
        try:
            executor = recovery_actor(executor)
            actor = recovery_actor(Actor(record.portal, record.username))
            if executor.portal != record.portal:
                raise ValueError("Recovery target changed.")
        except ValueError:
            raise not_found() from None

        async def write():
            async with self._database.transaction() as session:
                confirm()
                await lock_admission(session)
                current = await self._repository.owned(session, actor, record.id)
                if current is None:
                    raise not_found()
                if current != record:
                    raise _changed()
                result = await self._repository.reconcile(
                    session,
                    actor,
                    record.id,
                    record.version,
                    inspection,
                    self._clock.now,
                    executor=executor.username,
                )
                confirm()
            return result

        result = await shielded(write())
        confirm()
        return result

    async def _load(self, session: AsyncSession, expected: LogDebugRecord) -> LogDebugRecord:
        actor = Actor(expected.portal, expected.username)
        record = await self._repository.owned(session, actor, expected.id)
        if record is None:
            raise not_found()
        if record != expected or record.state not in ("needs_recheck", "active"):
            raise _changed()
        await self._repository._confirm_lock(session, record)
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
        if outcomes[0] != "reported":
            raise OperationsError(
                409,
                "LOG_DEBUG_RECOVERY_DISPATCH_UNSETTLED",
                "Automatic restoration requires a reported original dispatch completion.",
            )
        return record

    async def _claim(
        self, session: AsyncSession, expected: LogDebugRecord, owner: str, executor: Actor
    ) -> LogDebugRecoveryClaim:
        await lock_admission(session)
        record = await self._load(session, expected)
        previous = await self._repository.recovery(session, record)
        await confirm_claim_progress(session, record, self._clock.now)
        at = self._clock.now()
        if at < record.updated_at or previous is not None and at < previous.updated_at:
            raise _clock_changed()
        if record.restore_due_at is None or at < record.restore_due_at:
            raise OperationsError(
                409, "LOG_DEBUG_RECOVERY_NOT_DUE", "This restoration deadline has not arrived."
            )
        generation = 1
        if previous is not None:
            if previous.state != "claimed":
                raise _changed()
            if previous.lease_until > at:
                raise OperationsError(
                    409, "LOG_DEBUG_RECOVERY_BUSY", "Another recovery claim is still current."
                )
            if type(previous.generation) is not int or not 1 <= previous.generation <= MAX_RECOVERY_CLAIMS:
                raise StorageUnavailable()
            if previous.generation >= MAX_RECOVERY_CLAIMS:
                raise OperationsError(
                    409,
                    "LOG_DEBUG_RECOVERY_CLAIM_LIMIT",
                    "Automatic recovery claims reached their limit; the obligation remains.",
                )
            generation = previous.generation + 1
        lease_until = at + timedelta(seconds=RECOVERY_LEASE_SECONDS)
        values = dict(
            generation=generation,
            owner=owner,
            executor=executor.username,
            action_version=record.version,
            lease_until=lease_until,
            state="claimed",
            updated_at=at,
        )
        if previous is None:
            await session.execute(insert(recovery).values(action_id=record.id, **values))
        else:
            changed = await session.execute(
                update(recovery)
                .where(
                    recovery.c.action_id == record.id,
                    recovery.c.generation == previous.generation,
                    recovery.c.state == "claimed",
                    recovery.c.lease_until <= at,
                )
                .values(**values)
            )
            if changed.rowcount != 1:
                raise _changed()
        await session.execute(
            insert(events).values(
                id=new_id(),
                action_id=record.id,
                stage="restore_claimed",
                created_at=at,
                executor=executor.username,
            )
        )
        return LogDebugRecoveryClaim(
            record=record,
            owner=owner,
            generation=generation,
            executor=executor,
            lease_until=lease_until,
        )

    async def _begin_restore(
        self, session: AsyncSession, claim: LogDebugRecoveryClaim, inspection: LogDebugInspection
    ) -> LogDebugRestoreReceipt:
        await lock_admission(session)
        record = await self._load(session, claim.record)
        row = await self._repository.recovery(session, record)
        if (
            row is None
            or row.state != "claimed"
            or row.owner != claim.owner
            or row.generation != claim.generation
            or row.executor != claim.executor.username
            or row.action_version != record.version
            or row.lease_until != claim.lease_until
        ):
            raise _changed()
        at = self._clock.now()
        if at < record.updated_at or at < row.updated_at:
            raise _clock_changed()
        if row.lease_until <= at:
            raise OperationsError(
                409, "LOG_DEBUG_RECOVERY_CLAIM_EXPIRED", "This recovery claim expired before dispatch."
            )
        if record.restore_due_at is None or record.restore_due_at > at:
            raise OperationsError(
                409, "LOG_DEBUG_RECOVERY_NOT_DUE", "This restoration deadline has not arrived."
            )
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
        if inspection.identity != record.identity or not inspection.baseline.matches(record.baseline, "FINE"):
            raise OperationsError(
                409,
                "LOG_DEBUG_RECOVERY_SETTINGS_CHANGED",
                "Current source or preserved logging settings differ; the recovery obligation remains.",
            )
        actor = Actor(record.portal, record.username)
        result = await self._repository._transition(
            session,
            actor,
            record,
            "restoring",
            "restore_dispatching",
            at,
            executor=claim.executor.username,
        )
        changed = await session.execute(
            update(recovery)
            .where(
                recovery.c.action_id == record.id,
                recovery.c.state == "claimed",
                recovery.c.owner == claim.owner,
                recovery.c.generation == claim.generation,
                recovery.c.executor == claim.executor.username,
                recovery.c.action_version == record.version,
                recovery.c.lease_until > at,
            )
            .values(state="restoring", action_version=result.version, updated_at=at)
        )
        if changed.rowcount != 1:
            raise _changed()
        return LogDebugRestoreReceipt(
            actor=actor,
            action_id=record.id,
            owner=claim.owner,
            generation=claim.generation,
            executor=claim.executor,
            dispatch_version=result.version,
            physical_key=record.identity.physical_key,
            committed_at=at,
            lease_until=row.lease_until,
        )

    async def _record_restore(
        self, session: AsyncSession, receipt: LogDebugRestoreReceipt, outcome: str
    ) -> LogDebugRecord:
        await lock_admission(session)
        record = await self._repository.owned(session, receipt.actor, receipt.action_id)
        if record is None or record.identity.physical_key != receipt.physical_key:
            raise not_found()
        if record.state != "restoring" or record.version != receipt.dispatch_version:
            raise OperationsError(
                409, "LOG_DEBUG_RESTORE_NOT_PENDING", "This action has no pending restoration attempt."
            )
        await self._repository._confirm_lock(session, record)
        row = await self._repository.recovery(session, record)
        if (
            row is None
            or row.state != "restoring"
            or row.owner != receipt.owner
            or row.generation != receipt.generation
            or row.executor != receipt.executor.username
            or row.action_version != receipt.dispatch_version
            or row.lease_until != receipt.lease_until
            or row.updated_at != receipt.committed_at
        ):
            raise _changed()
        at = self._clock.now()
        result = await self._repository._transition(
            session,
            receipt.actor,
            record,
            "restore_recheck",
            "restore_" + outcome,
            at,
            executor=receipt.executor.username,
        )
        changed = await session.execute(
            update(recovery)
            .where(
                recovery.c.action_id == record.id,
                recovery.c.state == "restoring",
                recovery.c.owner == receipt.owner,
                recovery.c.generation == receipt.generation,
                recovery.c.action_version == receipt.dispatch_version,
            )
            .values(state="restore_recheck", action_version=result.version, updated_at=at)
        )
        if changed.rowcount != 1:
            raise _changed()
        return result
