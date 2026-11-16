"""Closed local quiet-hours intents; no native action or delivery target is accepted."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from app.alerts.models import ClosedModel, Probe, QuietHoursRule, RecordId

Action = Literal["set", "clear"]
TIME_PATTERN = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class QuietHoursRequest(ClosedModel):
    probe: Probe
    # Stored rule revision read before this change; 0 when no rule is stored yet.
    revision: Annotated[int, Field(ge=0, le=200, strict=True)] = 0
    action: Action
    days: list[Annotated[int, Field(ge=0, le=6, strict=True)]] | None = Field(
        default=None, min_length=1, max_length=7
    )
    starts_at: Annotated[str, Field(pattern=TIME_PATTERN, strict=True)] | None = None
    ends_at: Annotated[str, Field(pattern=TIME_PATTERN, strict=True)] | None = None

    @field_validator("days")
    @classmethod
    def distinct_days(cls, value):
        if value is not None:
            if len(set(value)) != len(value):
                raise ValueError("Use each weekday at most once.")
            return sorted(value)
        return value

    @model_validator(mode="after")
    def exact_action(self):
        if self.action == "set":
            if self.days is None or self.starts_at is None or self.ends_at is None:
                raise ValueError("Use complete days and start/end times to set quiet hours.")
            if self.starts_at == self.ends_at:
                raise ValueError("Start and end times must differ; a full-day rule is not allowed.")
        elif any(value is not None for value in (self.days, self.starts_at, self.ends_at)):
            raise ValueError("Choose only the stored rule to clear.")
        return self


class QuietHoursResult(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Annotated[int, Field(ge=0, le=200, strict=True)]
    action: Action
    changed_at: AwareDatetime
    rule: QuietHoursRule | None = None


class QuietHoursPreview(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Annotated[int, Field(ge=0, le=200, strict=True)]
    action: Action
    created_at: AwareDatetime
    expires_at: AwareDatetime
    rule: QuietHoursRule | None = None
    state: Literal["preview", "applied", "expired"] = "preview"
    result: QuietHoursResult | None = None
