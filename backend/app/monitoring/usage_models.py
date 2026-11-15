"""Private existing-report contracts with explicit native value and time semantics."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.config_models import UsageQuery as UsageQuery
from app.inventory.models import Observation

UsageMetric = Literal[
    "RequestCount",
    "RequestsFailed",
    "RequestsTimedOut",
    "RequestMaxResponseTime",
    "RequestAvgResponseTime",
    "ServiceRunningInstancesMax",
]
ReportPeriod = Literal["LAST_DAY", "LAST_WEEK", "LAST_MONTH", "CUSTOM", "unverified"]


class ReportDescriptor(BaseModel):
    report_ref: str
    period: ReportPeriod
    metrics: list[UsageMetric] = Field(default_factory=list)
    requested_interval_minutes: int | None = None


class ReportCatalog(BaseModel):
    target: str
    checked_at: datetime
    complete: bool = False
    reports: list[ReportDescriptor] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class UsagePoint(BaseModel):
    # The source timestamp marks the END of a slice. No unverified start or
    # request rate is inferred from the report's requested interval.
    end_at: datetime
    value: float | None
    missing: Literal["not_reported", "invalid_value"] | None = None


class UsageSeries(BaseModel):
    resource_ref: str
    metric: UsageMetric
    unit: Literal["requests", "instances", "seconds", "unverified"]
    points: list[UsagePoint]


class UsageReportResult(BaseModel):
    retained_id: str | None = None
    # Backend-only canonical configured target identity; never a browser selector.
    history_source_ref: Annotated[str | None, Field(pattern=r"^[a-f0-9]{64}$")] = Field(
        default=None, exclude=True, repr=False
    )
    target: str
    checked_at: datetime
    report: ReportDescriptor | None = None
    complete: bool = False
    series: list[UsageSeries] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    interpretation: list[str] = Field(
        default_factory=lambda: [
            "Values describe the existing report period; no report was created or changed.",
            "Timestamps mark slice endings. A requested interval may be overridden by site sampling settings.",
            "Null values mean unavailable or unlogged data, never zero requests.",
            "Response-time values retain their native numbers in seconds, as documented by Esri's usage-report query example and Enterprise 11.4 Manager.",
            "Maximum running instances are sampled maxima, not average utilization or a saturation diagnosis.",
            "Timeout and maximum-running-instance metrics do not apply to hosted feature services.",
        ]
    )
