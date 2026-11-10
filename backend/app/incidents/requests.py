"""Once-only nonblocking incident requests with storage-only positive correlation."""

from hashlib import sha256

from app.incidents.models import IncidentPreview, IncidentRecord
from app.incidents.request_models import IncidentRequestPage, IncidentRequestRecord
from app.incidents.request_store import IncidentRequestRepository
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found


def changed():
    return OperationsError(
        409,
        "INCIDENT_REQUEST_UNVERIFIED",
        "The incident request cannot be verified or sent again. Keep uncertain outcomes unknown.",
    )


def witness(proposal):
    return sha256(proposal.model_dump_json().encode()).hexdigest()


class IncidentRequestService:
    def __init__(self, incidents):
        self.incidents = incidents
        self.database, self.clock = incidents.database, incidents.clock
        self.repository = IncidentRequestRepository()

    def original(self, row):
        return IncidentRequestRecord(
            id=row.id,
            requested_at=row.requested_at,
            proposal=IncidentPreview.model_validate_json(row.payload, strict=True),
            outcome=None,
        )

    async def register(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.incidents.tickets.ticket(session, actor, identifier, "incident")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            proposal, now = self.incidents.original(ticket), self.clock.now()
            if ticket.result or await self.repository.claim(session, actor, identifier) is not None:
                raise changed()
            try:
                IncidentRequestRecord(id=identifier, requested_at=now, proposal=proposal, outcome=None)
            except ValueError:
                raise changed() from None
            await self.repository.consume(session, actor, proposal, now, witness(proposal))
            if await self.repository.available(session, actor):
                await self.repository.save(session, actor, proposal, now)
            confirm()
            if not now <= self.clock.now() < proposal.expires_at:
                raise changed()
        confirm()

    async def require_claim(self, session, actor, proposal, now):
        claim = await self.repository.claim(session, actor, proposal.id)
        if claim is None or claim.requested_at > now or claim.witness != witness(proposal):
            raise changed()

    async def project(self, session, actor, row):
        original = self.original(row)
        payload = await self.incidents.repository.record(session, actor, row.id)
        if payload is not None:
            try:
                result = IncidentRecord.model_validate_json(payload, strict=True)
                original = IncidentRequestRecord(**{**original.model_dump(), "outcome": result})
            except (ValueError, TypeError):
                original = original.model_copy(update={"limited": True})
        return original

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.record(session, actor, identifier)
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
            rows = await self.repository.page(session, actor, start)
            records, limited = [], False
            for row in rows[:20]:
                try:
                    record = await self.project(session, actor, row)
                    records.append(record)
                    limited = limited or record.limited
                except (ValueError, TypeError):
                    limited = True
            confirm()
        confirm()
        return IncidentRequestPage(
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
