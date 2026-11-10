"""Only owned/family SQL and bounded request recording; caller holds admission."""

from sqlalchemy import func, insert, select

from app.alerts.maintenance_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.alerts.store import owned
from app.storage.schema import maintenance_request_claims, maintenance_requests


class MaintenanceRequestRepository:
    async def claim(self, session, actor, family, identifier):
        return (
            await session.execute(
                select(maintenance_request_claims).where(
                    owned(maintenance_request_claims, actor),
                    maintenance_request_claims.c.family == family,
                    maintenance_request_claims.c.id == identifier,
                )
            )
        ).first()

    async def consume(self, session, actor, family, proposal, now, witness):
        await session.execute(
            insert(maintenance_request_claims).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                family=family,
                requested_at=now,
                witness=witness,
            )
        )

    async def available(self, session, actor):
        count = (
            await session.execute(
                select(func.count())
                .select_from(maintenance_requests)
                .where(owned(maintenance_requests, actor))
            )
        ).scalar_one()
        total = (await session.execute(select(func.count()).select_from(maintenance_requests))).scalar_one()
        return count < REQUEST_OWNER_LIMIT and total < REQUEST_GLOBAL_LIMIT

    async def save(self, session, actor, family, proposal, now):
        await session.execute(
            insert(maintenance_requests).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                family=family,
                requested_at=now,
                payload=proposal.model_dump_json(),
            )
        )

    async def record(self, session, actor, family, identifier):
        return (
            await session.execute(
                select(maintenance_requests).where(
                    owned(maintenance_requests, actor),
                    maintenance_requests.c.family == family,
                    maintenance_requests.c.id == identifier,
                )
            )
        ).first()

    async def page(self, session, actor, family, start):
        return (
            await session.execute(
                select(maintenance_requests)
                .where(owned(maintenance_requests, actor), maintenance_requests.c.family == family)
                .order_by(maintenance_requests.c.requested_at.desc(), maintenance_requests.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()
