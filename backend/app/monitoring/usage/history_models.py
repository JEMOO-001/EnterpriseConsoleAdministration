"""Bounded private history queries and honest retention coverage."""

from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.monitoring.models import SourceKey
from app.monitoring.usage.rollup_models import (
    MAX_ROLLUP_BUCKETS,
    NativeUsageIdentity,
    ReportReference,
    ResourceReference,
    RollupResolution,
    UsageRollupReport,
    utc_time,
)
from app.monitoring.usage.usage_models import UsageMetric


class UsageHistoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    source: SourceKey
    report_ref: ReportReference
    resource_ref: ResourceReference
    metric: UsageMetric
    resolution: RollupResolution
    from_time: datetime
    to_time: datetime

    @field_validator("from_time", "to_time")
    @classmethod
    def timestamps(cls, value: datetime) -> datetime:
        return utc_time(value)

    @model_validator(mode="after")
    def aligned_window(self):
        minutes = 5 if self.resolution == "five_minutes" else 60
        for value in (self.from_time, self.to_time):
            if value.minute % minutes or value.second or value.microsecond:
                raise ValueError("History bounds must align to UTC bucket boundaries.")
        if (
            not timedelta(0)
            < self.to_time - self.from_time
            <= timedelta(minutes=minutes * MAX_ROLLUP_BUCKETS)
        ):
            raise ValueError("History windows require between one and 4096 UTC buckets.")
        return self


class UsageHistoryIdentity(NativeUsageIdentity):
    observed_at: datetime


class UsageHistoryPolicy(BaseModel):
    raw_days: int = 14
    bucket_days: int = 365
    max_query_buckets: int = MAX_ROLLUP_BUCKETS
    max_materialized_buckets_per_series_read: int = MAX_ROLLUP_BUCKETS
    actor_series_cap: int
    portal_series_cap: int
    actor_native_slice_cap: int
    portal_native_slice_cap: int
    actor_bucket_cap: int
    portal_bucket_cap: int


class UsageHistoryCatalog(BaseModel):
    source: SourceKey
    report_ref: ReportReference
    source_checked_at: datetime
    identities: list[UsageHistoryIdentity] = Field(max_length=40)
    policy: UsageHistoryPolicy
    limitations: list[str]


class UsageHistoryReport(UsageRollupReport):
    observed_at: datetime | None
    source_checked_at: datetime | None = None
    policy: UsageHistoryPolicy
    limitations: list[str]
