"""Assemble one item's unified investigation timeline from owned retained records.

Only Console trace steps that target the item are evidence about it. Alert
evaluations, maintenance windows and failed-job notices are Portal-wide
context for the same window, and incident records join only through a member
that names an included alert evaluation. No entry establishes a cause, and
unverifiable retained records are excluded with a fixed note instead of
being repaired or guessed.
"""

from dataclasses import dataclass
from datetime import datetime

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import Evaluation
from app.alerts.notices.job_failure_models import JobFailure
from app.alerts.rules.maintenance_models import MaintenanceResult
from app.core.clock import Clock
from app.incidents.models import IncidentRecord
from app.monitoring.investigation_timeline_models import (
    EVALUATION_LIMIT,
    INCIDENT_LIMIT,
    JOB_FAILURE_LIMIT,
    KIND_ORDER,
    MAINTENANCE_LIMIT,
    MAX_TIMELINE_ENTRIES,
    PORTAL_WIDE_NOTE,
    RETENTION_NOTE,
    TRACE_START_NOTE,
    TRACE_STEP_LIMIT,
    UNVERIFIED_NOTE,
    InvestigationTimeline,
    TimelineCounts,
    TimelineEntry,
    completed_timeline_window,
)
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.schema import (
    alert_events,
    alert_maintenance_events,
    incident_events,
    job_failure_notices,
    trace_steps,
    traces,
)


@dataclass(frozen=True)
class TargetedStep:
    step_id: str
    trace_id: str
    operation: str
    number: int
    name: str
    status: str
    started_at: datetime | None
    trace_started_at: datetime
    message: str


@dataclass(frozen=True)
class StoredPayload:
    id: str
    at: datetime
    probe: str | None
    payload: str


@dataclass(frozen=True)
class StoredIncident:
    id: str
    incident_id: str
    at: datetime
    payload: str


class InvestigationTimelineRepository:
    """Bounded window reads over owned tables; callers own the session and transaction."""

    async def trace_steps(
        self, session: AsyncSession, actor: Actor, item_id: str, since: datetime, until: datetime
    ) -> tuple[list[TargetedStep], bool]:
        at = func.coalesce(trace_steps.c.started_at, traces.c.started_at)
        rows = (
            await session.execute(
                select(
                    trace_steps.c.id,
                    trace_steps.c.trace_id,
                    traces.c.operation,
                    trace_steps.c.number,
                    trace_steps.c.name,
                    trace_steps.c.status,
                    trace_steps.c.started_at,
                    traces.c.started_at.label("trace_started_at"),
                    trace_steps.c.message,
                )
                .join(traces, traces.c.id == trace_steps.c.trace_id)
                .where(
                    traces.c.portal == actor.portal,
                    traces.c.actor_key == actor.key,
                    trace_steps.c.target == item_id,
                    at >= since,
                    at < until,
                )
                .order_by(at.asc(), trace_steps.c.id.asc())
                .limit(TRACE_STEP_LIMIT + 1)
            )
        ).all()
        return (
            [
                TargetedStep(
                    step_id=row.id,
                    trace_id=row.trace_id,
                    operation=row.operation,
                    number=row.number,
                    name=row.name,
                    status=row.status,
                    started_at=row.started_at,
                    trace_started_at=row.trace_started_at,
                    message=row.message,
                )
                for row in rows[:TRACE_STEP_LIMIT]
            ],
            len(rows) > TRACE_STEP_LIMIT,
        )

    async def evaluations(
        self, session: AsyncSession, actor: Actor, since: datetime, until: datetime
    ) -> tuple[list[StoredPayload], bool]:
        rows = (
            await session.execute(
                select(
                    alert_events.c.id,
                    alert_events.c.probe,
                    alert_events.c.evaluated_at,
                    alert_events.c.payload,
                )
                .where(
                    alert_events.c.portal == actor.portal,
                    alert_events.c.actor_key == actor.key,
                    alert_events.c.evaluated_at >= since,
                    alert_events.c.evaluated_at < until,
                )
                .order_by(alert_events.c.evaluated_at.asc(), alert_events.c.id.asc())
                .limit(EVALUATION_LIMIT + 1)
            )
        ).all()
        return (
            [
                StoredPayload(id=row.id, at=row.evaluated_at, probe=row.probe, payload=row.payload)
                for row in rows[:EVALUATION_LIMIT]
            ],
            len(rows) > EVALUATION_LIMIT,
        )

    async def maintenance(
        self, session: AsyncSession, actor: Actor, since: datetime, until: datetime
    ) -> tuple[list[StoredPayload], bool]:
        rows = (
            await session.execute(
                select(
                    alert_maintenance_events.c.id,
                    alert_maintenance_events.c.probe,
                    alert_maintenance_events.c.changed_at,
                    alert_maintenance_events.c.payload,
                )
                .where(
                    alert_maintenance_events.c.portal == actor.portal,
                    alert_maintenance_events.c.actor_key == actor.key,
                    alert_maintenance_events.c.changed_at >= since,
                    alert_maintenance_events.c.changed_at < until,
                )
                .order_by(alert_maintenance_events.c.changed_at.asc(), alert_maintenance_events.c.id.asc())
                .limit(MAINTENANCE_LIMIT + 1)
            )
        ).all()
        return (
            [
                StoredPayload(id=row.id, at=row.changed_at, probe=row.probe, payload=row.payload)
                for row in rows[:MAINTENANCE_LIMIT]
            ],
            len(rows) > MAINTENANCE_LIMIT,
        )

    async def job_failures(
        self, session: AsyncSession, actor: Actor, since: datetime, until: datetime
    ) -> tuple[list[StoredPayload], bool]:
        rows = (
            await session.execute(
                select(
                    job_failure_notices.c.id,
                    job_failure_notices.c.evaluated_at,
                    job_failure_notices.c.payload,
                )
                .where(
                    job_failure_notices.c.portal == actor.portal,
                    job_failure_notices.c.actor_key == actor.key,
                    job_failure_notices.c.evaluated_at >= since,
                    job_failure_notices.c.evaluated_at < until,
                )
                .order_by(job_failure_notices.c.evaluated_at.asc(), job_failure_notices.c.id.asc())
                .limit(JOB_FAILURE_LIMIT + 1)
            )
        ).all()
        return (
            [
                StoredPayload(id=row.id, at=row.evaluated_at, probe=None, payload=row.payload)
                for row in rows[:JOB_FAILURE_LIMIT]
            ],
            len(rows) > JOB_FAILURE_LIMIT,
        )

    async def incident_records(
        self, session: AsyncSession, actor: Actor, since: datetime, until: datetime
    ) -> tuple[list[StoredIncident], bool]:
        rows = (
            await session.execute(
                select(
                    incident_events.c.id,
                    incident_events.c.incident_id,
                    incident_events.c.changed_at,
                    incident_events.c.payload,
                )
                .where(
                    incident_events.c.portal == actor.portal,
                    incident_events.c.actor_key == actor.key,
                    incident_events.c.changed_at >= since,
                    incident_events.c.changed_at < until,
                )
                .order_by(incident_events.c.changed_at.asc(), incident_events.c.id.asc())
                .limit(INCIDENT_LIMIT + 1)
            )
        ).all()
        return (
            [
                StoredIncident(id=row.id, incident_id=row.incident_id, at=row.changed_at, payload=row.payload)
                for row in rows[:INCIDENT_LIMIT]
            ],
            len(rows) > INCIDENT_LIMIT,
        )


def _parse(payload: str, model):
    try:
        return model.model_validate_json(payload, strict=True)
    except (ValidationError, ValueError, TypeError):
        return None


class InvestigationTimelineBuilder:
    """Pure assembly: verified rows only, chronological order, bounded output."""

    def build(
        self,
        item_id: str,
        since: datetime,
        until: datetime,
        now: datetime,
        steps: tuple[list[TargetedStep], bool],
        evaluations: tuple[list[StoredPayload], bool],
        maintenance: tuple[list[StoredPayload], bool],
        job_failures: tuple[list[StoredPayload], bool],
        incidents: tuple[list[StoredIncident], bool],
    ) -> InvestigationTimeline:
        since, until = completed_timeline_window(since, until, now)
        entries: list[TimelineEntry] = []
        unverified = False
        trace_fallback = False

        step_rows, steps_limited = steps
        for step in step_rows:
            placed_at = step.started_at if step.started_at is not None else step.trace_started_at
            try:
                entry = TimelineEntry(
                    kind="console_trace_step",
                    at=placed_at,
                    association="item_target",
                    time_basis="step_started_at" if step.started_at is not None else "trace_started_at",
                    ref_id=step.step_id,
                    summary=f"{step.operation} — {step.name}",
                    detail=step.message if step.message and len(step.message) <= 500 else None,
                    status=step.status,
                    operation=step.operation,
                    step_name=step.name,
                    trace_id=step.trace_id,
                )
            except (ValidationError, ValueError):
                unverified = True
                continue
            if step.started_at is None:
                trace_fallback = True
            entries.append(entry)

        evaluation_rows, evaluations_limited = evaluations
        evaluation_ids: set[str] = set()
        for row in evaluation_rows:
            evaluation = _parse(row.payload, Evaluation)
            if evaluation is None or evaluation.id != row.id or evaluation.evaluated_at != row.at:
                unverified = True
                continue
            evaluation_ids.add(evaluation.id)
            entries.append(
                TimelineEntry(
                    kind="alert_evaluation",
                    at=evaluation.evaluated_at,
                    association="portal_wide",
                    time_basis="evaluated_at",
                    ref_id=evaluation.id,
                    summary=f"{evaluation.probe} alert {evaluation.outcome}",
                    detail=f"Decision {evaluation.evidence.decision}; "
                    f"{len(evaluation.evidence.observations)} observation(s).",
                    probe=evaluation.probe,
                    outcome=evaluation.outcome,
                    status=evaluation.evidence.decision,
                )
            )

        maintenance_rows, maintenance_limited = maintenance
        for row in maintenance_rows:
            result = _parse(row.payload, MaintenanceResult)
            if result is None or result.id != row.id or result.changed_at != row.at:
                unverified = True
                continue
            window = result.window
            if not (window.starts_at < until and window.ends_at > since):
                continue
            entries.append(
                TimelineEntry(
                    kind="maintenance_window",
                    at=result.changed_at,
                    association="portal_wide",
                    time_basis="changed_at",
                    ref_id=result.id,
                    summary=f"{result.action} maintenance window ({window.reason})",
                    probe=result.probe,
                    status=result.action,
                    reason=window.reason,
                    window_start=window.starts_at,
                    window_end=window.ends_at,
                )
            )

        failure_rows, failures_limited = job_failures
        for row in failure_rows:
            failure = _parse(row.payload, JobFailure)
            if failure is None or failure.id != row.id:
                unverified = True
                continue
            entries.append(
                TimelineEntry(
                    kind="job_failure",
                    at=failure.finished_at,
                    association="portal_wide",
                    time_basis="finished_at",
                    ref_id=failure.id,
                    summary=f"{failure.kind} job failed (attempt {failure.attempt})",
                    status=failure.trace_evidence,
                    trace_id=failure.trace_id,
                )
            )

        incident_rows, incidents_limited = incidents
        for row in incident_rows:
            record = _parse(row.payload, IncidentRecord)
            if record is None or record.id != row.id or record.changed_at != row.at:
                unverified = True
                continue
            if not {member.id for member in record.members} & evaluation_ids:
                continue
            entries.append(
                TimelineEntry(
                    kind="incident_record",
                    at=record.changed_at,
                    association="via_alert_evaluation",
                    time_basis="changed_at",
                    ref_id=record.id,
                    summary=record.title,
                    outcome=record.action,
                    status=record.status,
                )
            )

        entries.sort(key=lambda entry: (entry.at, KIND_ORDER[entry.kind], entry.ref_id))
        limited = (
            (steps_limited and any(entry.kind == "console_trace_step" for entry in entries))
            or (evaluations_limited and any(entry.kind == "alert_evaluation" for entry in entries))
            or (maintenance_limited and any(entry.kind == "maintenance_window" for entry in entries))
            or (failures_limited and any(entry.kind == "job_failure" for entry in entries))
            or (incidents_limited and any(entry.kind == "incident_record" for entry in entries))
            or len(entries) > MAX_TIMELINE_ENTRIES
        )
        entries = entries[:MAX_TIMELINE_ENTRIES]
        limitations = [PORTAL_WIDE_NOTE, RETENTION_NOTE]
        if unverified:
            limitations.append(UNVERIFIED_NOTE)
        if trace_fallback:
            limitations.append(TRACE_START_NOTE)
        return InvestigationTimeline(
            item_id=item_id,
            since=since,
            until=until,
            entries=entries,
            counts=TimelineCounts(
                **{kind: sum(1 for entry in entries if entry.kind == kind) for kind in KIND_ORDER}
            ),
            limited=limited,
            limitations=limitations,
            checked_at=now,
        )


class InvestigationTimelineService:
    def __init__(self, database: Database, clock: Clock | None = None) -> None:
        self._database = database
        self._clock = clock or Clock()
        self._repository = InvestigationTimelineRepository()
        self._builder = InvestigationTimelineBuilder()

    async def timeline(
        self, actor: Actor, item_id: str, since: datetime, until: datetime
    ) -> InvestigationTimeline:
        now = self._clock.now()
        since, until = completed_timeline_window(since, until, now)
        async with self._database.transaction() as session:
            steps = await self._repository.trace_steps(session, actor, item_id, since, until)
            evaluations = await self._repository.evaluations(session, actor, since, until)
            maintenance = await self._repository.maintenance(session, actor, since, until)
            failures = await self._repository.job_failures(session, actor, since, until)
            incidents = await self._repository.incident_records(session, actor, since, until)
        return self._builder.build(
            item_id, since, until, now, steps, evaluations, maintenance, failures, incidents
        )
