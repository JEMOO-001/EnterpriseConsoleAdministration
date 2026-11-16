"""Nonblocking durable request recovery for both existing maintenance namespaces."""

from pydantic import ValidationError

from app.alerts.notices.maintenance_request_models import MaintenanceRequestPage, MaintenanceRequestRecord
from app.alerts.notices.maintenance_request_store import MaintenanceRequestRepository
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.request_repository import proposal_witness


def changed():
    return OperationsError(
        409,
        "MAINTENANCE_REQUEST_UNVERIFIED",
        "The request cannot be verified or sent again. Keep uncertain outcomes unknown and inspect exact records.",
    )


class MaintenanceRequestService:
    def __init__(self, maintenance, *, record_model=None, page_model=None):
        if maintenance.ticket_kind not in ("maintenance", "job_maintenance", "cert_maintenance"):
            raise ValueError("Unsupported maintenance request family.")
        if maintenance.ticket_kind == "cert_maintenance" and (record_model is None or page_model is None):
            raise ValueError("Certificate maintenance requires its exact family models.")
        self.record_model = record_model or MaintenanceRequestRecord
        self.page_model = page_model or MaintenanceRequestPage
        self.maintenance = maintenance
        self.database, self.clock = maintenance.database, maintenance.clock
        self.family = maintenance.ticket_kind
        self.repository = MaintenanceRequestRepository()

    def original(self, row):
        proposal = self.maintenance.preview_model.model_validate_json(row.payload, strict=True)
        return self.record_model(
            id=row.id, family=row.family, requested_at=row.requested_at, proposal=proposal, outcome=None
        )

    async def register(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.maintenance.repository.ticket(session, actor, identifier, self.family)
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            try:
                proposal = self.maintenance.preview_model.model_validate_json(ticket.payload, strict=True)
                self.record_model(
                    id=identifier, family=self.family, requested_at=now, proposal=proposal, outcome=None
                )
            except (ValueError, TypeError, ValidationError):
                raise changed() from None
            if (
                ticket.result
                or proposal.id != ticket.id
                or proposal.created_at != ticket.created_at
                or proposal.expires_at != ticket.expires_at
                or await self.repository.claim(session, actor, identifier, family=self.family) is not None
            ):
                raise changed()
            await self.repository.consume(
                session, actor, proposal, now, proposal_witness(proposal, self.family), family=self.family
            )
            if await self.repository.available(session, actor):
                await self.repository.save(session, actor, proposal, now, family=self.family)
            confirm()
            if not now <= self.clock.now() < proposal.expires_at:
                raise changed()
        confirm()

    async def require_claim(self, session, actor, proposal, now):
        claim = await self.repository.claim(session, actor, proposal.id, family=self.family)
        if (
            claim is None
            or claim.requested_at > now
            or claim.witness != proposal_witness(proposal, self.family)
        ):
            raise changed()

    async def project(self, session, actor, row):
        request = self.original(row)
        payload = await self.maintenance.maintenance_repository.record(session, actor, row.id)
        if payload is not None:
            try:
                result = self.maintenance.result_model.model_validate_json(payload, strict=True)
                request = self.record_model(**{**request.model_dump(), "outcome": result})
            except (ValueError, TypeError, ValidationError):
                request = request.model_copy(update={"limited": True})
        return request

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.record(session, actor, identifier, family=self.family)
            if row is None:
                raise not_found()
            try:
                result = await self.project(session, actor, row)
            except (ValueError, TypeError, ValidationError):
                raise changed() from None
            confirm()
        confirm()
        return result

    async def page(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.page(session, actor, start, family=self.family)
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
        return self.page_model(
            family=self.family,
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
