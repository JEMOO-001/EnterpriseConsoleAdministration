"""Bounded request recovery never adds a capacity gate to alert settlement."""

from datetime import timedelta
from hashlib import sha256

from pydantic import ValidationError

from app.alerts.evaluation_request_models import EvaluationRequest, EvaluationRequestPage
from app.alerts.evaluation_request_store import EvaluationRequestRepository
from app.alerts.models import Preview
from app.alerts.recovery import correlated
from app.alerts.service import refused
from app.alerts.store import AlertRepository
from app.operations.job_store import lock_admission
from app.operations.policy import not_found


def witness(proposal):
    return sha256(proposal.model_dump_json().encode()).hexdigest()


def original_request(row):
    proposal = Preview.model_validate_json(row.payload, strict=True)
    return EvaluationRequest(id=row.id, requested_at=row.requested_at, proposal=proposal, outcome=None)


class EvaluationRequestService:
    def __init__(self, database, clock):
        self.database, self.clock = database, clock
        self.repository, self.alerts = EvaluationRequestRepository(), AlertRepository()

    async def register(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.alerts.ticket(session, actor, identifier)
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            try:
                proposal = Preview.model_validate_json(ticket.payload, strict=True)
            except (ValueError, TypeError, ValidationError):
                raise refused() from None
            if (
                ticket.result
                or proposal.id != ticket.id
                or proposal.state != "preview"
                or proposal.result is not None
                or proposal.created_at != ticket.created_at
                or proposal.expires_at != ticket.expires_at
                or proposal.expires_at - proposal.created_at != timedelta(minutes=2)
                or not proposal.created_at <= now < proposal.expires_at
                or await self.repository.claim(session, actor, identifier) is not None
            ):
                raise refused(
                    "EVALUATION_REQUEST_CONSUMED",
                    "This preview cannot be sent again. Inspect its saved evidence.",
                )
            await self.repository.consume(session, actor, proposal, now, witness(proposal))
            # Lack of a permanent-history slot must never strand an existing settlement.
            if await self.repository.available(session, actor):
                await self.repository.save(session, actor, proposal, now)
            confirm()
            if not now <= self.clock.now() < proposal.expires_at:
                raise refused()
        confirm()

    async def require_claim(self, session, actor, proposal, now):
        claim = await self.repository.claim(session, actor, proposal.id)
        if claim is None or claim.requested_at > now or claim.witness != witness(proposal):
            raise refused()

    async def project(self, session, actor, row):
        request = original_request(row)
        saved = await self.alerts.outcome_record(session, actor, row.id)
        if saved is not None:
            try:
                outcome = correlated(saved)
                if outcome is None:
                    raise ValueError()
                request = EvaluationRequest(**{**request.model_dump(), "outcome": outcome})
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
                    "EVALUATION_REQUEST_UNVERIFIED",
                    "The original request could not be verified. Keep its outcome unknown.",
                ) from None
            confirm()
        confirm()
        return result

    async def page(self, actor, start, confirm):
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
        return EvaluationRequestPage(
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
