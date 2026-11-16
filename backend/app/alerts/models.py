from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, field_validator

Probe = Literal["portal", "sharing"]
RecordId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$", strict=True)]
ORDINARY_EVALUATIONS = 100
MAX_POLICY_REVISION = 2_147_483_647
ARCHIVED_PER_POLICY = 1000
ARCHIVED_GLOBALLY = 10_000
# Alert history pages are 20 rows; the recent view keeps 10 pages back.
HISTORY_PAGE_SIZE = 20
RECENT_HISTORY_LAST_START = 200
Revision = Annotated[int, Field(ge=0, le=MAX_POLICY_REVISION, strict=True)]
Decision = Literal["down", "healthy", "unknown"]
# Why an evaluation produced no inbox entry. None means it was not suppressed.
# Legacy stored evaluations predate this field and carry None; a legacy suppressed
# evaluation is a maintenance suppression (its maintenance_window_id is set).
SuppressionReason = Literal["maintenance", "quiet_hours", "dedupe"]
# Dependency direction for alert dedupe: the sharing probe runs against the same
# Portal host and the same portal_health job stream as the portal probe, so a
# sharing opening while the portal root alert is active is the same root cause.
DEPENDENT_PROBE: Probe = "sharing"
ROOT_PROBE: Probe = "portal"


def dedupe_key_for(root_alert_id: str) -> str:
    """One dedupe key per root alert; every dependent opening under it shares the key."""
    return f"portal:{root_alert_id}"


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuietHoursRule(ClosedModel):
    """One recurring UTC quiet-hours rule per alert probe.

    Days are UTC weekdays (Monday 0 .. Sunday 6). Start/end are HH:MM UTC; an end
    at or before the start crosses midnight into the next day. A rule never
    deletes or rewrites alert history; it only suppresses new inbox entries.
    """

    id: RecordId
    probe: Probe
    days: list[Annotated[int, Field(ge=0, le=6, strict=True)]] = Field(min_length=1, max_length=7)
    starts_at: Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$", strict=True)]
    ends_at: Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$", strict=True)]
    revision: Annotated[int, Field(ge=0, le=200, strict=True)] = 0
    updated_at: AwareDatetime | None = None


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
    suppressed_by: SuppressionReason | None = None
    maintenance_window_id: RecordId | None = None
    # Dependency-aware dedupe: a dependent opening recorded against its root alert.
    deduplicated: bool = False
    dedupe_key: str | None = None
    root_alert_id: RecordId | None = None
    # Quiet-hours rule revision read at preview; guards against silent rule changes.
    quiet_hours_revision: Annotated[int, Field(ge=0, le=200, strict=True)] = 0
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
    quiet_hours: QuietHoursRule | None = None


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
    suppressed_by: SuppressionReason | None = None
    deduplicated: bool = False
    dedupe_key: str | None = None
    root_alert_id: RecordId | None = None
    quiet_hours_revision: Annotated[int, Field(ge=0, le=200, strict=True)] = 0
    state: Literal["preview", "applied", "expired"]
    result: Evaluation | None = None


class History(ClosedModel):
    view: Literal["recent", "archived"] = "recent"
    events: list[Evaluation]
    next_start: int
    checked_at: datetime
