"""Bounded timing reads after the selected trace's ownership has been established."""

from datetime import datetime

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.operations.models import TraceStep, TraceSummary
from app.operations.records import Actor
from app.storage.schema import trace_steps, traces


class PerformanceRepository:
    MAX_STEPS = 500
    MAX_CANDIDATES = 200

    async def steps(self, session: AsyncSession, trace_id: str) -> list[TraceStep]:
        rows = await session.execute(
            select(trace_steps)
            .where(trace_steps.c.trace_id == trace_id)
            .order_by(trace_steps.c.number, trace_steps.c.id)
            .limit(self.MAX_STEPS)
        )
        return [
            TraceStep.model_validate({key: value for key, value in row._mapping.items() if key != "trace_id"})
            for row in rows
        ]

    async def baseline(
        self, session: AsyncSession, actor: Actor, selected: TraceSummary, cutoff: datetime
    ) -> list[TraceSummary]:
        rows = await session.execute(
            select(
                traces.c.id,
                traces.c.operation,
                traces.c.actor,
                traces.c.status,
                traces.c.started_at,
                traces.c.finished_at,
                traces.c.duration_ms,
                traces.c.step_count,
            )
            .where(
                and_(traces.c.portal == actor.portal, traces.c.actor_key == actor.key),
                traces.c.id != selected.id,
                traces.c.operation == selected.operation,
                traces.c.status.in_(("succeeded", "failed", "cancelled", "interrupted")),
                traces.c.finished_at >= cutoff,
                traces.c.finished_at < selected.started_at,
                traces.c.duration_ms.is_not(None),
                traces.c.duration_ms >= 0,
            )
            .order_by(traces.c.finished_at.desc(), traces.c.id.desc())
            .limit(self.MAX_CANDIDATES)
        )
        # SQLite can retain a non-integer value in an INTEGER column. Do not let
        # Pydantic's integer coercion turn that value into measured evidence.
        return [
            TraceSummary(**row._mapping, summary="", job_id=None)
            for row in rows
            if type(row.duration_ms) is int
        ]
