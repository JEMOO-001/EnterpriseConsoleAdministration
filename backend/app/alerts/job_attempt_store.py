"""Immutable request registration, independent of short-lived tickets and source jobs."""

from sqlalchemy import func, insert, select

from app.alerts.job_attempt_models import ATTEMPT_GLOBAL_LIMIT, ATTEMPT_OWNER_LIMIT
from app.alerts.store import owned
from app.storage.schema import job_notice_attempts, job_notice_claims


class JobAttemptRepository:
    async def claim(self, session, actor, identifier):
        return (
            await session.execute(
                select(job_notice_claims).where(
                    owned(job_notice_claims, actor), job_notice_claims.c.id == identifier
                )
            )
        ).first()

    async def consume(self, session, actor, proposal, requested_at, witness):
        await session.execute(
            insert(job_notice_claims).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                requested_at=requested_at,
                witness=witness,
            )
        )

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(job_notice_attempts).where(
                    owned(job_notice_attempts, actor), job_notice_attempts.c.id == identifier
                )
            )
        ).first()

    async def capacity(self, session, actor):
        owner = (
            await session.execute(
                select(func.count()).select_from(job_notice_attempts).where(owned(job_notice_attempts, actor))
            )
        ).scalar_one()
        total = (await session.execute(select(func.count()).select_from(job_notice_attempts))).scalar_one()
        return owner < ATTEMPT_OWNER_LIMIT and total < ATTEMPT_GLOBAL_LIMIT

    async def save(self, session, actor, proposal, requested_at):
        await session.execute(
            insert(job_notice_attempts).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                requested_at=requested_at,
                payload=proposal.model_dump_json(),
            )
        )

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(job_notice_attempts)
                .where(owned(job_notice_attempts, actor))
                .order_by(job_notice_attempts.c.requested_at.desc(), job_notice_attempts.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()
