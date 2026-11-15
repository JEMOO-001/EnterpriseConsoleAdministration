"""Closed contracts for one item's unified investigation timeline.

One chronological assembly of the signed-in operator's own retained records
for one 32-hex item: Console trace steps that target the item, plus
Portal-wide alert evaluations, maintenance change markers, failed-job
notices and operator incidents linked to those evaluations in the same
window. Only the trace steps are evidence about the item; every other entry
is labelled Portal-wide context, never an item verdict or a cause.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from unicodedata import category

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.alerts.models import ClosedModel, RecordId

MAX_TIMELINE_WINDOW = timedelta(days=7)
TIMELINE_RETENTION = timedelta(days=30)
MAX_TIMELINE_ENTRIES = 100
TRACE_STEP_LIMIT = 50
EVALUATION_LIMIT = 25
MAINTENANCE_LIMIT = 25
JOB_FAILURE_LIMIT = 25
INCIDENT_LIMIT = 25

PORTAL_WIDE_NOTE = (
    "Alert evaluations, maintenance windows and failed-job notices are Portal-wide Console context "
    "for the window; they are not evidence about this item and do not establish a cause."
)
RETENTION_NOTE = (
    "Each source keeps its own bounded retention; records older than that retention may have been "
    "pruned, so an empty timeline does not establish that nothing happened."
)
UNVERIFIED_NOTE = "Some retained records could not be verified and were excluded from the timeline."
TRACE_START_NOTE = "Trace steps without a recorded start time are placed at their trace start time."

KNOWN_LIMITATIONS = (PORTAL_WIDE_NOTE, RETENTION_NOTE, UNVERIFIED_NOTE, TRACE_START_NOTE)

TimelineEntryKind = Literal[
    "console_trace_step",
    "alert_evaluation",
    "maintenance_window",
    "job_failure",
    "incident_record",
]
TimelineAssociation = Literal["item_target", "portal_wide", "via_alert_evaluation"]
TimelineTimeBasis = Literal[
    "step_started_at",
    "trace_started_at",
    "evaluated_at",
    "changed_at",
    "finished_at",
]

# Deterministic order for entries that share one timestamp.
KIND_ORDER: dict[TimelineEntryKind, int] = {
    "maintenance_window": 0,
    "alert_evaluation": 1,
    "job_failure": 2,
    "incident_record": 3,
    "console_trace_step": 4,
}


def completed_timeline_window(since: datetime, until: datetime, now: datetime) -> tuple[datetime, datetime]:
    """Revalidate a copied or constructed window at every admission after a possible wait."""
    try:
        if (
            not isinstance(since, datetime)
            or not isinstance(until, datetime)
            or not isinstance(now, datetime)
            or since.tzinfo is None
            or until.tzinfo is None
            or now.tzinfo is None
            or since.utcoffset() != timedelta(0)
            or until.utcoffset() != timedelta(0)
            or now.utcoffset() != timedelta(0)
        ):
            raise ValueError("A timeline window requires aware UTC timestamps.")
        since, until, now = since.astimezone(UTC), until.astimezone(UTC), now.astimezone(UTC)
        if not since < until <= now:
            raise ValueError("A timeline window must end at or before now and start before it ends.")
        if until - since > MAX_TIMELINE_WINDOW:
            raise ValueError("A timeline window covers at most 7 days.")
        if since < now - TIMELINE_RETENTION:
            raise ValueError("A timeline window starts within the last 30 days.")
        return since, until
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Choose a completed UTC window of at most 7 days within the last 30 days.") from None


def _plain(value: str) -> str:
    result = value.strip()
    if not result or any(category(char) in ("Cc", "Cf", "Cs") for char in value):
        raise ValueError("Timeline text requires nonempty plain text without hidden control characters.")
    return result


class TimelineEntry(ClosedModel):
    kind: TimelineEntryKind
    at: AwareDatetime
    association: TimelineAssociation
    time_basis: TimelineTimeBasis
    ref_id: RecordId
    summary: Annotated[str, Field(min_length=1, max_length=200)]
    detail: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    probe: Literal["portal", "sharing"] | None = None
    outcome: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    status: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    operation: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    step_name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    trace_id: RecordId | None = None
    reason: Literal["planned_work", "upgrade", "investigation"] | None = None
    window_start: AwareDatetime | None = None
    window_end: AwareDatetime | None = None

    @field_validator("at", "window_start", "window_end")
    @classmethod
    def utc_time(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.utcoffset() != timedelta(0):
            raise ValueError("Timeline timestamps require aware UTC values.")
        return value.astimezone(UTC)

    @field_validator("summary", "detail")
    @classmethod
    def plain_text(cls, value: str | None) -> str | None:
        return None if value is None else _plain(value)

    @model_validator(mode="after")
    def coherent(self) -> "TimelineEntry":
        if (self.window_start is None) != (self.window_end is None):
            raise ValueError("A maintenance entry requires both window bounds.")
        if self.window_start is not None and not self.window_start < self.window_end:
            raise ValueError("A maintenance window must end after it starts.")
        if self.kind == "console_trace_step" and (self.trace_id is None or self.step_name is None):
            raise ValueError("A trace-step entry requires its trace and step name.")
        if self.kind == "maintenance_window" and (
            self.reason is None or self.window_start is None or self.status is None
        ):
            raise ValueError("A maintenance entry requires its reason, window and action.")
        return self


class TimelineCounts(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    console_trace_step: Annotated[int, Field(ge=0)] = 0
    alert_evaluation: Annotated[int, Field(ge=0)] = 0
    maintenance_window: Annotated[int, Field(ge=0)] = 0
    job_failure: Annotated[int, Field(ge=0)] = 0
    incident_record: Annotated[int, Field(ge=0)] = 0


class InvestigationTimeline(ClosedModel):
    item_id: RecordId
    since: AwareDatetime
    until: AwareDatetime
    entries: list[TimelineEntry] = Field(max_length=MAX_TIMELINE_ENTRIES)
    counts: TimelineCounts = Field(default_factory=TimelineCounts)
    limited: bool = False
    limitations: list[str] = Field(max_length=6)
    checked_at: AwareDatetime

    @field_validator("since", "until", "checked_at")
    @classmethod
    def utc_time(cls, value: datetime) -> datetime:
        if value.utcoffset() != timedelta(0):
            raise ValueError("Timeline timestamps require aware UTC values.")
        return value.astimezone(UTC)

    @field_validator("limitations")
    @classmethod
    def known_limitations(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(note not in KNOWN_LIMITATIONS for note in value):
            raise ValueError("Timeline limitations use only the fixed recorded notes.")
        return value

    @model_validator(mode="after")
    def coherent(self) -> "InvestigationTimeline":
        if not self.since < self.until:
            raise ValueError("A timeline window must start before it ends.")
        if self.checked_at < self.until:
            raise ValueError("A timeline cannot be checked before its window ends.")
        keys = [(entry.at, KIND_ORDER[entry.kind], entry.ref_id) for entry in self.entries]
        if keys != sorted(keys):
            raise ValueError("Timeline entries require chronological order.")
        counted = TimelineCounts(
            **{kind: sum(1 for entry in self.entries if entry.kind == kind) for kind in KIND_ORDER}
        )
        if counted != self.counts:
            raise ValueError("Timeline counts must match the returned entries.")
        return self
