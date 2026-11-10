from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, field_validator

Probe = Literal["portal", "sharing"]
RecordId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$", strict=True)]
ORDINARY_EVALUATIONS = 100
MAX_POLICY_REVISION = 2_147_483_647
ARCHIVED_PER_POLICY = 1000
ARCHIVED_GLOBALLY = 10_000
Revision = Annotated[int, Field(ge=0, le=MAX_POLICY_REVISION, strict=True)]
Decision = Literal["down", "healthy", "unknown"]


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PreviewRequest(ClosedModel):
    probe: Probe
    anchor_id: RecordId
    revision: Revision


class ApplyRequest(ClosedModel):
    preview_id: RecordId
    confirm: StrictBool

    @field_validator("confirm")
    @classmethod
    def confirmed(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation is required.")
        return value


class Observation(ClosedModel):
    job_id: RecordId
    trace_id: RecordId | None = None
    finished_at: AwareDatetime
    observed_at: AwareDatetime | None = None
    state: Literal["down", "healthy", "degraded", "unknown"] = "unknown"


class Evidence(ClosedModel):
    anchor_id: RecordId
    observations: list[Observation] = Field(max_length=3)
    decision: Decision


class MaintenanceWindow(ClosedModel):
    id: RecordId
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    reason: Literal["planned_work", "upgrade", "investigation"]
    cancelled_at: AwareDatetime | None = None


class MaintenanceState(ClosedModel):
    revision: Annotated[int, Field(ge=0, le=200)] = 0
    scheduled_windows: Annotated[int, Field(ge=0, le=100)] = 0
    changed_at: AwareDatetime | None = None
    window: MaintenanceWindow | None = None


class Evaluation(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Revision
    evaluated_at: AwareDatetime
    evidence: Evidence
    outcome: Literal["opened", "recovered", "unchanged", "unknown"]
    # A durable entry in this private inbox; never an external-delivery claim.
    inbox: bool
    suppressed: bool = False
    maintenance_window_id: RecordId | None = None
    alert_id: RecordId | None = None
    active_alert: RecordId | None = None
    active_since: AwareDatetime | None = None


class RuleState(ClosedModel):
    probe: Probe
    revision: Revision = 0
    retained_evaluations: Annotated[int, Field(ge=0, le=101)] = 0
    archived_evaluations: Annotated[int, Field(ge=0, le=ARCHIVED_PER_POLICY)] = 0
    active_alert: RecordId | None = None
    active_since: AwareDatetime | None = None
    active_evidence: Evidence | None = None
    last_evaluation: Evaluation | None = None
    maintenance: MaintenanceState = Field(default_factory=MaintenanceState)


class AlertsStatus(ClosedModel):
    rules: list[RuleState]
    checked_at: AwareDatetime
    latest_job_id: RecordId | None = None


class Preview(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Revision
    created_at: AwareDatetime
    expires_at: AwareDatetime
    evidence: Evidence
    proposed: Literal["opened", "recovered", "unchanged", "unknown"]
    maintenance_revision: Annotated[int, Field(ge=0, le=200)] = 0
    maintenance_window_id: RecordId | None = None
    suppressed: bool = False
    state: Literal["preview", "applied", "expired"]
    result: Evaluation | None = None


class History(ClosedModel):
    view: Literal["recent", "archived"] = "recent"
    events: list[Evaluation]
    next_start: int
    checked_at: datetime
