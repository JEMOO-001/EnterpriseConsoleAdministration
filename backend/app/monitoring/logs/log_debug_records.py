"""Validated private durable facts; no native paths, browser tokens or raw witnesses."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.monitoring.logs.log_debug_baseline import LogDebugSnapshot
from app.monitoring.logs.log_debug_identity import LogDebugSourceSnapshot
from app.monitoring.logs.log_debug_models import LogDebugSource

HexId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
SessionRef = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class LogDebugRecord(BaseModel):
    """Internal preview, dispatch intent or recheck obligation; never an API response."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    id: HexId
    portal: str = Field(min_length=1, max_length=512, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)
    session_ref: SessionRef = Field(repr=False, exclude=True)
    source: LogDebugSource
    baseline: LogDebugSnapshot
    identity: LogDebugSourceSnapshot
    captured_at: AwareDatetime
    created_at: AwareDatetime
    expires_at: AwareDatetime
    updated_at: AwareDatetime
    state: Literal[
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
    version: int = Field(ge=0, strict=True)
    restore_due_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def consistent_facts(self) -> "LogDebugRecord":
        if self.source != self.baseline.source or self.source != self.identity.source:
            raise ValueError("Logging snapshots must refer to one source.")
        if (self.state != "preview") != (self.restore_due_at is not None):
            raise ValueError("A consumed action requires its recovery deadline.")
        if self.expires_at <= self.created_at or self.updated_at < self.created_at:
            raise ValueError("Logging record timestamps are inconsistent.")
        return self


class LogDebugDispatchReceipt(BaseModel):
    """Private capability facts for completing one committed dispatch intent; never browser input."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    action_id: HexId
    portal: str = Field(min_length=1, max_length=512, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)
    session_ref: SessionRef = Field(repr=False, exclude=True)
    physical_key: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False)
    dispatch_version: int = Field(ge=1, strict=True)
