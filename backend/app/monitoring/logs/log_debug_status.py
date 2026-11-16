"""Bounded, owner-scoped stored observations; no native request or state mutation."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.monitoring.logs.log_debug_api_models import LogDebugActionStatus
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_debug_recovery_checks import _progress
from app.monitoring.logs.log_debug_recovery_records import MAX_RECOVERY_CLAIMS
from app.monitoring.logs.log_debug_repository import WINDOW_SECONDS, LogDebugRepository
from app.monitoring.logs.log_debug_store import PREVIEW_SECONDS, _action_id, _actor
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor
from app.storage.database import Database, StorageUnavailable
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks

EVIDENCE = frozenset(
    (
        "baseline_confirmed",
        "baseline_unsettled",
        "fine_confirmed",
        "source_conflict",
        "level_conflict",
        "settings_conflict",
    )
)
ORIGINAL = frozenset(("reported", "refused", "unknown"))
RESTORATION = frozenset(("restore_reported", "restore_refused", "restore_unknown"))
AUXILIARY = frozenset(("restore_claimed", "restore_check_failed", "restore_manual_required"))
STAGES = (
    EVIDENCE
    | ORIGINAL
    | RESTORATION
    | AUXILIARY
    | {
        "reserved",
        "dispatching",
        "restore_dispatching",
        "reservation_abandoned",
    }
)
TERMINAL = frozenset(("restored", "not_applied"))


@dataclass(frozen=True)
class _Stage:
    count: int
    first: datetime
    last: datetime
    attributed: int
    first_executor: str | None
    last_executor: str | None


def _require(condition: bool) -> None:
    if not condition:
        raise StorageUnavailable()


def _attempt(stages: dict[str, _Stage], intent: str, outcomes: frozenset[str]) -> str:
    present = [name for name in outcomes if name in stages]
    _require(sum(stages[name].count for name in present) <= 1)
    _require(not present or intent in stages)
    if present:
        return present[0].removeprefix("restore_")
    return "unrecorded" if intent in stages else "not_started"


class LogDebugStatusRepository:
    """All SQL for one read-only projection; aggregates keep arbitrarily many rechecks bounded."""

    def __init__(self):
        self._actions = LogDebugRepository()

    async def _stages(
        self, session: AsyncSession, record: LogDebugRecord, now: Callable[[], datetime]
    ) -> dict[str, _Stage]:
        rows = (
            await session.execute(
                select(
                    events.c.stage,
                    func.count().label("total"),
                    func.min(events.c.created_at).label("first"),
                    func.max(events.c.created_at).label("last"),
                    func.count(events.c.executor).label("attributed"),
                    func.min(events.c.executor).label("first_executor"),
                    func.max(events.c.executor).label("last_executor"),
                )
                .where(events.c.action_id == record.id)
                .group_by(events.c.stage)
                .limit(len(STAGES) + 1)
            )
        ).all()
        at = now()
        result = {}
        for row in rows:
            _require(row.stage in STAGES and type(row.total) is int and row.total > 0)
            _require(record.created_at <= row.first <= row.last <= at)
            if row.attributed:
                _require(
                    all(
                        isinstance(value, str)
                        and 1 <= len(value) <= 128
                        and value.isprintable()
                        and value == value.strip()
                        for value in (row.first_executor, row.last_executor)
                    )
                )
            if row.stage not in EVIDENCE | {"restore_claimed"} | RESTORATION | {"restore_dispatching"}:
                _require(row.attributed == 0)
            if row.stage not in EVIDENCE | AUXILIARY:
                _require(row.total == 1)
            result[row.stage] = _Stage(
                row.total, row.first, row.last, row.attributed, row.first_executor, row.last_executor
            )
        return result

    async def status(
        self, session: AsyncSession, actor: Actor, action_id: str, now: Callable[[], datetime]
    ) -> LogDebugActionStatus:
        record = await self._actions.owned(session, actor, action_id)
        if record is None:
            raise not_found()
        # Each timestamp fence follows its SQL wait; a final fence covers all reads.
        stages = await self._stages(session, record, now)
        recovery = await self._actions.recovery(session, record)
        progress = await _progress(session, record)
        lock = (await session.execute(select(locks).where(locks.c.action_id == record.id).limit(2))).all()
        evidence = (
            await session.execute(
                select(events.c.stage, events.c.created_at)
                .where(
                    events.c.action_id == record.id,
                    events.c.stage.in_(EVIDENCE),
                )
                .order_by(events.c.created_at.desc(), events.c.id.desc())
                .limit(1)
            )
        ).first()
        current = await self._actions.owned(session, actor, action_id)
        if current != record:
            raise OperationsError(409, "LOG_DEBUG_STATUS_CHANGED", "Read the current logging action again.")
        at = now()
        _require(record.captured_at <= record.created_at <= record.updated_at <= at)
        _require(record.expires_at == record.created_at + timedelta(seconds=PREVIEW_SECONDS))
        _require(
            record.version == sum(stage.count for name, stage in stages.items() if name not in AUXILIARY)
        )
        _require(len(lock) == (0 if record.state == "preview" or record.state in TERMINAL else 1))
        if lock:
            _require(lock[0].physical_key == record.identity.physical_key)
        original = _attempt(stages, "dispatching", ORIGINAL)
        restoration = _attempt(stages, "restore_dispatching", RESTORATION)
        self._validate_state(record, stages, original, restoration, evidence)
        self._validate_recovery(record, stages, recovery, progress, at)
        level = None
        if evidence is not None and evidence.created_at == record.updated_at:
            if evidence.stage == "fine_confirmed":
                level = "FINE"
            elif evidence.stage in ("baseline_confirmed", "baseline_unsettled"):
                level = record.baseline.previous_level
        overdue = (
            record.restore_due_at is not None and record.restore_due_at <= at and record.state not in TERMINAL
        )
        uncertain = original in ("unknown", "refused") or restoration == "unknown"
        pending_overdue = overdue and (original == "unrecorded" or restoration == "unrecorded")
        read_only_retry = record.state == "restore_recheck" and restoration in ("reported", "refused")
        stale_progress = (
            progress is not None and progress.action_version != record.version and not read_only_retry
        )
        manual = record.state not in TERMINAL and (
            uncertain
            or pending_overdue
            or stale_progress
            or record.state == "conflict"
            or progress is not None
            and progress.block_reason is not None
            or recovery is not None
            and (
                recovery.state == "blocked"
                or recovery.state == "claimed"
                and recovery.generation == MAX_RECOVERY_CLAIMS
                and recovery.lease_until <= at
            )
        )
        return LogDebugActionStatus(
            id=record.id,
            source=record.source,
            state=record.state,
            captured_at=record.captured_at,
            created_at=record.created_at,
            expires_at=record.expires_at,
            updated_at=record.updated_at,
            previous_level=record.baseline.previous_level,
            restore_due_at=record.restore_due_at,
            overdue=overdue,
            original_attempt=original,
            restoration_attempt=restoration,
            evidence_code=evidence.stage if evidence is not None else None,
            evidence_at=evidence.created_at if evidence is not None else None,
            current_level=level,
            manual_required=manual,
            recovery_failure_count=progress.failure_count if progress is not None else 0,
            next_check_at=progress.next_check_at
            if progress is not None and not manual and record.state not in TERMINAL
            else None,
            recovery_block_reason=progress.block_reason if progress is not None else None,
        )

    @staticmethod
    def _validate_state(record, stages, original, restoration, evidence) -> None:
        reserved = stages.get("reserved")
        if record.state == "preview":
            _require(not stages and record.version == 0 and record.updated_at == record.created_at)
            return
        _require(
            reserved is not None
            and record.restore_due_at == reserved.first + timedelta(seconds=WINDOW_SECONDS)
        )
        _require(reserved.first < record.expires_at)
        if record.state == "reserved":
            _require(set(stages) == {"reserved"} and record.updated_at == reserved.first)
        elif record.state == "not_applied":
            _require(set(stages) == {"reserved", "reservation_abandoned"})
            _require(stages["reservation_abandoned"].last == record.updated_at >= record.expires_at)
        elif record.state == "dispatching":
            _require(set(stages) == {"reserved", "dispatching"} and original == "unrecorded")
            _require(record.updated_at == stages["dispatching"].first)
        else:
            _require(original in ("reported", "refused", "unknown"))
            _require("reservation_abandoned" not in stages)
            if record.state == "restoring":
                _require(
                    restoration == "unrecorded" and record.updated_at == stages["restore_dispatching"].first
                )
            elif record.state == "restore_recheck":
                _require(restoration in ("reported", "refused", "unknown"))
                _require(record.updated_at == stages["restore_" + restoration].first)
            else:
                _require(restoration != "unrecorded")
        if record.state == "needs_recheck":
            if evidence is not None:
                _require(evidence.stage == "baseline_unsettled" and evidence.created_at == record.updated_at)
            else:
                _require(restoration == "not_started" and stages[original].first == record.updated_at)
        if record.state in ("active", "conflict", "restored"):
            _require(evidence is not None and evidence.created_at == record.updated_at)
            expected = {
                "active": {"fine_confirmed"},
                "conflict": {"source_conflict", "level_conflict", "settings_conflict"},
                "restored": {"baseline_confirmed"},
            }
            _require(evidence.stage in expected[record.state])
        if record.state == "restored":
            _require(
                original not in ("unknown", "unrecorded") and restoration not in ("unknown", "unrecorded")
            )
        if "dispatching" in stages:
            _require(reserved.first <= stages["dispatching"].first < record.expires_at)
        for outcome in ORIGINAL & stages.keys():
            _require(stages["dispatching"].first <= stages[outcome].first <= record.updated_at)
        if evidence is not None:
            _require(original != "not_started" and evidence.created_at <= record.updated_at)
            _require(all(stages[name].first > stages[original].first for name in EVIDENCE & stages.keys()))
        if "baseline_confirmed" in stages:
            _require(original != "unknown" and restoration != "unknown")
        if "baseline_unsettled" in stages:
            _require(original == "unknown" or restoration == "unknown")
        _require(
            all(value.last <= record.updated_at for name, value in stages.items() if name not in AUXILIARY)
        )

    @staticmethod
    def _validate_recovery(record, stages, recovery, progress, at) -> None:
        claimed = stages.get("restore_claimed")
        _require((claimed is not None) == (recovery is not None))
        if recovery is not None:
            _require("reported" in stages)
            _require(1 <= recovery.generation <= MAX_RECOVERY_CLAIMS and claimed.count == recovery.generation)
            _require(claimed.attributed == claimed.count and recovery.action_version <= record.version)
            _require(record.restore_due_at <= claimed.first <= claimed.last <= recovery.updated_at)
            _require(
                recovery.updated_at <= at
                and record.state not in ("preview", "reserved", "dispatching", "not_applied")
            )
            if "restore_dispatching" in stages:
                _require(recovery.state != "claimed")
                _require(recovery.action_version == record.version)
                for stage in {"restore_dispatching"} | (RESTORATION & stages.keys()):
                    value = stages[stage]
                    _require(
                        value.attributed == value.count
                        and value.first_executor == value.last_executor == recovery.executor
                    )
                    _require(stages["restore_dispatching"].first <= value.first <= recovery.updated_at)
                _require((record.state == "restoring") == (recovery.state == "restoring"))
                _require((record.state == "restore_recheck") == (recovery.state == "restore_recheck"))
            else:
                _require(recovery.state in ("claimed", "blocked", "complete"))
            _require((record.state == "restored") == (recovery.state == "complete"))
        else:
            _require("restore_dispatching" not in stages and not RESTORATION & stages.keys())
        failed = stages.get("restore_check_failed")
        blocked = stages.get("restore_manual_required")
        _require((failed is not None) == (progress is not None))
        if progress is not None:
            _require(failed.count == progress.failure_count and failed.last == progress.updated_at <= at)
            _require((blocked is not None) == (progress.block_reason is not None))
            if blocked is not None:
                _require(blocked.count == 1 and blocked.last == progress.updated_at)


class LogDebugStatusStore:
    def __init__(self, database: Database, *, clock: Clock | None = None):
        self._database, self._clock = database, clock or Clock()
        self._repository = LogDebugStatusRepository()

    async def status(
        self, actor: Actor, action_id: str, *, confirm: Callable[[], None]
    ) -> LogDebugActionStatus:
        confirm()
        actor, action_id = _actor(actor), _action_id(action_id)
        async with self._database.transaction() as session:
            confirm()
            result = await self._repository.status(session, actor, action_id, self._clock.now)
            confirm()
        confirm()
        return result
