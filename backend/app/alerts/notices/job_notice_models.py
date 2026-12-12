"""Closed private notice proposals/results; failure evidence is not health state."""

from datetime import timedelta
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, MaintenanceState, RecordId, Revision
from app.alerts.notices.job_failure_models import JobFailure, JobKind
from app.alerts.notices.notice_limits import NOTICE_LAST_START, RETAINED_NOTICES
from app.alerts.rules.maintenance_models import MaintenancePreview, MaintenanceRequest, MaintenanceResult

NOTICE_OWNER_LIMIT = 100
NOTICE_GLOBAL_LIMIT = 10_000
POLICIES = {
    "portal_health": "job_health",
    "enterprise_inventory": "job_inventory",
    "monitoring_collection": "job_monitoring",
    "metric_collection": "job_metrics",
}
JobPolicy = Literal["job_health", "job_inventory", "job_monitoring", "job_metrics"]


class JobNoticeRequest(ClosedModel):
    job_id: RecordId
    maintenance_revision: Revision


class JobNoticeResult(ClosedModel):
    id: RecordId
    job: JobFailure
    evaluated_at: AwareDatetime
    maintenance_revision: int = Field(ge=0, le=200, strict=True)
    maintenance_window_id: RecordId | None
    suppressed: bool
    inbox: bool

    @model_validator(mode="after")
    def coherent(self):
        if self.suppressed != (self.maintenance_window_id is not None) or self.inbox == self.suppressed:
            raise ValueError("The saved notification certainty is inconsistent.")
        if self.job.finished_at > self.evaluated_at:
            raise ValueError("The job failure must precede the notice.")
        return self


def correlated(row):
    """Validate that a saved notice row is exactly the applied preview it claims
    to be; lives with the model so job attempts and archive sources can use it
    without importing the job-notices service (which imports them back)."""
    preview = JobNoticePreview.model_validate_json(row.payload, strict=True)
    if (
        preview.state != "applied"
        or preview.id != row.id
        or preview.job.id != row.job_id
        or preview.job.kind != row.kind
        or preview.result.evaluated_at != row.evaluated_at
    ):
        raise ValueError("The saved notice is not exactly correlated.")
    return preview


class JobNoticePreview(ClosedModel):
    id: RecordId
    job: JobFailure
    maintenance_revision: int = Field(ge=0, le=200, strict=True)
    maintenance_window_id: RecordId | None
    suppressed: bool
    created_at: AwareDatetime
    expires_at: AwareDatetime
    state: Literal["preview", "applied", "expired"] = "preview"
    result: JobNoticeResult | None = None

    @model_validator(mode="after")
    def coherent(self):
        if (
            self.expires_at - self.created_at != timedelta(minutes=2)
            or self.job.finished_at > self.created_at
            or self.suppressed != (self.maintenance_window_id is not None)
            or (self.state == "applied") != (self.result is not None)
        ):
            raise ValueError("The notice proposal is inconsistent.")
        result = self.result
        if result and (
            result.id != self.id
            or result.job != self.job
            or result.maintenance_revision != self.maintenance_revision
            or result.maintenance_window_id != self.maintenance_window_id
            or result.suppressed != self.suppressed
            or not self.created_at <= result.evaluated_at < self.expires_at
        ):
            raise ValueError("The saved outcome does not match its original proposal.")
        return self


class JobPolicyState(ClosedModel):
    kind: JobKind
    probe: JobPolicy
    revision: int = Field(ge=0, le=RETAINED_NOTICES)
    notice_count: int = Field(ge=0, le=RETAINED_NOTICES)
    recent_notice_count: int | None = Field(default=None, ge=0, le=100, strict=True)
    archived_notice_count: int = Field(default=0, ge=0, le=1000, strict=True)
    last_evaluation: JobNoticeResult | None = None
    maintenance: MaintenanceState
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def coherent(self):
        if self.recent_notice_count is None:
            self.recent_notice_count = self.notice_count - self.archived_notice_count
        if (
            POLICIES[self.kind] != self.probe
            or self.revision > self.notice_count
            or not 0 <= self.recent_notice_count <= 100
            or self.recent_notice_count + self.archived_notice_count != self.notice_count
        ):
            raise ValueError("The selected job policy does not match its record.")
        return self


class JobMaintenanceState(ClosedModel):
    probe: JobPolicy
    revision: int = Field(ge=0, le=RETAINED_NOTICES)
    last_evaluation: JobNoticeResult | None = None
    maintenance: MaintenanceState


class JobMaintenanceRequest(MaintenanceRequest):
    probe: JobPolicy


class JobMaintenanceResult(MaintenanceResult):
    probe: JobPolicy


class JobMaintenancePreview(MaintenancePreview):
    probe: JobPolicy
    result: JobMaintenanceResult | None = None


class JobNoticeHistory(ClosedModel):
    records: list[JobNoticePreview] = Field(max_length=20)
    start: int = Field(ge=0, le=NOTICE_LAST_START)
    next_start: int
    limited: bool
    checked_at: AwareDatetime
