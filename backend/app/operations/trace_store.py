from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy import Row, and_, case, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.operations.catalog import GUIDANCE, LOG_DEBUG_EDIT_ENDPOINTS, LOG_DEBUG_RECOVERY, ErrorClass
from app.operations.models import TraceStep, TraceSummary
from app.operations.records import Actor, StepRecord, TraceOutcome
from app.storage.schema import jobs, trace_steps, traces

INTERRUPTED_SUMMARY = "Interrupted: the Console process or request ended before the operation finished."


@dataclass(frozen=True)
class StoredTrace:
    summary: TraceSummary
    omitted_steps: int
    error_class: str | None


@dataclass(frozen=True)
class TraceLogRecord:
    """Minimal private fields for Console diagnostics; no stored message or subject."""

    id: str
    operation: str
    status: str
    observed_at: datetime
    duration_ms: int | None
    error_class: str | None
    omitted_steps: int


def _summary(row: Row) -> TraceSummary:
    return TraceSummary(
        id=row.id,
        operation=row.operation,
        actor=row.actor,
        status=row.status,
        started_at=row.started_at,
        finished_at=row.finished_at,
        duration_ms=row.duration_ms,
        step_count=row.step_count,
        summary=row.summary,
        job_id=row.job_id,
    )


def _owned_by(actor: Actor):
    return and_(traces.c.portal == actor.portal, traces.c.actor_key == actor.key)


class TraceRepository:
    """SQL for traces and their ordered steps. Callers own the session and transaction."""

    async def start(
        self,
        session: AsyncSession,
        trace_id: str,
        actor: Actor,
        operation: str,
        started_at: datetime,
        *,
        job_id: str | None = None,
        lease_expires_at: datetime | None = None,
    ) -> None:
        await session.execute(
            insert(traces).values(
                id=trace_id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                operation=operation,
                status="running",
                started_at=started_at,
                step_count=0,
                failed_steps=0,
                omitted_steps=0,
                summary="Running.",
                job_id=job_id,
                lease_expires_at=lease_expires_at,
            )
        )

    async def add_steps(self, session: AsyncSession, trace_id: str, steps: list[StepRecord]) -> None:
        if steps:
            await self._lock(session, trace_id)
            await session.execute(
                insert(trace_steps), [{"trace_id": trace_id, **asdict(step)} for step in steps]
            )
            await self._recount(session, trace_id)

    async def save_step(self, session: AsyncSession, trace_id: str, step: StepRecord, expected: str) -> bool:
        """Advance a step from the state it was read in; a step already closed by recovery keeps
        its recorded state."""
        await self._lock(session, trace_id)
        values = asdict(step)
        result = await session.execute(
            update(trace_steps)
            .where(
                trace_steps.c.trace_id == trace_id,
                trace_steps.c.id == values.pop("id"),
                trace_steps.c.status == expected,
            )
            .values(**values)
        )
        await self._recount(session, trace_id)
        return result.rowcount == 1

    async def finish(
        self,
        session: AsyncSession,
        trace_id: str,
        outcome: TraceOutcome,
        finished_at: datetime,
        omitted_steps: int = 0,
    ) -> bool:
        """Close a running trace once; a trace already closed (for example recovered) is kept."""
        result = await session.execute(
            update(traces)
            .where(traces.c.id == trace_id, traces.c.status == "running")
            .values(
                status=outcome.status,
                finished_at=finished_at,
                duration_ms=outcome.duration_ms,
                summary=outcome.summary,
                error_class=outcome.error_class,
                omitted_steps=omitted_steps,
                lease_expires_at=None,
            )
        )
        return result.rowcount == 1

    async def close_open_steps(
        self,
        session: AsyncSession,
        trace_id: str,
        running_status: str,
        error_class: ErrorClass,
        finished_at: datetime,
    ) -> None:
        """Steps that never finished: running ones take the trace's terminal state; pending are skipped.
        Finished steps and their evidence are kept as recorded."""
        await self._lock(session, trace_id)
        message, recovery = GUIDANCE[error_class]
        await session.execute(
            update(trace_steps)
            .where(trace_steps.c.trace_id == trace_id, trace_steps.c.status == "running")
            .values(
                status=running_status,
                finished_at=finished_at,
                error_class=error_class,
                message=message,
                recovery=case(
                    (trace_steps.c.endpoint.in_(LOG_DEBUG_EDIT_ENDPOINTS), LOG_DEBUG_RECOVERY),
                    else_=recovery,
                ),
            )
        )
        await session.execute(
            update(trace_steps)
            .where(trace_steps.c.trace_id == trace_id, trace_steps.c.status == "pending")
            .values(status="skipped", message="Not started because the operation ended earlier.")
        )
        await self._recount(session, trace_id)

    async def interrupt_expired(self, session: AsyncSession, portal: str, now: datetime, limit: int) -> int:
        """Request traces whose owning process stopped: their lease passed while still running.
        Their open steps are closed; finished steps keep their evidence."""
        expired = (
            traces.c.portal == portal,
            traces.c.status == "running",
            traces.c.lease_expires_at.is_not(None),
            traces.c.lease_expires_at < now,
        )
        trace_ids = list((await session.execute(select(traces.c.id).where(*expired).limit(limit))).scalars())
        for trace_id in trace_ids:
            await self.close_open_steps(session, trace_id, "interrupted", ErrorClass.INTERRUPTED, now)
            await session.execute(
                update(traces)
                .where(traces.c.id == trace_id, *expired)
                .values(
                    status="interrupted",
                    finished_at=now,
                    summary=INTERRUPTED_SUMMARY,
                    error_class=ErrorClass.INTERRUPTED,
                    lease_expires_at=None,
                )
            )
        return len(trace_ids)

    async def _lock(self, session: AsyncSession, trace_id: str) -> None:
        # Parallel request steps must serialize before changing rows and recounting.
        # PostgreSQL READ COMMITTED aggregate snapshots otherwise lose updates after
        # waiting for the summary row; SQLite already owns its BEGIN IMMEDIATE lock.
        await session.execute(select(traces.c.id).where(traces.c.id == trace_id).with_for_update())

    async def _recount(self, session: AsyncSession, trace_id: str) -> None:
        """Keep the summary's step counts equal to the stored steps at every point of progress."""
        steps = select(func.count()).where(trace_steps.c.trace_id == trace_id)
        await session.execute(
            update(traces)
            .where(traces.c.id == trace_id)
            .values(
                step_count=steps.scalar_subquery(),
                failed_steps=steps.where(trace_steps.c.status == "failed").scalar_subquery(),
            )
        )

    async def page(
        self,
        session: AsyncSession,
        actor: Actor,
        status: str | None,
        operation: str | None,
        start: int,
        num: int,
        target: str | None = None,
    ) -> tuple[list[TraceSummary], int]:
        conditions = [_owned_by(actor)]
        if status:
            conditions.append(traces.c.status == status)
        if operation:
            conditions.append(traces.c.operation == operation)
        if target:
            conditions.append(
                traces.c.id.in_(select(trace_steps.c.trace_id).where(trace_steps.c.target == target))
            )
        total = (
            await session.execute(select(func.count()).select_from(traces).where(*conditions))
        ).scalar_one()
        rows = await session.execute(
            select(traces)
            .where(*conditions)
            .order_by(traces.c.started_at.desc(), traces.c.id.desc())
            .offset(start - 1)
            .limit(num)
        )
        return [_summary(row) for row in rows], total

    async def owned(
        self, session: AsyncSession, actor: Actor, trace_id: str, *, lock: bool = False
    ) -> StoredTrace | None:
        query = select(traces).where(traces.c.id == trace_id, _owned_by(actor))
        if lock:
            query = query.with_for_update()
        row = (await session.execute(query)).first()
        return None if row is None else StoredTrace(_summary(row), row.omitted_steps, row.error_class)

    async def window(
        self,
        session: AsyncSession,
        actor: Actor,
        from_time: datetime,
        to_time: datetime,
        limit: int,
        *,
        trace_id: str | None = None,
        finished_cutoff: datetime | None = None,
        exclude_trace_id: str | None = None,
    ) -> list[TraceLogRecord]:
        """Newest owned records by completion/start time, with one bounded omission probe."""
        observed = func.coalesce(traces.c.finished_at, traces.c.started_at)
        conditions = [_owned_by(actor), observed >= from_time, observed <= to_time]
        if trace_id is not None:
            conditions.append(traces.c.id == trace_id)
        if exclude_trace_id is not None:
            conditions.append(traces.c.id != exclude_trace_id)
        if finished_cutoff is not None:
            conditions.append(or_(traces.c.status == "running", observed >= finished_cutoff))
        rows = await session.execute(
            select(
                traces.c.id,
                traces.c.operation,
                traces.c.status,
                observed.label("observed_at"),
                traces.c.duration_ms,
                traces.c.error_class,
                traces.c.omitted_steps,
            )
            .where(*conditions)
            .order_by(observed.desc(), traces.c.id.desc())
            .limit(limit)
        )
        return [TraceLogRecord(**row._mapping) for row in rows]

    async def steps(self, session: AsyncSession, trace_id: str) -> list[TraceStep]:
        rows = await session.execute(
            select(trace_steps).where(trace_steps.c.trace_id == trace_id).order_by(trace_steps.c.number)
        )
        return [
            TraceStep.model_validate({key: value for key, value in row._mapping.items() if key != "trace_id"})
            for row in rows
        ]

    async def prune(self, session: AsyncSession, portal: str, cutoff: datetime, per_actor: int) -> int:
        """Delete finished traces older than the cutoff, and each actor's beyond the newest `per_actor`."""
        # Cohort reservation/sealing and cascaded deletion take the shared gate
        # before trace locks. Keep this local to avoid the policy/catalog cycle.
        from app.operations.job_store import lock_admission

        await lock_admission(session)
        finished = and_(traces.c.portal == portal, traces.c.status != "running")
        ranked = (
            select(
                traces.c.id,
                func.row_number()
                .over(partition_by=(traces.c.portal, traces.c.actor_key), order_by=traces.c.started_at.desc())
                .label("rank"),
            )
            .where(finished)
            .subquery()
        )
        # A recovered interruption is newly finished evidence even if it began long ago.
        expired = select(traces.c.id).where(finished, traces.c.finished_at < cutoff)
        excess = select(ranked.c.id).where(ranked.c.rank > per_actor)
        deleted = 0
        for victims in (expired, excess):
            await session.execute(update(jobs).where(jobs.c.trace_id.in_(victims)).values(trace_id=None))
            await session.execute(delete(trace_steps).where(trace_steps.c.trace_id.in_(victims)))
            deleted += (await session.execute(delete(traces).where(traces.c.id.in_(victims)))).rowcount
        return deleted
