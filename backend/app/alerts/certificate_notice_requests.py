"""Nonblocking immutable certificate request recovery, never replay or noncommit inference."""

from hashlib import sha256

from app.alerts.certificate_notice_models import CertificateNoticeAttempt, CertificateNoticeAttempts
from app.alerts.certificate_notice_source import changed
from app.operations.job_store import lock_admission
from app.operations.policy import not_found


def witness(proposal):
    return sha256(proposal.model_dump_json().encode()).hexdigest()


class CertificateNoticeRequests:
    def __init__(self, notices):
        self.notices = notices
        self.database, self.clock, self.repository = notices.database, notices.clock, notices.repository

    async def register(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.notices.tickets.ticket(session, actor, identifier, "cert_notice")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            proposal, now = self.notices.original(ticket), self.clock.now()
            try:
                CertificateNoticeAttempt(id=identifier, requested_at=now, proposal=proposal)
            except (ValueError, TypeError):
                raise changed() from None
            if ticket.result or await self.repository.claim(session, actor, identifier) is not None:
                raise changed()
            await self.repository.consume(session, actor, proposal, now, witness(proposal))
            confirm()
            if not now <= self.clock.now() < proposal.expires_at:
                raise changed()
        confirm()

    async def require_claim(self, session, actor, proposal, now):
        claim = await self.repository.claim(session, actor, proposal.id)
        if claim is None or claim.requested_at > now or claim.witness != witness(proposal):
            raise changed()

    async def project(self, session, actor, row):
        original = self.notices.preview_model.model_validate_json(row.payload, strict=True)
        request = CertificateNoticeAttempt(id=row.id, requested_at=row.requested_at, proposal=original)
        saved = await self.repository.record(session, actor, row.id)
        if saved is not None:
            try:
                result = self.notices.correlated(saved).result
                request = CertificateNoticeAttempt(**{**request.model_dump(), "outcome": result})
            except (ValueError, TypeError):
                request = request.model_copy(update={"limited": True})
        return request

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.request(session, actor, identifier)
            if row is None:
                raise not_found()
            try:
                result = await self.project(session, actor, row)
            except (ValueError, TypeError):
                raise changed() from None
            confirm()
        confirm()
        return result

    async def page(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.requests(session, actor, start)
            records, limited = [], False
            for row in rows[:20]:
                try:
                    result = await self.project(session, actor, row)
                    records.append(result)
                    limited = limited or result.limited
                except (ValueError, TypeError):
                    limited = True
            confirm()
        confirm()
        return CertificateNoticeAttempts(
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
