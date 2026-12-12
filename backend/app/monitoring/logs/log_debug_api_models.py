"""Explicit path-free browser contracts for the fixed temporary logging workflow."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.monitoring.logs.log_debug_models import LogDebugSource
from app.monitoring.logs.log_debug_records import HexId, LogDebugRecord
from app.monitoring.logs.log_debug_recovery_checks import LogDebugCheckBlock
from app.monitoring.logs.log_settings_models import LogLevel, SettingInteger

AttemptCertainty = Literal["not_started", "unrecorded", "reported", "refused", "unknown"]
EvidenceCode = Literal[
    "baseline_confirmed",
    "baseline_unsettled",
    "fine_confirmed",
    "source_conflict",
    "level_conflict",
    "settings_conflict",
]
ActionState = Literal[
    "preview",
    "reserved",
    "dispatching",
    "needs_recheck",
    "active",
    "conflict",
    "restored",
    "restoring",
    "restore_recheck",
    "not_applied",
]


class LogDebugPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)
    source: LogDebugSource


class LogDebugEmptyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)


class LogDebugPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    id: HexId
    source: LogDebugSource
    captured_at: AwareDatetime
    created_at: AwareDatetime
    expires_at: AwareDatetime
    previous_level: LogLevel
    requested_level: Literal["FINE"] = "FINE"
    window_seconds: Literal[900] = 900
    max_log_file_age_days: SettingInteger
    max_error_reports_count: SettingInteger | None
    directory_preserved: Literal[True] = True
    restoration_required: Literal[True] = True
    impact: Literal["Portal-wide logging change", "Server-site-wide logging change"]

    @classmethod
    def from_private(cls, record: LogDebugRecord) -> "LogDebugPreviewResponse":
        if not isinstance(record, LogDebugRecord) or record.state != "preview":
            raise ValueError("A current private preview is required.")
        return cls(
            id=record.id,
            source=record.source,
            captured_at=record.captured_at,
            created_at=record.created_at,
            expires_at=record.expires_at,
            previous_level=record.baseline.previous_level,
            max_log_file_age_days=record.baseline.max_log_file_age_days,
            max_error_reports_count=record.baseline.max_error_reports_count,
            impact="Portal-wide logging change"
            if record.source == "Portal"
            else "Server-site-wide logging change",
        )


class LogDebugActionStatus(BaseModel):
    """Stored observations, never native proof or another permission to dispatch.

    Unrecorded means a pending or interrupted attempt, not a known failed request.
    Its elapsed restoration deadline can require attention without settling it.
    next_check_at is actionable scheduling evidence only; an ineligible older
    budget requires attention without inventing a stored block reason.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    id: HexId
    source: LogDebugSource
    state: ActionState
    captured_at: AwareDatetime
    created_at: AwareDatetime
    expires_at: AwareDatetime
    updated_at: AwareDatetime
    previous_level: LogLevel
    requested_level: Literal["FINE"] = "FINE"
    restore_due_at: AwareDatetime | None
    overdue: bool
    original_attempt: AttemptCertainty
    restoration_attempt: AttemptCertainty
    evidence_code: EvidenceCode | None
    evidence_at: AwareDatetime | None
    current_level: LogLevel | None
    manual_required: bool
    recovery_failure_count: int = Field(ge=0, le=3, strict=True)
    next_check_at: AwareDatetime | None
    recovery_block_reason: LogDebugCheckBlock | None
