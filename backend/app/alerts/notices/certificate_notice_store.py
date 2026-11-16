"""Private immutable notice/results and original request SQL. Admission is held by callers."""

from sqlalchemy import func, insert, select, update

from app.alerts.notices.certificate_notice_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.alerts.ownership import owned
from app.storage.schema import (
    alert_previews,
    certificate_notice_claims,
    certificate_notice_requests,
    certificate_notices,
)


class CertificateNoticeRepository:
    async def counts(self, session, actor):
        own = (
            await session.execute(
                select(func.count()).select_from(certificate_notices).where(owned(certificate_notices, actor))
            )
        ).scalar_one()
        total = (await session.execute(select(func.count()).select_from(certificate_notices))).scalar_one()
        return own, total

    async def latest(self, session, actor):
        return (
            await session.execute(
                select(certificate_notices)
                .where(owned(certificate_notices, actor))
                .order_by(certificate_notices.c.evaluated_at.desc(), certificate_notices.c.id.desc())
                .limit(1)
            )
        ).first()

    async def duplicate(self, session, actor, key):
        return (
            await session.execute(
                select(certificate_notices.c.id).where(
                    owned(certificate_notices, actor), certificate_notices.c.dedupe_key == key
                )
            )
        ).scalar_one_or_none()

    async def save(self, session, actor, preview, result, dedupe):
        applied = preview.model_copy(update={"state": "applied", "result": result})
        await session.execute(
            insert(certificate_notices).values(
                id=preview.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                dedupe_key=dedupe,
                evaluated_at=result.evaluated_at,
                payload=applied.model_dump_json(),
            )
        )
        await session.execute(
            update(alert_previews)
            .where(
                owned(alert_previews, actor),
                alert_previews.c.id == preview.id,
                alert_previews.c.kind == "cert_notice",
            )
            .values(result=result.model_dump_json())
        )

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(certificate_notices).where(
                    owned(certificate_notices, actor), certificate_notices.c.id == identifier
                )
            )
        ).first()

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(certificate_notices)
                .where(owned(certificate_notices, actor))
                .order_by(certificate_notices.c.evaluated_at.desc(), certificate_notices.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()

    async def claim(self, session, actor, identifier):
        return (
            await session.execute(
                select(certificate_notice_claims).where(
                    owned(certificate_notice_claims, actor), certificate_notice_claims.c.id == identifier
                )
            )
        ).first()

    async def consume(self, session, actor, proposal, now, witness):
        await session.execute(
            insert(certificate_notice_claims).values(
                id=proposal.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                requested_at=now,
                witness=witness,
            )
        )
        own = (
            await session.execute(
                select(func.count())
                .select_from(certificate_notice_requests)
                .where(owned(certificate_notice_requests, actor))
            )
        ).scalar_one()
        total = (
            await session.execute(select(func.count()).select_from(certificate_notice_requests))
        ).scalar_one()
        if own < REQUEST_OWNER_LIMIT and total < REQUEST_GLOBAL_LIMIT:
            await session.execute(
                insert(certificate_notice_requests).values(
                    id=proposal.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    requested_at=now,
                    payload=proposal.model_dump_json(),
                )
            )

    async def request(self, session, actor, identifier):
        return (
            await session.execute(
                select(certificate_notice_requests).where(
                    owned(certificate_notice_requests, actor), certificate_notice_requests.c.id == identifier
                )
            )
        ).first()

    async def requests(self, session, actor, start):
        return (
            await session.execute(
                select(certificate_notice_requests)
                .where(owned(certificate_notice_requests, actor))
                .order_by(
                    certificate_notice_requests.c.requested_at.desc(), certificate_notice_requests.c.id.desc()
                )
                .offset(start)
                .limit(21)
            )
        ).all()
