"""Owned immutable request history; caller holds shared admission for mutation."""

from sqlalchemy import func, insert, select

from app.alerts.archive_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.alerts.store import owned
from app.storage.schema import archive_request_claims, archive_requests


class ArchiveRequestRepository:
    async def claim(self, session, actor, identifier):
        return (
            await session.execute(
                select(archive_request_claims).where(
                    owned(archive_request_claims, actor), archive_request_claims.c.id == identifier
                )
            )
        ).first()

    async def consume(self, session, actor, proposal, now, witness):
        await session.execute(
            insert(archive_request_claims).values(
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
                select(func.count()).select_from(archive_requests).where(owned(archive_requests, actor))
            )
        ).scalar_one()
        total = (await session.execute(select(func.count()).select_from(archive_requests))).scalar_one()
        return personal < REQUEST_OWNER_LIMIT and total < REQUEST_GLOBAL_LIMIT

    async def save(self, session, actor, proposal, now):
        await session.execute(
            insert(archive_requests).values(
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
                select(archive_requests).where(
                    owned(archive_requests, actor), archive_requests.c.id == identifier
                )
            )
        ).first()

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(archive_requests)
                .where(owned(archive_requests, actor))
                .order_by(archive_requests.c.requested_at.desc(), archive_requests.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()
