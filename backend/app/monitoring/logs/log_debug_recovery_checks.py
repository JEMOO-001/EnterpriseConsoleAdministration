"""Private finite due selection and durable check backoff; no native authority or worker."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_debug_recovery_records import MAX_RECOVERY_CLAIMS, recovery_actor
from app.monitoring.logs.log_debug_repository import LogDebugRepository, _record
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database, StorageUnavailable, shielded
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks
from app.storage.schema import log_debug_recovery as recovery
from app.storage.schema import log_debug_recovery_checks as checks

MAX_CHECK_FAILURES = 3
MAX_DUE_ITEMS = 4
CHECK_BACKOFF_SECONDS = (60, 120)
LogDebugCheckFailure = Literal[
    "timeout", "unavailable", "configuration_rejected", "authority_unverified", "invalid_settings"
]
LogDebugCheckBlock = Literal[
    "attempt_limit", "configuration_rejected", "authority_unverified", "invalid_settings"
]
HexId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


def _changed() -> OperationsError:
    return OperationsError(
        409, "LOG_DEBUG_RECOVERY_CHECK_CHANGED", "This recovery check is no longer current."
    )


def _clock_changed() -> OperationsError:
    return OperationsError(
        409, "LOG_DEBUG_CLOCK_CHANGED", "The server clock changed; the recovery obligation remains."
    )


class LogDebugRecoveryCursor(BaseModel):
    """Private keyset cursor for one immutable due-time cutoff."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    cutoff: AwareDatetime
    due_at: AwareDatetime
    action_id: HexId = Field(repr=False, exclude=True)

    @model_validator(mode="after")
    def ordered(self):
        if self.due_at > self.cutoff:
            raise ValueError("A due cursor cannot exceed its cutoff.")
        return self


class LogDebugRecoveryWork(BaseModel):
    """Internal original duty; selection grants no claim or native authority."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    record: LogDebugRecord = Field(repr=False, exclude=True)
    mode: Literal["restore", "recheck"]


class LogDebugRecoveryPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    items: tuple[LogDebugRecoveryWork, ...] = Field(repr=False, exclude=True, max_length=MAX_DUE_ITEMS)
    next_cursor: LogDebugRecoveryCursor | None = Field(default=None, repr=False, exclude=True)


class LogDebugRecoveryCheckProgress(BaseModel):
    """Safe private scheduling projection; it never changes action/claim ownership."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    failure_count: int = Field(ge=0, le=MAX_CHECK_FAILURES, strict=True)
    next_check_at: AwareDatetime | None
    block_reason: LogDebugCheckBlock | None
    action_version: int = Field(ge=0, strict=True)
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def consistent(self):
        if (
            self.block_reason is not None
            and self.next_check_at is not None
            or self.next_check_at is not None
            and self.next_check_at <= self.updated_at
            or self.failure_count == MAX_CHECK_FAILURES
            and self.block_reason is None
            or 0 < self.failure_count < MAX_CHECK_FAILURES
            and self.block_reason is None
            and self.next_check_at is None
            or self.failure_count == 0
            and (self.next_check_at is not None or self.block_reason is not None)
            or self.block_reason == "attempt_limit"
            and self.failure_count != MAX_CHECK_FAILURES
        ):
            raise ValueError("Stored recovery check progress is inconsistent.")
        return self


async def _progress(session: AsyncSession, record: LogDebugRecord) -> LogDebugRecoveryCheckProgress | None:
    row = (await session.execute(select(checks).where(checks.c.action_id == record.id))).first()
    if row is None:
        return None
    try:
        value = LogDebugRecoveryCheckProgress.model_validate(
            {name: getattr(row, name) for name in LogDebugRecoveryCheckProgress.model_fields}
        )
        if value.action_version > record.version or value.updated_at < record.created_at:
            raise ValueError("Recovery check progress refers to different durable facts.")
        return value
    except (ValueError, TypeError, AttributeError):
        raise StorageUnavailable() from None


def _ready(progress: LogDebugRecoveryCheckProgress | None, at: datetime) -> None:
    if progress is None:
        return
    if at < progress.updated_at:
        raise _clock_changed()
    if progress.block_reason is not None:
        raise OperationsError(
            409, "LOG_DEBUG_RECOVERY_CHECK_BLOCKED", "This recovery obligation requires manual recovery."
        )
    if progress.next_check_at is not None and progress.next_check_at > at:
        raise OperationsError(
            409, "LOG_DEBUG_RECOVERY_CHECK_BACKOFF", "This recovery check is waiting before another attempt."
        )


async def confirm_claim_progress(
    session: AsyncSession, record: LogDebugRecord, now: Callable[[], datetime]
) -> None:
    """Recheck scheduling after SQL admission, never infer authority from progress."""
    progress = await _progress(session, record)
    _ready(progress, now())
    if progress is not None and progress.action_version != record.version:
        raise _changed()


async def _eligible(
    session: AsyncSession,
    record: LogDebugRecord,
    now: Callable[[], datetime],
    progress: LogDebugRecoveryCheckProgress | None,
) -> datetime:
    """Validate selected/failed-check facts independently of the selection query."""
    repository = LogDebugRepository()
    try:
        recovery_actor(Actor(record.portal, record.username))
    except ValueError:
        raise StorageUnavailable() from None
    if record.state not in ("needs_recheck", "active", "restore_recheck"):
        raise _changed()
    await repository._confirm_lock(session, record)
    original = (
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
    if len(original) != 1:
        raise StorageUnavailable()
    if original[0] != "reported":
        raise _changed()
    row = await repository.recovery(session, record)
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
    at = now()
    if record.state == "restore_recheck":
        intents = [item for item in restoration if item.stage == "restore_dispatching"]
        outcomes = [item for item in restoration if item.stage != "restore_dispatching"]
        if (
            row is None
            or row.state != "restore_recheck"
            or row.action_version != record.version
            or len(intents) != 1
            or len(outcomes) != 1
            or any(item.executor != row.executor for item in restoration)
        ):
            raise StorageUnavailable()
        if outcomes[0].stage == "restore_unknown":
            raise _changed()
    else:
        if restoration:
            raise _changed()
        if row is not None and (
            row.state != "claimed" or row.lease_until > at or row.generation >= MAX_RECOVERY_CLAIMS
        ):
            raise _changed()
    if (
        at < record.updated_at
        or row is not None
        and at < row.updated_at
        or progress is not None
        and at < progress.updated_at
    ):
        raise _clock_changed()
    if record.restore_due_at is None or at < record.restore_due_at:
        raise OperationsError(409, "LOG_DEBUG_RECOVERY_NOT_DUE", "This restoration deadline has not arrived.")
    return at


class LogDebugRecoveryChecks:
    """One bounded page and short owned failure writes; no background activation."""

    def __init__(self, database: Database, *, clock: Clock | None = None):
        self._database, self._clock = database, clock or Clock()
        self._repository = LogDebugRepository()

    async def due(
        self, portal: str, *, cutoff: datetime, after: LogDebugRecoveryCursor | None = None, limit: int = 4
    ) -> LogDebugRecoveryPage:
        try:
            if (
                TrustedTarget(portal).base_url != portal
                or type(limit) is not int
                or not 1 <= limit <= MAX_DUE_ITEMS
            ):
                raise ValueError("Invalid recovery query.")
            if not isinstance(cutoff, datetime) or cutoff.tzinfo is None or cutoff.utcoffset() is None:
                raise ValueError("An aware recovery cutoff is required.")
            if after is not None:
                if not isinstance(after, LogDebugRecoveryCursor) or after.cutoff != cutoff:
                    raise ValueError("Continue one cutoff only.")
        except (ValueError, TypeError, AttributeError):
            raise OperationsError(
                422, "LOG_DEBUG_RECOVERY_QUERY_INVALID", "Use a valid bounded recovery query."
            ) from None
        outcome_count = (
            select(func.count())
            .select_from(events)
            .where(events.c.action_id == actions.c.id, events.c.stage.in_(("reported", "refused", "unknown")))
            .correlate(actions)
            .scalar_subquery()
        )
        reported = (
            select(events.c.id)
            .where(events.c.action_id == actions.c.id, events.c.stage == "reported")
            .correlate(actions)
            .exists()
        )
        intent = (
            select(events.c.id)
            .where(events.c.action_id == actions.c.id, events.c.stage == "restore_dispatching")
            .correlate(actions)
            .exists()
        )
        restored_outcome = (
            select(events.c.id)
            .where(
                events.c.action_id == actions.c.id,
                events.c.stage.in_(("restore_reported", "restore_refused")),
            )
            .correlate(actions)
            .exists()
        )
        unknown_restore = (
            select(events.c.id)
            .where(events.c.action_id == actions.c.id, events.c.stage == "restore_unknown")
            .correlate(actions)
            .exists()
        )
        pre_intent = and_(
            actions.c.state.in_(("needs_recheck", "active")),
            ~intent,
            or_(
                recovery.c.action_id.is_(None),
                and_(
                    recovery.c.state == "claimed",
                    recovery.c.lease_until <= cutoff,
                    recovery.c.generation < MAX_RECOVERY_CLAIMS,
                ),
            ),
            or_(checks.c.action_id.is_(None), checks.c.action_version == actions.c.version),
        )
        recheck = and_(
            actions.c.state == "restore_recheck",
            recovery.c.state == "restore_recheck",
            recovery.c.action_version == actions.c.version,
            intent,
            restored_outcome,
            ~unknown_restore,
        )
        query = (
            select(actions)
            .select_from(
                actions.join(
                    locks,
                    and_(locks.c.action_id == actions.c.id, locks.c.physical_key == actions.c.physical_key),
                )
                .outerjoin(recovery, recovery.c.action_id == actions.c.id)
                .outerjoin(checks, checks.c.action_id == actions.c.id)
            )
            .where(
                actions.c.portal == portal,
                actions.c.restore_due_at <= cutoff,
                actions.c.updated_at <= cutoff,
                outcome_count == 1,
                reported,
                or_(pre_intent, recheck),
                or_(
                    checks.c.action_id.is_(None),
                    and_(
                        checks.c.failure_count < MAX_CHECK_FAILURES,
                        checks.c.block_reason.is_(None),
                        checks.c.action_version <= actions.c.version,
                        or_(checks.c.next_check_at.is_(None), checks.c.next_check_at <= cutoff),
                    ),
                ),
            )
        )
        if after is not None:
            query = query.where(
                or_(
                    actions.c.restore_due_at > after.due_at,
                    and_(actions.c.restore_due_at == after.due_at, actions.c.id > after.action_id),
                )
            )
        query = query.order_by(actions.c.restore_due_at, actions.c.id).limit(limit + 1)
        async with self._database.transaction() as session:
            records = [_record(row) for row in (await session.execute(query)).all()]
            for record in records:
                progress = await _progress(session, record)
                at = await _eligible(session, record, self._clock.now, progress)
                _ready(progress, at)
            if self._clock.now() < cutoff:
                raise _clock_changed()
        selected = records[:limit]
        next_cursor = None
        if len(records) > limit:
            last = selected[-1]
            next_cursor = LogDebugRecoveryCursor(cutoff=cutoff, due_at=last.restore_due_at, action_id=last.id)
        return LogDebugRecoveryPage(
            items=tuple(
                LogDebugRecoveryWork(
                    record=record, mode="recheck" if record.state == "restore_recheck" else "restore"
                )
                for record in selected
            ),
            next_cursor=next_cursor,
        )

    async def record_check_failure(
        self, record: LogDebugRecord, reason: LogDebugCheckFailure
    ) -> LogDebugRecoveryCheckProgress:
        if not isinstance(record, LogDebugRecord):
            raise not_found()
        if reason not in (
            "timeout",
            "unavailable",
            "configuration_rejected",
            "authority_unverified",
            "invalid_settings",
        ):
            raise OperationsError(
                422, "LOG_DEBUG_RECOVERY_FAILURE_INVALID", "Choose a recognized recovery check failure."
            )

        async def write():
            async with self._database.transaction() as session:
                await lock_admission(session)
                current = await self._repository.owned(
                    session, Actor(record.portal, record.username), record.id
                )
                if current is None:
                    raise not_found()
                if current != record:
                    raise _changed()
                previous = await _progress(session, current)
                at = await _eligible(session, current, self._clock.now, previous)
                _ready(previous, at)
                count = (previous.failure_count if previous is not None else 0) + 1
                block = None if reason in ("timeout", "unavailable") else reason
                if block is None and count == MAX_CHECK_FAILURES:
                    block = "attempt_limit"
                result = LogDebugRecoveryCheckProgress(
                    failure_count=count,
                    next_check_at=None
                    if block is not None
                    else at + timedelta(seconds=CHECK_BACKOFF_SECONDS[count - 1]),
                    block_reason=block,
                    action_version=current.version,
                    updated_at=at,
                )
                values = result.model_dump()
                if previous is None:
                    await session.execute(insert(checks).values(action_id=current.id, **values))
                else:
                    changed = await session.execute(
                        update(checks)
                        .where(
                            checks.c.action_id == current.id,
                            checks.c.failure_count == previous.failure_count,
                            checks.c.action_version == previous.action_version,
                            checks.c.updated_at == previous.updated_at,
                        )
                        .values(**values)
                    )
                    if changed.rowcount != 1:
                        raise _changed()
                await session.execute(
                    insert(events).values(
                        id=new_id(),
                        action_id=current.id,
                        stage="restore_check_failed",
                        created_at=at,
                        executor=None,
                    )
                )
                if block is not None:
                    await session.execute(
                        insert(events).values(
                            id=new_id(),
                            action_id=current.id,
                            stage="restore_manual_required",
                            created_at=at,
                            executor=None,
                        )
                    )
                return result

        return await shielded(write())
