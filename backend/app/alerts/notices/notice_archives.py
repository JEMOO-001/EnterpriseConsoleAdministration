"""Explicit local archive effects with exact source/count/time/authority fences."""

from datetime import timedelta
from hashlib import sha256

from app.alerts.notices.notice_archive_models import (
    NoticeArchiveCandidates,
    NoticeArchiveHistory,
    NoticeArchivePreview,
    NoticeArchiveResult,
    NoticeArchiveState,
    result_matches,
    selected_ids,
)
from app.alerts.notices.notice_archive_source import NoticeArchiveSource, changed, project
from app.alerts.notices.notice_archive_store import NoticeArchiveRepository
from app.alerts.rules.store import AlertRepository
from app.operations.job_store import lock_admission
from app.operations.policy import not_found
from app.operations.records import new_id
from app.storage.database import shielded


def witness(preview, source):
    return sha256((preview.model_dump_json() + source).encode()).hexdigest()


class NoticeArchiveService:
    def __init__(self, database, clock):
        self.database, self.clock = database, clock
        self.repository, self.tickets = NoticeArchiveRepository(), AlertRepository()
        self.sources = NoticeArchiveSource(self.repository)

    @property
    def requests(self):
        from app.alerts.notices.notice_archive_requests import NoticeArchiveRequests

        return NoticeArchiveRequests(self)

    def original(self, ticket, family):
        try:
            preview = NoticeArchivePreview.model_validate_json(ticket.payload, strict=True)
            if preview.family != family:
                raise not_found()
            if (
                preview.id != ticket.id
                or preview.state != "preview"
                or preview.result is not None
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
            ):
                raise changed()
            return preview
        except (ValueError, TypeError):
            raise changed() from None

    @staticmethod
    def correlated(row):
        preview = NoticeArchivePreview.model_validate_json(row.payload, strict=True)
        if (
            preview.id != row.id
            or preview.family != row.family
            or preview.state != "applied"
            or preview.result.changed_at != row.archived_at
            or preview.result.after.archived_count != row.revision
        ):
            raise ValueError("Unverified saved archive correlation.")
        return preview

    async def counts(self, session, actor, family):
        try:
            return await self.repository.counts(session, actor, family)
        except (ValueError, TypeError):
            raise changed() from None

    async def state(self, actor, family, confirm):
        async with self.database.transaction() as session:
            state = await self.counts(session, actor, family)
            try:
                result = NoticeArchiveState(**state.model_dump(), checked_at=self.clock.now())
            except (ValueError, TypeError):
                raise changed() from None
            confirm()
        confirm()
        return result

    async def candidates(self, actor, family, view, start, confirm):
        async with self.database.transaction() as session:
            await self.counts(session, actor, family)
            rows = await self.repository.page(session, actor, family, view, start)
            records, limited = [], False
            now = self.clock.now()
            for row in rows[:20]:
                try:
                    item = project(family, row)
                    if item.result.evaluated_at > now:
                        raise ValueError("Future saved notice.")
                    records.append(item)
                except (ValueError, TypeError):
                    limited = True
            confirm()
        confirm()
        return NoticeArchiveCandidates(
            family=family,
            view=view,
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=now,
        )

    async def preview(self, actor, session_ref, family, body, confirm):
        return await shielded(self._preview(actor, session_ref, family, body, confirm))

    async def _preview(self, actor, session_ref, family, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            now = self.clock.now()
            before = await self.counts(session, actor, family)
            records, source = await self.sources.read(session, actor, family, body.notice_ids)
            try:
                preview = NoticeArchivePreview(
                    id=new_id(),
                    family=family,
                    before=before,
                    records=records,
                    created_at=now,
                    expires_at=now + timedelta(minutes=2),
                )
            except (ValueError, TypeError):
                raise changed() from None
            if before.archived_count != body.revision:
                raise changed()
            accepted = await self.tickets.create_ticket(
                session,
                dict(
                    id=preview.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    session_ref=session_ref,
                    kind="notice_archive",
                    created_at=now,
                    expires_at=preview.expires_at,
                    witness=witness(preview, source),
                    payload=preview.model_dump_json(),
                    result=None,
                ),
                now,
            )
            if not accepted:
                raise changed()
            final_records, final_source = await self.sources.read(session, actor, family, body.notice_ids)
            final_state = await self.counts(session, actor, family)
            final = self.clock.now()
            confirm()
            if (
                not now <= final < preview.expires_at
                or final_records != records
                or final_source != source
                or final_state != before
            ):
                raise changed()
        confirm()
        return preview

    async def apply(self, actor, session_ref, family, identifier, confirm):
        return await shielded(self._requested_apply(actor, session_ref, family, identifier, confirm))

    async def _requested_apply(self, actor, session_ref, family, identifier, confirm):
        await self.requests.register(actor, session_ref, family, identifier, confirm)
        return await self._apply(actor, session_ref, family, identifier, confirm)

    async def _apply(self, actor, session_ref, family, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.tickets.ticket(session, actor, identifier, "notice_archive")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview, now = self.original(ticket, family), self.clock.now()
            if ticket.result or not preview.created_at <= now < preview.expires_at:
                raise changed()
            await self.requests.require_claim(session, actor, preview, now)
            identifiers = selected_ids(preview.records)
            records, source = await self.sources.read(session, actor, family, identifiers)
            current = await self.counts(session, actor, family)
            if (
                records != preview.records
                or current != preview.before
                or witness(preview, source) != ticket.witness
            ):
                raise changed()
            after = current.model_copy(
                update=dict(
                    recent_count=current.recent_count - len(records),
                    archived_count=current.archived_count + len(records),
                    last_changed_at=now,
                )
            )
            result = NoticeArchiveResult(
                id=preview.id, family=family, notice_ids=identifiers, changed_at=now, after=after
            )
            await self.repository.save(session, actor, preview, result)
            final_records, final_source = await self.sources.read(
                session, actor, family, identifiers, preview.id
            )
            final_state = await self.counts(session, actor, family)
            final = self.clock.now()
            confirm()
            if (
                not now <= final < preview.expires_at
                or final_records != records
                or final_source != source
                or final_state != after
            ):
                raise changed()
        confirm()
        return result

    async def receipt(self, actor, session_ref, family, identifier, confirm):
        async with self.database.transaction() as session:
            ticket = await self.tickets.ticket(session, actor, identifier, "notice_archive")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview = self.original(ticket, family)
            if ticket.result:
                try:
                    result = NoticeArchiveResult.model_validate_json(ticket.result, strict=True)
                    if not result_matches(preview, result):
                        raise changed()
                    preview = preview.model_copy(update={"state": "applied", "result": result})
                except (ValueError, TypeError):
                    raise changed() from None
            elif not preview.created_at <= self.clock.now() < preview.expires_at:
                preview = preview.model_copy(update={"state": "expired"})
            confirm()
        confirm()
        return preview

    async def record(self, actor, family, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.record(session, actor, family, identifier)
            if row is None:
                raise not_found()
            try:
                result = self.correlated(row)
            except (ValueError, TypeError):
                raise changed() from None
            confirm()
        confirm()
        return result

    async def history(self, actor, family, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.history(session, actor, family, start)
            records, limited = [], False
            now = self.clock.now()
            for row in rows[:20]:
                try:
                    record = self.correlated(row)
                    if record.result.changed_at > now:
                        raise ValueError("Future archive.")
                    records.append(record)
                except (ValueError, TypeError):
                    limited = True
            confirm()
        confirm()
        return NoticeArchiveHistory(
            family=family,
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=now,
        )
