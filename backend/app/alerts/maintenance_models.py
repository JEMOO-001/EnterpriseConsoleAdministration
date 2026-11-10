"""Closed local maintenance intents; no native action or delivery target is accepted."""

from datetime import timezone
from typing import Literal

from pydantic import AwareDatetime, field_validator, model_validator

from app.alerts.models import ClosedModel, MaintenanceWindow, Probe, RecordId, Revision

Action = Literal["schedule", "cancel"]


class MaintenanceRequest(ClosedModel):
    probe: Probe
    revision: Revision
    maintenance_revision: Revision
    action: Action
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    reason: Literal["planned_work", "upgrade", "investigation"] | None = None
    window_id: RecordId | None = None

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def textual_time(cls, value):
        if value is not None and not isinstance(value, str):
            raise ValueError("Use an aware ISO time.")
        return value

    @field_validator("starts_at", "ends_at")
    @classmethod
    def utc_time(cls, value):
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode="after")
    def exact_action(self):
        if self.action == "schedule":
            if (
                self.starts_at is None
                or self.ends_at is None
                or self.reason is None
                or self.window_id is not None
            ):
                raise ValueError("Use a complete bounded schedule.")
        elif self.window_id is None or any(
            value is not None for value in (self.starts_at, self.ends_at, self.reason)
        ):
            raise ValueError("Choose only the current window to cancel.")
        return self


class MaintenanceResult(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Revision
    maintenance_revision: Revision
    action: Action
    changed_at: AwareDatetime
    window: MaintenanceWindow


class MaintenancePreview(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Revision
    maintenance_revision: Revision
    action: Action
    created_at: AwareDatetime
    expires_at: AwareDatetime
    window: MaintenanceWindow
    state: Literal["preview", "applied", "expired"] = "preview"
    result: MaintenanceResult | None = None
