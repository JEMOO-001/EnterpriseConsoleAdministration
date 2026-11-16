"""Five allowlisted retained statistics for one completed private UTC hour."""

import math
from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, field_validator, model_validator

from app.monitoring.models import SourceKey
from app.monitoring.usage.rollup_models import (
    MAX_USAGE_VALUE,
    ReportReference,
    ResourceReference,
    RollupLimitation,
)

HourStatisticMetric = Literal[
    "RequestCount",
    "RequestsFailed",
    "RequestsTimedOut",
    "RequestMaxResponseTime",
    "ServiceRunningInstancesMax",
]
HourStatisticState = Literal[
    "complete", "partial", "not_retained", "invalid_evidence", "not_currently_visible"
]
HOUR_STATISTIC_METRICS: tuple[HourStatisticMetric, ...] = (
    "RequestCount",
    "RequestsFailed",
    "RequestsTimedOut",
    "RequestMaxResponseTime",
    "ServiceRunningInstancesMax",
)
HOUR_STATISTIC_UNITS = dict(
    zip(HOUR_STATISTIC_METRICS, ("requests", "requests", "requests", "seconds", "instances"), strict=True)
)
STATISTIC_UNITS = HOUR_STATISTIC_UNITS
SliceCount = Annotated[StrictInt, Field(ge=0, le=50000)]
CoveredSeconds = Annotated[float, Field(strict=True, ge=0, le=3600, allow_inf_nan=False)]


def statistics_utc(timestamp: datetime) -> datetime:
    if not isinstance(timestamp, datetime) or timestamp.utcoffset() != timedelta(0):
        raise ValueError("Hour statistics require aware UTC timestamps.")
    return timestamp


class HourStatisticsModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)


class UsageHourStatistic(HourStatisticsModel):
    metric: HourStatisticMetric
    unit: Literal["requests", "seconds", "instances"]
    aggregation: Literal["sum", "maximum"]
    state: HourStatisticState
    value: StrictInt | StrictFloat | None
    covered_seconds: CoveredSeconds | None
    native_slices: SliceCount | None
    missing_slices: SliceCount | None
    excluded_slices: SliceCount | None
    limitations: list[RollupLimitation] = Field(max_length=11)
    observed_at: datetime | None

    @field_validator("observed_at")
    @classmethod
    def observed_utc(cls, timestamp: datetime | None) -> datetime | None:
        return None if timestamp is None else statistics_utc(timestamp)

    @model_validator(mode="after")
    def evidenced_statistic(self) -> "UsageHourStatistic":
        expected_aggregation = "sum" if self.unit == "requests" else "maximum"
        if self.unit != HOUR_STATISTIC_UNITS[self.metric] or self.aggregation != expected_aggregation:
            raise ValueError("Hour statistics require the fixed metric unit and aggregation.")
        if self.value is not None and (
            not 0 <= self.value <= MAX_USAGE_VALUE
            or not math.isfinite(self.value)
            or self.unit != "seconds"
            and self.value != int(self.value)
        ):
            raise ValueError("Hour statistics require bounded finite metric values.")
        evidence = (
            self.covered_seconds,
            self.native_slices,
            self.missing_slices,
            self.excluded_slices,
            self.observed_at,
        )
        if self.state not in ("complete", "partial"):
            if self.value is not None or any(part is not None for part in evidence) or self.limitations:
                raise ValueError("Unavailable hour statistics must withhold all retained metadata.")
            return self
        if any(part is None for part in evidence) or len(set(self.limitations)) != len(self.limitations):
            raise ValueError("Evidenced hour statistics require complete, unique coverage metadata.")
        if (
            self.missing_slices > self.native_slices
            or self.excluded_slices > self.native_slices
            or self.covered_seconds > 0
            and self.native_slices == 0
            or self.value is not None
            and (self.covered_seconds == 0 or self.native_slices == 0)
        ):
            raise ValueError("Hour statistics coverage contradicts accepted observations.")
        if (
            (self.covered_seconds > 0 or self.value is not None)
            and (self.native_slices == self.missing_slices or self.native_slices == self.excluded_slices)
            or self.value is not None
            and any(
                limitation in self.limitations
                for limitation in ("numeric_bound_exceeded", "ambiguous_retained_bucket")
            )
        ):
            raise ValueError("Hour statistics cannot retain coverage or values without accepted evidence.")
        if (
            ("no_native_slices" in self.limitations) != (self.native_slices == 0)
            or ("missing_native_value" in self.limitations) != (self.missing_slices > 0)
            or ("uncovered_bucket_time" in self.limitations)
            != (self.native_slices > 0 and self.covered_seconds < 3600)
            or any(
                limitation in self.limitations
                for limitation in ("request_count_weight_missing", "zero_request_count_weight")
            )
        ):
            raise ValueError("Hour statistics limitations contradict their coverage.")
        complete = (
            self.value is not None
            and self.covered_seconds == 3600
            and self.native_slices > 0
            and self.missing_slices == self.excluded_slices == 0
            and not self.limitations
        )
        if (self.state == "complete") != complete:
            raise ValueError("Only a complete valid native bucket can be marked complete.")
        return self


class UsageHourStatistics(HourStatisticsModel):
    source: SourceKey
    report_ref: ReportReference
    resource_ref: ResourceReference
    hour_start: datetime
    hour_end: datetime
    source_checked_at: datetime
    checked_at: datetime
    continuity: Literal["unknown"] = "unknown"
    items: list[UsageHourStatistic] = Field(min_length=5, max_length=5)

    @field_validator("hour_start", "hour_end", "source_checked_at", "checked_at")
    @classmethod
    def utc_timestamps(cls, timestamp: datetime) -> datetime:
        return statistics_utc(timestamp)

    @model_validator(mode="after")
    def selected_hour(self) -> "UsageHourStatistics":
        if (
            self.hour_start.minute
            or self.hour_start.second
            or self.hour_start.microsecond
            or self.hour_end != self.hour_start + timedelta(hours=1)
            or self.hour_end > self.checked_at
            or not self.hour_end <= self.source_checked_at <= self.checked_at
            or tuple(statistic.metric for statistic in self.items) != HOUR_STATISTIC_METRICS
            or any(
                statistic.observed_at is not None
                and not self.hour_end <= statistic.observed_at <= self.checked_at
                for statistic in self.items
            )
        ):
            raise ValueError("Hour statistics require one completed hour and five ordered metrics.")
        return self
