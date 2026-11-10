"""Preserve accepted job-notice requests before their separate atomic notice save."""

from hashlib import sha256

from pydantic import ValidationError

from app.alerts.job_attempt_models import JobAttemptHistory, JobNoticeAttempt
from app.alerts.job_attempt_store import JobAttemptRepository
from app.alerts.job_notice_models import JobNoticePreview
from app.alerts.job_notice_store import JobNoticeRepository
from app.alerts.job_notices import correlated
from app.alerts.service import refused
from app.alerts.store import AlertRepository
from app.operations.job_store import lock_admission
from app.operations.policy import not_found


def request_witness(proposal):
    return sha256(proposal.model_dump_json().encode()).hexdigest()


def original_request(row):
    proposal = JobNoticePreview.model_validate_json(row.payload, strict=True)
    return JobNoticeAttempt(id=row.id, requested_at=row.requested_at, proposal=proposal, outcome=None)


class JobAttemptService:
    def __init__(self, database, clock):
        self.database, self.clock = database, clock
        self.repository = JobAttemptRepository()
        self.notices, self.tickets = JobNoticeRepository(), AlertRepository()

    async def register(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.tickets.ticket(session, actor, identifier, "job_notice")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            try:
                proposal = JobNoticePreview.model_validate_json(ticket.payload, strict=True)
            except (ValueError, TypeError, ValidationError):
                raise refused() from None
            if (
                ticket.result
                or proposal.state != "preview"
                or proposal.id != ticket.id
                or proposal.created_at != ticket.created_at
                or proposal.expires_at != ticket.expires_at
                or not proposal.created_at <= now < proposal.expires_at
                or await self.repository.record(session, actor, identifier) is not None
                or await self.repository.claim(session, actor, identifier) is not None
            ):
                raise refused(
                    "JOB_REQUEST_RECORDED",
                    "This request cannot be sent again. Inspect its exact saved evidence.",
                )
            await self.repository.consume(session, actor, proposal, now, request_witness(proposal))
            if await self.repository.capacity(session, actor):
                await self.repository.save(session, actor, proposal, now)
            confirm()
            if not now <= self.clock.now() < proposal.expires_at:
                raise refused()
        confirm()

    async def require_request(self, session, actor, proposal, now):
        claim = await self.repository.claim(session, actor, proposal.id)
        row = await self.repository.record(session, actor, proposal.id)
        if claim is not None:
            if (
                claim.witness != request_witness(proposal)
                or not proposal.created_at <= claim.requested_at <= now < proposal.expires_at
            ):
                raise refused()
        elif row is None:
            raise refused()
        if row is not None:
            try:
                request = original_request(row)
            except (ValueError, TypeError, ValidationError):
                raise refused() from None
            if (
                request.proposal != proposal
                or now < request.requested_at
                or (claim is not None and request.requested_at != claim.requested_at)
            ):
                raise refused()

    async def project(self, session, actor, row):
        request = original_request(row)
        saved = await self.notices.record(session, actor, row.id)
        if saved is not None:
            try:
                outcome = correlated(saved)
                request = JobNoticeAttempt(**{**request.model_dump(), "outcome": outcome})
            except (ValueError, TypeError, ValidationError):
                request = request.model_copy(update={"limited": True})
        return request

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.record(session, actor, identifier)
            if row is None:
                raise not_found()
            try:
                result = await self.project(session, actor, row)
            except (ValueError, TypeError, ValidationError):
                raise refused(
                    "JOB_REQUEST_UNVERIFIED",
                    "The original request could not be verified. Keep its outcome unknown.",
                ) from None
            confirm()
        confirm()
        return result

    async def history(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.page(session, actor, start)
            records, limited = [], False
            for row in rows[:20]:
                try:
                    result = await self.project(session, actor, row)
                    records.append(result)
                    limited = limited or result.limited
                except (ValueError, TypeError, ValidationError):
                    limited = True
            confirm()
        confirm()
        return JobAttemptHistory(
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
