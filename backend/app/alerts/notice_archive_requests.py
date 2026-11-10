"""Optional immutable originals never gate archive or establish noncommit."""

from hashlib import sha256

from app.alerts.notice_archive_models import NoticeArchiveAttempt, NoticeArchiveAttempts
from app.alerts.notice_archive_source import changed
from app.operations.job_store import lock_admission
from app.operations.policy import not_found


def request_witness(preview):
    return sha256(preview.model_dump_json().encode()).hexdigest()


class NoticeArchiveRequests:
    def __init__(self, archives):
        self.archives = archives
        self.database, self.clock, self.repository = archives.database, archives.clock, archives.repository

    async def register(self, actor, session_ref, family, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.archives.tickets.ticket(session, actor, identifier, "notice_archive")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            original, now = self.archives.original(ticket, family), self.clock.now()
            try:
                NoticeArchiveAttempt(id=identifier, family=family, requested_at=now, proposal=original)
            except (ValueError, TypeError):
                raise changed() from None
            if (
                ticket.result
                or await self.repository.claim(session, actor, identifier) is not None
                or await self.repository.request(session, actor, family, identifier) is not None
            ):
                raise changed()
            await self.repository.consume(session, actor, original, now, request_witness(original))
            confirm()
            if not now <= self.clock.now() < original.expires_at:
                raise changed()
        confirm()

    async def require_claim(self, session, actor, original, now):
        row = await self.repository.claim(session, actor, original.id)
        if (
            row is None
            or row.witness != request_witness(original)
            or not original.created_at <= row.requested_at <= now < original.expires_at
        ):
            raise changed()

    async def project(self, session, actor, row):
        from app.alerts.notice_archive_models import NoticeArchivePreview

        original = NoticeArchivePreview.model_validate_json(row.payload, strict=True)
        result = NoticeArchiveAttempt(
            id=row.id, family=row.family, requested_at=row.requested_at, proposal=original
        )
        positive = await self.repository.record(session, actor, row.family, row.id)
        if positive:
            try:
                result = NoticeArchiveAttempt(
                    **{**result.model_dump(), "outcome": self.archives.correlated(positive)}
                )
            except (ValueError, TypeError):
                result = result.model_copy(update={"limited": True})
        return result

    async def record(self, actor, family, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.request(session, actor, family, identifier)
            if row is None:
                raise not_found()
            try:
                result = await self.project(session, actor, row)
            except (ValueError, TypeError):
                raise changed() from None
            confirm()
        confirm()
        return result

    async def page(self, actor, family, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.requests(session, actor, family, start)
            records, limited = [], False
            now = self.clock.now()
            for row in rows[:20]:
                try:
                    record = await self.project(session, actor, row)
                    if record.requested_at > now or (
                        record.outcome and record.outcome.result.changed_at > now
                    ):
                        raise ValueError("Future recorded request.")
                    records.append(record)
                    limited = limited or record.limited
                except (ValueError, TypeError):
                    limited = True
            confirm()
        confirm()
        return NoticeArchiveAttempts(
            family=family,
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=now,
        )
