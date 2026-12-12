"""Compose existing bounded maintenance with separate fixed job policy keys."""

from app.alerts.notices.job_notice_models import (
    POLICIES,
    JobMaintenancePreview,
    JobMaintenanceResult,
    JobMaintenanceState,
)
from app.alerts.rules.maintenance import MaintenanceService
from app.operations.policy import not_found


class JobMaintenanceAdapter:
    def __init__(self, notices):
        self.notices = notices

    async def state_for(self, session, actor, probe):
        kind = next((kind for kind, key in POLICIES.items() if key == probe), None)
        if kind is None:
            raise not_found()
        state = await self.notices.policy_in(session, actor, kind)
        return JobMaintenanceState(
            probe=probe,
            revision=state.revision,
            last_evaluation=state.last_evaluation,
            maintenance=state.maintenance,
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
        JobMaintenanceAdapter(notices),
        preview_model=JobMaintenancePreview,
        result_model=JobMaintenanceResult,
        ticket_kind="job_maintenance",
    )
