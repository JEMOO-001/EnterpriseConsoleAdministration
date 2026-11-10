"""Exact owned SQL and nonblocking immutable request admission."""

from sqlalchemy import func, insert, select

from app.alerts.store import owned
from app.incidents.request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.storage.schema import incident_request_claims, incident_requests


class IncidentRequestRepository:
    async def claim(self, session, actor, identifier):
        return (
            await session.execute(
                select(incident_request_claims).where(
                    owned(incident_request_claims, actor), incident_request_claims.c.id == identifier
                )
            )
        ).first()

    async def consume(self, session, actor, proposal, now, witness):
        await session.execute(
            insert(incident_request_claims).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                requested_at=now,
                witness=witness,
            )
        )

    async def available(self, session, actor):
        personal = (
            await session.execute(
                select(func.count()).select_from(incident_requests).where(owned(incident_requests, actor))
            )
        ).scalar_one()
        total = (await session.execute(select(func.count()).select_from(incident_requests))).scalar_one()
        return personal < REQUEST_OWNER_LIMIT and total < REQUEST_GLOBAL_LIMIT

    async def save(self, session, actor, proposal, now):
        await session.execute(
            insert(incident_requests).values(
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
                select(incident_requests).where(
                    owned(incident_requests, actor), incident_requests.c.id == identifier
                )
            )
        ).first()

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(incident_requests)
                .where(owned(incident_requests, actor))
                .order_by(incident_requests.c.requested_at.desc(), incident_requests.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()
