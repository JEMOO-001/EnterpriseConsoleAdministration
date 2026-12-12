"""A complete retained request-weighted average for one resource and UTC hour."""

from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.monitoring.metrics.hour_statistics_models import HourStatisticsModel, statistics_utc
from app.monitoring.usage.rollup_models import MAX_USAGE_VALUE

ResourceAverageReason = Literal[
    "eligible",
    "not_retained",
    "invalid_retained_evidence",
    "incomplete_hour",
    "invalid_interval",
    "invalid_capture_time",
    "invalid_value",
    "unverified_unit",
]


class ResourceAverageHour(HourStatisticsModel):
    metric: Literal["RequestAvgResponseTime"] = "RequestAvgResponseTime"
    unit: Literal["seconds"] = "seconds"
    aggregation: Literal["request_weighted_mean"] = "request_weighted_mean"
    start_at: datetime
    end_at: datetime
    observed_at: datetime | None
    value_seconds: Annotated[float, Field(ge=0, le=MAX_USAGE_VALUE, allow_inf_nan=False)] | None
    eligible: bool
    reason: ResourceAverageReason

    @field_validator("start_at", "end_at", "observed_at")
    @classmethod
    def utc_timestamps(cls, value: datetime | None) -> datetime | None:
        return None if value is None else statistics_utc(value)

    @model_validator(mode="after")
    def complete_retained_average(self) -> "ResourceAverageHour":
        if (
            self.start_at.minute
            or self.start_at.second
            or self.start_at.microsecond
            or self.end_at != self.start_at + timedelta(hours=1)
            or self.observed_at is not None
            and self.observed_at < self.end_at
        ):
            raise ValueError("A retained average requires one aligned UTC hour and a later observation.")
        if (
            self.eligible != (self.reason == "eligible")
            or (self.value_seconds is not None) != self.eligible
            or self.eligible
            and self.observed_at is None
            or self.reason not in ("eligible", "incomplete_hour")
            and self.observed_at is not None
        ):
            raise ValueError("Only a complete retained weighted average can carry a value.")
        return self
