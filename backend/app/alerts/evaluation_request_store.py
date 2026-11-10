"""SQL only. Claims consume previews once; permanent request recording is bounded."""

from sqlalchemy import func, insert, select

from app.alerts.evaluation_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.alerts.store import owned
from app.storage.schema import evaluation_request_claims, evaluation_requests


class EvaluationRequestRepository:
    async def claim(self, session, actor, identifier):
        return (
            await session.execute(
                select(evaluation_request_claims).where(
                    owned(evaluation_request_claims, actor), evaluation_request_claims.c.id == identifier
                )
            )
        ).first()

    async def consume(self, session, actor, proposal, requested_at, witness):
        await session.execute(
            insert(evaluation_request_claims).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                requested_at=requested_at,
                witness=witness,
            )
        )

    async def available(self, session, actor):
        count = (
            await session.execute(
                select(func.count()).select_from(evaluation_requests).where(owned(evaluation_requests, actor))
            )
        ).scalar_one()
        total = (await session.execute(select(func.count()).select_from(evaluation_requests))).scalar_one()
        return count < REQUEST_OWNER_LIMIT and total < REQUEST_GLOBAL_LIMIT

    async def save(self, session, actor, proposal, now):
        await session.execute(
            insert(evaluation_requests).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                requested_at=now,
                payload=proposal.model_dump_json(),
            )
        )

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(evaluation_requests).where(
                    owned(evaluation_requests, actor), evaluation_requests.c.id == identifier
                )
            )
        ).first()

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(evaluation_requests)
                .where(owned(evaluation_requests, actor))
                .order_by(evaluation_requests.c.requested_at.desc(), evaluation_requests.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()
