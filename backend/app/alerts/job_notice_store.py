"""Immutable owned notice SQL; shared admission is held by every writing caller."""

from sqlalchemy import func, insert, select, update

from app.alerts.ownership import owned
from app.storage.schema import alert_previews, job_failure_notices


class JobNoticeRepository:
    async def counts(self, session, actor, kind):
        owner_count = (
            await session.execute(
                select(func.count()).select_from(job_failure_notices).where(owned(job_failure_notices, actor))
            )
        ).scalar_one()
        policy_count = (
            await session.execute(
                select(func.count())
                .select_from(job_failure_notices)
                .where(owned(job_failure_notices, actor), job_failure_notices.c.kind == kind)
            )
        ).scalar_one()
        return owner_count, policy_count

    async def available(self, session):
        return (await session.execute(select(func.count()).select_from(job_failure_notices))).scalar_one()

    async def for_job(self, session, actor, job_id):
        return (
            await session.execute(
                select(job_failure_notices).where(
                    owned(job_failure_notices, actor), job_failure_notices.c.job_id == job_id
                )
            )
        ).first()

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(job_failure_notices).where(
                    owned(job_failure_notices, actor), job_failure_notices.c.id == identifier
                )
            )
        ).first()

    async def latest(self, session, actor, kind):
        return (
            await session.execute(
                select(job_failure_notices)
                .where(owned(job_failure_notices, actor), job_failure_notices.c.kind == kind)
                .order_by(job_failure_notices.c.evaluated_at.desc(), job_failure_notices.c.id.desc())
                .limit(1)
            )
        ).first()

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(job_failure_notices)
                .where(owned(job_failure_notices, actor))
                .order_by(job_failure_notices.c.evaluated_at.desc(), job_failure_notices.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()

    async def save(self, session, actor, preview, result):
        committed = preview.model_copy(update={"state": "applied", "result": result})
        await session.execute(
            insert(job_failure_notices).values(
                id=preview.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                job_id=preview.job.id,
                kind=preview.job.kind,
                evaluated_at=result.evaluated_at,
                payload=committed.model_dump_json(),
            )
        )
        await session.execute(
            update(alert_previews)
            .where(
                owned(alert_previews, actor),
                alert_previews.c.id == preview.id,
                alert_previews.c.kind == "job_notice",
                alert_previews.c.result.is_(None),
            )
            .values(result=result.model_dump_json())
        )
