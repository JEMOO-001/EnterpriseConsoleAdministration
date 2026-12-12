"""Owner-private recorded logging events; no native state or causal conclusion."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.monitoring.logs.log_debug_models import LogDebugSource
from app.monitoring.logs.log_debug_records import HexId

CHANGE_SELECTION_NOTE = (
    "This completed UTC hour selects recorded Console event timestamps, not the time a native "
    "settings change was proved to occur."
)
CHANGE_COVERAGE_NOTE = (
    "Only this signed-in operator's private Console records are shown. Other operators and changes "
    "outside Console are excluded; empty or populated results do not establish complete coverage."
)
CHANGE_ASSOCIATION_NOTE = (
    "Source aliases are displayed as recorded. Association with a current physical target or the "
    "selected service is not established, including when an alias has been reused."
)
CHANGE_INTERPRETATION_NOTE = (
    "Reservation, dispatch intent, request outcome and observed evidence are distinct. Reported "
    "requests do not prove a native settings change; unknown attempts remain unknown. This history "
    "does not settle an action, authorize a change or establish the cause of a slowdown."
)

LoggingChangeStage = Literal[
    "baseline_confirmed",
    "baseline_unsettled",
    "fine_confirmed",
    "source_conflict",
    "level_conflict",
    "settings_conflict",
    "reported",
    "refused",
    "unknown",
    "restore_reported",
    "restore_refused",
    "restore_unknown",
    "restore_claimed",
    "restore_check_failed",
    "restore_manual_required",
    "reserved",
    "dispatching",
    "restore_dispatching",
    "reservation_abandoned",
]


class LoggingChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    hour_start: AwareDatetime

    @field_validator("hour_start")
    @classmethod
    def aligned_utc_hour(cls, value: datetime) -> datetime:
        if value.utcoffset() != timedelta(0) or value.minute or value.second or value.microsecond:
            raise ValueError("Choose an aligned UTC change hour.")
        return value.astimezone(UTC)


def completed_change_hour(query: LoggingChangeRequest, now: datetime) -> LoggingChangeRequest:
    """Copied and constructed models are not trusted admission evidence."""
    try:
        if not isinstance(query, LoggingChangeRequest):
            raise ValueError("A typed logging change selection is required.")
        query = LoggingChangeRequest.model_validate(query.model_dump(warnings=False))
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timedelta(0)
            or query.hour_start + timedelta(hours=1) > now
            or query.hour_start < now - timedelta(days=90)
        ):
            raise ValueError("The change hour must be complete and retained.")
        return query
    except (ValidationError, ValueError, TypeError, OverflowError, AttributeError):
        raise ValueError(
            "Choose a completed aligned UTC logging change hour within the last 90 days."
        ) from None


class ChangeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)


class LoggingChangeEvent(ChangeModel):
    id: HexId
    action_id: HexId
    source: LogDebugSource
    stage: LoggingChangeStage
    recorded_at: AwareDatetime


class LoggingChangeHistory(ChangeModel):
    hour_start: AwareDatetime
    hour_end: AwareDatetime
    checked_at: AwareDatetime
    events: list[LoggingChangeEvent] = Field(default_factory=list, max_length=200)
    truncated: bool
    target_association: Literal["not_established"] = "not_established"
    coverage: Literal["not_established"] = "not_established"
    interpretation: tuple[
        Literal[CHANGE_SELECTION_NOTE],
        Literal[CHANGE_COVERAGE_NOTE],
        Literal[CHANGE_ASSOCIATION_NOTE],
        Literal[CHANGE_INTERPRETATION_NOTE],
    ] = (
        CHANGE_SELECTION_NOTE,
        CHANGE_COVERAGE_NOTE,
        CHANGE_ASSOCIATION_NOTE,
        CHANGE_INTERPRETATION_NOTE,
    )
