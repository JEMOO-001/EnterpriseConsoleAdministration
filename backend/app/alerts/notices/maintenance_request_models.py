"""Family-bound original maintenance requests, never inferred commit or health."""

from datetime import timedelta
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, RecordId
from app.alerts.notices.job_notice_models import JobMaintenancePreview, JobMaintenanceResult
from app.alerts.notices.notice_limits import RETAINED_NOTICES
from app.alerts.rules.maintenance_binding import maintenance_result_matches
from app.alerts.rules.maintenance_models import MaintenancePreview, MaintenanceResult

RequestFamily = Literal["maintenance", "job_maintenance"]
REQUEST_OWNER_LIMIT = 1500
REQUEST_GLOBAL_LIMIT = 25_000


class MaintenanceRequestRecord(ClosedModel):
    id: RecordId
    family: RequestFamily
    requested_at: AwareDatetime
    proposal: MaintenancePreview | JobMaintenancePreview
    outcome: MaintenanceResult | JobMaintenanceResult | None
    limited: bool = False

    @model_validator(mode="after")
    def coherent(self):
        original = self.proposal
        duration = original.window.ends_at - original.window.starts_at
        if (
            self.id != original.id
            or original.state != "preview"
            or original.result is not None
            or (original.probe in ("portal", "sharing")) != (self.family == "maintenance")
            or original.expires_at - original.created_at != timedelta(minutes=2)
            or not original.created_at <= self.requested_at < original.expires_at
            or not timedelta(minutes=1) <= duration <= timedelta(days=1)
            or original.window.cancelled_at is not None
            or original.window.ends_at <= original.created_at
            or not 0 <= original.maintenance_revision < 200
            or (self.family == "job_maintenance" and original.revision > RETAINED_NOTICES)
            or (
                original.action == "schedule"
                and (
                    original.window.id != original.id
                    or not original.created_at
                    <= original.window.starts_at
                    <= original.created_at + timedelta(days=7)
                )
            )
        ):
            raise ValueError("The original maintenance request cannot be verified.")
        if self.outcome is not None and (
            self.limited
            or not maintenance_result_matches(original, self.outcome)
            or self.outcome.changed_at < self.requested_at
        ):
            raise ValueError("The saved maintenance outcome is not bound to its original request.")
        return self


class MaintenanceRequestPage(ClosedModel):
    family: RequestFamily
    records: list[MaintenanceRequestRecord] = Field(max_length=20)
    start: int = Field(ge=0, le=REQUEST_OWNER_LIMIT)
    next_start: int
    limited: bool
    checked_at: AwareDatetime
