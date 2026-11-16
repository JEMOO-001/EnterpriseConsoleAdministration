"""Private native-interval evidence and bounded service-usage rollup contracts."""

import math
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, field_validator, model_validator

from app.monitoring.models import SourceKey
from app.monitoring.usage.usage_models import UsageMetric
from app.monitoring.usage.usage_projection import METRICS

# This matches the reader's native numeric bound and stays exact in browser JSON.
MAX_USAGE_VALUE = 10**15
MAX_ROLLUP_BUCKETS = 4096
RollupResolution = Literal["five_minutes", "hourly"]
RollupLimitation = Literal[
    "no_native_slices",
    "unknown_slice_start",
    "interval_crosses_bucket",
    "overlapping_native_intervals",
    "missing_native_value",
    "incomplete_native_report",
    "uncovered_bucket_time",
    "request_count_weight_missing",
    "zero_request_count_weight",
    "numeric_bound_exceeded",
    "ambiguous_retained_bucket",
]
UsageUnit = Literal["requests", "instances", "seconds", "unverified"]
UsageValue = StrictInt | StrictFloat | None
ReportReference = Annotated[str, Field(pattern=r"^report-[a-f0-9]{16}$")]
ResourceReference = Annotated[str, Field(pattern=r"^resource-[a-f0-9]{16}$")]


def utc_time(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Usage evidence requires timezone-aware timestamps.")
    return value.astimezone(UTC)


class NativeUsageIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    source: SourceKey
    report_ref: ReportReference
    resource_ref: ResourceReference
    metric: UsageMetric
    unit: UsageUnit


class NativeUsageSlice(NativeUsageIdentity):
    """Start is evidenced only by a preceding ending in the same native report."""

    start_at: datetime | None
    end_at: datetime
    observed_at: datetime
    value: UsageValue
    missing: Literal["not_reported", "invalid_value", "invalid_unit", "ambiguous_observation"] | None = None
    report_complete: bool

    @field_validator("start_at", "end_at", "observed_at")
    @classmethod
    def normalize_time(cls, value: datetime | None) -> datetime | None:
        return utc_time(value) if value is not None else None

    @model_validator(mode="after")
    def evidenced_slice(self) -> "NativeUsageSlice":
        if self.start_at is not None and self.start_at >= self.end_at:
            raise ValueError("Native usage intervals must increase.")
        if self.value is not None:
            if self.unit != METRICS[self.metric]:
                raise ValueError("Native usage values require a verified metric unit.")
            if not 0 <= self.value <= MAX_USAGE_VALUE or not math.isfinite(self.value):
                raise ValueError("Native usage values exceed the supported numeric bound.")
            if self.metric in (
                "RequestCount",
                "RequestsFailed",
                "RequestsTimedOut",
                "ServiceRunningInstancesMax",
            ):
                if self.value != int(self.value):
                    raise ValueError("Native count and instance values must be integral.")
            if self.missing is not None:
                raise ValueError("Reported values cannot also be marked missing.")
        elif self.missing is None:
            raise ValueError("Missing usage values require an explicit reason.")
        return self


class UsageRollupBucket(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    start_at: datetime
    end_at: datetime
    # A partial sum/max describes accepted observations only; complete is required
    # before interpreting it as the whole bucket. Averages require every weight.
    value: UsageValue
    complete: bool
    covered_seconds: float = Field(ge=0, le=3600)
    native_slices: int = Field(ge=0, le=50000)
    missing_slices: int = Field(ge=0, le=50000)
    excluded_slices: int = Field(ge=0, le=50000)
    limitations: list[RollupLimitation]


class UsageRollupReport(NativeUsageIdentity):
    resolution: RollupResolution
    from_time: datetime
    to_time: datetime
    complete: bool
    buckets: list[UsageRollupBucket] = Field(max_length=MAX_ROLLUP_BUCKETS)
    interpretation: list[str] = Field(
        default_factory=lambda: [
            "Buckets use UTC and only whole, disjoint native intervals that fit within the bucket.",
            "Partial sums and maxima describe observed intervals, not unobserved bucket time; missing is never zero.",
            "Repeated report collections replace the same native slice; their values are never added together.",
            "Requested report intervals do not establish native widths; the first reported ending has an unknown start.",
            "Average response time requires matching request-count weights for the same native intervals.",
            "Maximum running instances remain a sampled maximum, not average utilization or saturation.",
        ]
    )
