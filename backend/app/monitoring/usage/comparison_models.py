"""One private completed UTC hour and twelve retained weekly comparison slots."""

import re
from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.monitoring.models import SourceKey
from app.monitoring.usage.rollup_models import MAX_USAGE_VALUE, ReportReference, ResourceReference, utc_time

PRIOR_WEEKS = 12
MINIMUM_SAMPLES = 5
MAX_PERCENT_DIFFERENCE = 10**15
ComparisonReason = Literal[
    "eligible",
    "not_retained",
    "invalid_retained_evidence",
    "incomplete_hour",
    "invalid_interval",
    "invalid_capture_time",
    "invalid_value",
    "unverified_unit",
    "before_declared_boundary",
]
BaselineAvailability = Literal["available", "insufficient_history", "numeric_precision_unavailable"]
ComparisonAvailability = Literal[
    "available", "selected_hour_unavailable", "insufficient_history", "numeric_precision_unavailable"
]
PercentUnavailableReason = Literal[
    "zero_baseline", "selected_hour_unavailable", "insufficient_history", "numeric_precision_unavailable"
]
SecondsValue = Annotated[float, Field(strict=True, ge=0, le=MAX_USAGE_VALUE)]


class ComparisonModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class UsageComparisonRequest(ComparisonModel):
    source: SourceKey
    report_ref: ReportReference
    resource_ref: ResourceReference
    hour_start: datetime
    baseline_since: datetime | None = None

    @field_validator("hour_start", mode="before")
    @classmethod
    def supported_timestamp(cls, value: object) -> object:
        if not isinstance(value, (str, datetime)) or isinstance(value, str) and len(value) > 40:
            raise ValueError("Comparison hours require an aware timestamp.")
        return value

    @field_validator("hour_start")
    @classmethod
    def timestamp(cls, value: datetime) -> datetime:
        try:
            return utc_time(value)
        except (OverflowError, ValueError):
            raise ValueError("Comparison hours require a supported aware UTC timestamp.") from None

    @field_validator("baseline_since", mode="before")
    @classmethod
    def supported_boundary(cls, value: object) -> object:
        if value is None:
            return value
        cls.supported_timestamp(value)
        if (
            isinstance(value, str)
            and re.fullmatch(
                r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:[Zz]|[+-]\d{2}:\d{2})",
                value,
            )
            is None
        ):
            raise ValueError(
                "Declared baseline boundaries require an aware ISO timestamp at microsecond precision."
            )
        return value

    @field_validator("baseline_since")
    @classmethod
    def boundary_timestamp(cls, value: datetime | None) -> datetime | None:
        return None if value is None else cls.timestamp(value)

    @model_validator(mode="after")
    def aligned_hour(self) -> "UsageComparisonRequest":
        if self.hour_start.minute or self.hour_start.second or self.hour_start.microsecond:
            raise ValueError("Comparison hours must align to UTC hour boundaries.")
        if self.baseline_since is not None and self.baseline_since > self.hour_start:
            raise ValueError("The declared baseline boundary must not follow the selected hour beginning.")
        try:
            self.hour_start - timedelta(weeks=PRIOR_WEEKS)
            self.hour_start + timedelta(hours=1)
        except OverflowError:
            raise ValueError("Comparison hours exceed supported timestamp bounds.") from None
        return self


class ComparisonHour(ComparisonModel):
    start_at: AwareDatetime
    end_at: AwareDatetime
    observed_at: AwareDatetime | None
    value_seconds: SecondsValue | None
    eligible: bool
    reason: ComparisonReason


class HourlyAverageBaseline(ComparisonModel):
    availability: BaselineAvailability
    minimum_samples: Literal[5] = MINIMUM_SAMPLES
    prior_week_limit: Literal[12] = PRIOR_WEEKS
    candidate_count: Literal[12] = PRIOR_WEEKS
    sample_count: Annotated[int, Field(strict=True, ge=0, le=PRIOR_WEEKS)]
    excluded_count: Annotated[int, Field(strict=True, ge=0, le=PRIOR_WEEKS)]
    median_seconds: SecondsValue | None


class UsageComparisonReport(ComparisonModel):
    source: SourceKey
    report_ref: ReportReference
    resource_ref: ResourceReference
    metric: Literal["RequestAvgResponseTime"] = "RequestAvgResponseTime"
    unit: Literal["seconds"] = "seconds"
    resolution: Literal["hourly"] = "hourly"
    hour_start: AwareDatetime
    hour_end: AwareDatetime
    source_checked_at: AwareDatetime
    baseline_since: AwareDatetime | None = None
    boundary_basis: Literal["not_supplied", "operator_declared"] = "not_supplied"
    selected: ComparisonHour
    prior_hours: Annotated[list[ComparisonHour], Field(min_length=PRIOR_WEEKS, max_length=PRIOR_WEEKS)]
    baseline: HourlyAverageBaseline
    comparison_availability: ComparisonAvailability
    absolute_difference_seconds: SecondsValue | None
    percent_difference: (
        Annotated[float, Field(strict=True, ge=-MAX_PERCENT_DIFFERENCE, le=MAX_PERCENT_DIFFERENCE)] | None
    )
    percent_unavailable_reason: PercentUnavailableReason | None
    continuity: Literal["unknown"] = "unknown"
    interpretation: list[str] = Field(
        default_factory=lambda: [
            "Only complete retained native hourly average-response values in seconds are compared for this exact account, configured source, report and resource.",
            "The twelve preceding weekly slots match the selected UTC weekday and hour; at least five eligible distinct hours are required. The median uses the middle value, or the midpoint of the two middle values.",
            "These are hourly averages weighted by matching native request-count intervals when materialized, not request-level percentiles or a pooled mean across historical hours.",
            "Capture dates are retrospective: earlier native periods may have been captured or corrected later, and these values are not proven to have been known when the selected hour occurred.",
            "An optional operator-declared baseline boundary excludes prior weekly slots beginning before it, including straddling hours. The boundary is a comparison choice, not verified native restart, deployment or statistics-reset evidence.",
            "Report-definition, statistics-reset and service lifecycle continuity are unknown. A selected native resource may be a service, folder or entire site.",
            "Missing, partial, coarse, expired or evicted hours remain unavailable; no intervals are split, interpolated or treated as zero.",
            "Absolute difference is a magnitude; percentage difference is signed and unavailable for a zero baseline or unsupported numerical precision. No anomaly, health verdict, saturation or cause is established.",
        ]
    )

    @model_validator(mode="after")
    def declared_boundary_basis(self) -> "UsageComparisonReport":
        expected = "not_supplied" if self.baseline_since is None else "operator_declared"
        if self.boundary_basis != expected:
            raise ValueError("The declared baseline boundary and its basis must agree.")
        return self
