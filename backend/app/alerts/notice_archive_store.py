"""Bounded archive SQL. Writing callers hold shared admission."""

from sqlalchemy import func, insert, select, update

from app.alerts.notice_archive_models import NoticeArchiveCounts
from app.alerts.notice_limits import ARCHIVE_REQUEST_GLOBAL_LIMIT, ARCHIVE_REQUEST_OWNER_LIMIT
from app.alerts.store import owned
from app.storage.schema import (
    alert_previews,
    certificate_notice_archive_members,
    certificate_notices,
    job_failure_notices,
    job_notice_archive_members,
    notice_archive_claims,
    notice_archive_requests,
    notice_archives,
)

TABLES = {
    "job": (job_failure_notices, job_notice_archive_members),
    "certificate": (certificate_notices, certificate_notice_archive_members),
}


class NoticeArchiveRepository:
    async def counts(self, session, actor, family):
        source, members = TABLES[family]
        physical = (
            await session.execute(select(func.count()).select_from(source).where(owned(source, actor)))
        ).scalar_one()
        joined = source.join(members, members.c.notice_id == source.c.id)
        archived = (
            await session.execute(select(func.count()).select_from(joined).where(owned(source, actor)))
        ).scalar_one()
        valid = (
            await session.execute(
                select(func.count())
                .select_from(joined.join(notice_archives, notice_archives.c.id == members.c.archive_id))
                .where(
                    owned(source, actor), owned(notice_archives, actor), notice_archives.c.family == family
                )
            )
        ).scalar_one()
        if valid != archived:
            raise ValueError("Unverified archive membership ownership.")
        latest_notice = (
            await session.execute(select(func.max(source.c.evaluated_at)).where(owned(source, actor)))
        ).scalar_one()
        latest_archive = (
            await session.execute(
                select(func.max(notice_archives.c.archived_at)).where(
                    owned(notice_archives, actor), notice_archives.c.family == family
                )
            )
        ).scalar_one()
        times = [value for value in (latest_notice, latest_archive) if value is not None]
        return NoticeArchiveCounts(
            family=family,
            notice_count=physical,
            recent_count=physical - archived,
            archived_count=archived,
            last_changed_at=max(times) if times else None,
        )

    async def selected(self, session, actor, family, identifiers):
        source, members = TABLES[family]
        return (
            await session.execute(
                select(source, members.c.archive_id.label("archive_ref"))
                .select_from(source.outerjoin(members, source.c.id == members.c.notice_id))
                .where(owned(source, actor), source.c.id.in_(identifiers))
            )
        ).all()

    async def page(self, session, actor, family, view, start):
        source, members = TABLES[family]
        return (
            await session.execute(
                select(source)
                .select_from(source.outerjoin(members, source.c.id == members.c.notice_id))
                .where(
                    owned(source, actor),
                    members.c.notice_id.is_(None) if view == "recent" else members.c.notice_id.is_not(None),
                )
                .order_by(source.c.evaluated_at.desc(), source.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()

    async def save(self, session, actor, preview, result):
        owner = dict(portal=actor.portal, actor_key=actor.key, actor=actor.username)
        applied = preview.model_copy(update={"state": "applied", "result": result})
        await session.execute(
            insert(notice_archives).values(
                id=preview.id,
                **owner,
                family=preview.family,
                revision=result.after.archived_count,
                archived_at=result.changed_at,
                payload=applied.model_dump_json(),
            )
        )
        _, members = TABLES[preview.family]
        await session.execute(
            insert(members), [dict(notice_id=record.id, archive_id=preview.id) for record in preview.records]
        )
        saved = await session.execute(
            update(alert_previews)
            .where(
                owned(alert_previews, actor),
                alert_previews.c.id == preview.id,
                alert_previews.c.kind == "notice_archive",
                alert_previews.c.result.is_(None),
            )
            .values(result=result.model_dump_json())
        )
        if saved.rowcount != 1:
            raise ValueError("The owned archive receipt was not saved.")

    async def record(self, session, actor, family, identifier):
        return (
            await session.execute(
                select(notice_archives).where(
                    owned(notice_archives, actor),
                    notice_archives.c.family == family,
                    notice_archives.c.id == identifier,
                )
            )
        ).first()

    async def history(self, session, actor, family, start):
        return (
            await session.execute(
                select(notice_archives)
                .where(owned(notice_archives, actor), notice_archives.c.family == family)
                .order_by(notice_archives.c.archived_at.desc(), notice_archives.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()

    async def claim(self, session, actor, identifier):
        return (
            await session.execute(
                select(notice_archive_claims).where(
                    owned(notice_archive_claims, actor), notice_archive_claims.c.id == identifier
                )
            )
        ).first()

    async def consume(self, session, actor, preview, now, witness):
        owner = dict(portal=actor.portal, actor_key=actor.key, actor=actor.username)
        await session.execute(
            insert(notice_archive_claims).values(id=preview.id, **owner, requested_at=now, witness=witness)
        )
        own = (
            await session.execute(
                select(func.count())
                .select_from(notice_archive_requests)
                .where(owned(notice_archive_requests, actor))
            )
        ).scalar_one()
        total = (
            await session.execute(select(func.count()).select_from(notice_archive_requests))
        ).scalar_one()
        if own < ARCHIVE_REQUEST_OWNER_LIMIT and total < ARCHIVE_REQUEST_GLOBAL_LIMIT:
            await session.execute(
                insert(notice_archive_requests).values(
                    id=preview.id,
                    **owner,
                    family=preview.family,
                    requested_at=now,
                    payload=preview.model_dump_json(),
                )
            )

    async def request(self, session, actor, family, identifier):
        return (
            await session.execute(
                select(notice_archive_requests).where(
                    owned(notice_archive_requests, actor),
                    notice_archive_requests.c.family == family,
                    notice_archive_requests.c.id == identifier,
                )
            )
        ).first()

    async def requests(self, session, actor, family, start):
        return (
            await session.execute(
                select(notice_archive_requests)
                .where(owned(notice_archive_requests, actor), notice_archive_requests.c.family == family)
                .order_by(notice_archive_requests.c.requested_at.desc(), notice_archive_requests.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()
