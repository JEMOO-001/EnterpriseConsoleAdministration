"""Compose shared bounded maintenance with a distinct certificate namespace."""

from app.alerts.notices.certificate_notice_models import (
    POLICY,
    CertificateMaintenancePreview,
    CertificateMaintenanceRequestPage,
    CertificateMaintenanceRequestRecord,
    CertificateMaintenanceResult,
    CertificateMaintenanceState,
)
from app.alerts.rules.maintenance import MaintenanceService
from app.operations.policy import not_found


class CertificateMaintenanceAdapter:
    def __init__(self, notices):
        self.notices = notices

    async def state_for(self, session, actor, probe):
        if probe != POLICY:
            raise not_found()
        state = await self.notices.policy_in(session, actor)
        return CertificateMaintenanceState(
            **state.model_dump(include={"probe", "revision", "last_evaluation", "maintenance"})
        )

    async def last_archived_at(self, session, actor, probe):
        return None

    async def ticket(self, *args):
        return await self.notices.tickets.ticket(*args)

    async def create_ticket(self, *args):
        return await self.notices.tickets.create_ticket(*args)


def maintenance_service(notices):
    return MaintenanceService(
        notices.database,
        notices.clock,
        CertificateMaintenanceAdapter(notices),
        preview_model=CertificateMaintenancePreview,
        result_model=CertificateMaintenanceResult,
        ticket_kind="cert_maintenance",
        request_record_model=CertificateMaintenanceRequestRecord,
        request_page_model=CertificateMaintenanceRequestPage,
    )
