"""Transient, allowlisted native logging settings; upstream paths are never DTOs."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.inventory.models import Observation
from app.monitoring.models import SourceRequest

LogLevel = Literal["OFF", "SEVERE", "WARNING", "INFO", "FINE", "VERBOSE", "DEBUG"]
SettingState = Literal["reported", "missing", "invalid"]
SettingInteger = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]


class LogSettingsRequest(SourceRequest):
    """One configured source; no caller-owned endpoint or settings are accepted."""


class LogLevelEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: SettingState = "missing"
    value: LogLevel | None = None


class IntegerSettingEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: SettingState = "missing"
    value: SettingInteger | None = None


class ErrorReportCountEvidence(IntegerSettingEvidence):
    state: Literal["reported", "missing", "invalid", "not_applicable"] = "missing"


class LogSettingsSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    checked_at: datetime
    outcome: Literal["read", "unavailable"] = "unavailable"
    log_level: LogLevelEvidence = Field(default_factory=LogLevelEvidence)
    max_log_file_age_days: IntegerSettingEvidence = Field(default_factory=IntegerSettingEvidence)
    max_error_reports_count: ErrorReportCountEvidence = Field(default_factory=ErrorReportCountEvidence)
    observations: list[Observation] = Field(default_factory=list)
    limitations: list[str] = Field(
        default_factory=lambda: [
            "This is one current settings read, not logging history or an event-coverage guarantee.",
            "Missing or invalid values remain unknown; no native defaults are inferred.",
            "Directory paths and raw settings are withheld. No logging settings were changed.",
        ]
    )
