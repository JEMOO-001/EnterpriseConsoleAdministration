"""Minimal owned job/trace metadata. No result bodies, messages or record writes."""

from sqlalchemy import Row, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.notices.job_failure_models import FAILURE_PAGE
from app.operations.records import Actor
from app.storage.schema import jobs, traces


class JobFailureRepository:
    def query(self, actor: Actor):
        owner = and_(jobs.c.portal == actor.portal, jobs.c.actor_key == actor.key)
        trace_owner = and_(
            traces.c.id == jobs.c.trace_id,
            traces.c.portal == actor.portal,
            traces.c.actor_key == actor.key,
        )
        return (
            select(
                jobs.c.id,
                jobs.c.kind,
                jobs.c.attempt,
                jobs.c.created_at,
                jobs.c.started_at,
                jobs.c.finished_at,
                traces.c.id.label("matched_trace_id"),
                traces.c.operation.label("trace_operation"),
                traces.c.status.label("trace_status"),
                traces.c.job_id.label("trace_job_id"),
                traces.c.started_at.label("trace_started_at"),
                traces.c.finished_at.label("trace_finished_at"),
            )
            .select_from(jobs.outerjoin(traces, trace_owner))
            .where(owner, jobs.c.status == "failed")
        )

    async def page(self, session: AsyncSession, actor: Actor, start: int) -> list[Row]:
        query = (
            self.query(actor)
            .order_by(jobs.c.finished_at.desc().nulls_last(), jobs.c.id.desc())
            .offset(start)
            .limit(FAILURE_PAGE + 1)
        )
        return (await session.execute(query)).all()

    async def record(self, session: AsyncSession, actor: Actor, identifier: str) -> Row | None:
        return (await session.execute(self.query(actor).where(jobs.c.id == identifier))).first()
