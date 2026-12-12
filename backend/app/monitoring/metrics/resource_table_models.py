"""Bounded current-resource rows for one private, completed retained UTC hour."""

import re
from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field, TypeAdapter, ValidationError, field_validator, model_validator

from app.monitoring.metrics.hour_statistics import STATISTICS_DAYS
from app.monitoring.metrics.hour_statistics_models import (
    STATISTIC_UNITS,
    HourStatisticsModel,
    UsageHourStatistics,
    statistics_utc,
)
from app.monitoring.metrics.resource_average_models import ResourceAverageHour
from app.monitoring.models import SourceKey
from app.monitoring.usage.rollup_models import ReportReference, ResourceReference

MAX_RESOURCE_PAIRS = 40
MAX_RESOURCE_ROWS = 40
RESOURCE_METRIC_UNITS = STATISTIC_UNITS | {"RequestAvgResponseTime": "seconds"}
_RESOURCE_REFERENCE = TypeAdapter(ResourceReference)
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:[Zz]|[+-]\d{2}:\d{2})")


class UsageResourceHourRequest(HourStatisticsModel):
    source: SourceKey
    report_ref: ReportReference
    hour_start: datetime = Field(strict=False)

    @field_validator("hour_start", mode="before")
    @classmethod
    def supported_timestamp(cls, value: object) -> object:
        if (
            not isinstance(value, (str, datetime))
            or isinstance(value, str)
            and (len(value) > 40 or _TIMESTAMP.fullmatch(value) is None)
        ):
            raise ValueError("Resource hours require an aware ISO UTC timestamp.")
        return value

    @field_validator("hour_start")
    @classmethod
    def aligned_utc(cls, value: datetime) -> datetime:
        value = statistics_utc(value)
        if value.minute or value.second or value.microsecond:
            raise ValueError("Resource hours must align to UTC hour boundaries.")
        return value


def completed_resource_hour_request(
    query: UsageResourceHourRequest, now: datetime
) -> UsageResourceHourRequest:
    """Revalidate copied/constructed inputs at every asynchronous admission boundary."""
    if not isinstance(query, UsageResourceHourRequest) or set(query.__dict__) != set(
        UsageResourceHourRequest.model_fields
    ):
        raise ValueError("A completed resource-hour selection is required.")
    try:
        now = statistics_utc(now)
        query = UsageResourceHourRequest.model_validate(query.model_dump(warnings=False))
        if query.hour_start + timedelta(hours=1) > now or query.hour_start < now - timedelta(
            days=STATISTICS_DAYS
        ):
            raise ValueError("Choose a completed UTC hour within the last 90 days.")
        return query
    except (ValidationError, ValueError, TypeError, AttributeError, OverflowError):
        raise ValueError("Choose a completed UTC hour within the last 90 days.") from None


def validate_resource_pairs(visible_pairs: frozenset[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    """The native witness admits at most forty exact resource/allowlisted-metric pairs."""
    if type(visible_pairs) is not frozenset or len(visible_pairs) > MAX_RESOURCE_PAIRS:
        raise ValueError("Current resource statistics exceed the forty-pair work limit.")
    for pair in visible_pairs:
        if (
            type(pair) is not tuple
            or len(pair) != 2
            or type(pair[0]) is not str
            or type(pair[1]) is not str
            or pair[1] not in RESOURCE_METRIC_UNITS
        ):
            raise ValueError("Current resource statistics require exact allowlisted pairs.")
        _RESOURCE_REFERENCE.validate_python(pair[0], strict=True)
    return tuple(sorted(visible_pairs))


class UsageResourceHourRow(HourStatisticsModel):
    resource_ref: ResourceReference
    statistics: UsageHourStatistics
    average_visible: bool
    average: ResourceAverageHour | None = None

    @field_validator("average", mode="after")
    @classmethod
    def revalidate_average(cls, value: ResourceAverageHour | None) -> ResourceAverageHour | None:
        return None if value is None else ResourceAverageHour.model_validate(value.model_dump(warnings=False))

    @field_validator("statistics", mode="after")
    @classmethod
    def revalidate_statistics(cls, value: UsageHourStatistics) -> UsageHourStatistics:
        # Parse JSON timestamps in their original strict JSON mode first. Then
        # reconstruct typed children to reject unsafe copied Python instances.
        return UsageHourStatistics.model_validate(value.model_dump(warnings=False))

    @model_validator(mode="after")
    def exact_resource(self) -> "UsageResourceHourRow":
        if self.statistics.resource_ref != self.resource_ref or not (
            self.average_visible
            or any(item.state != "not_currently_visible" for item in self.statistics.items)
        ):
            raise ValueError("A resource row requires currently visible statistics for that exact resource.")
        if self.average is not None and (
            not self.average_visible
            or self.average.start_at != self.statistics.hour_start
            or self.average.end_at != self.statistics.hour_end
            or self.average.observed_at is not None
            and self.average.observed_at > self.statistics.checked_at
        ):
            raise ValueError("An average requires the same currently visible completed resource hour.")
        return self


class UsageResourceHourReport(HourStatisticsModel):
    source: SourceKey
    report_ref: ReportReference
    hour_start: datetime
    hour_end: datetime
    source_checked_at: datetime
    checked_at: datetime
    rows: list[UsageResourceHourRow] = Field(max_length=MAX_RESOURCE_ROWS)
    native_report_complete: bool
    visibility_changed: bool
    coverage: Literal["not_established"] = "not_established"
    ranking_scope: Literal["returned_currently_visible_resources"] = "returned_currently_visible_resources"
    continuity: Literal["unknown"] = "unknown"

    @field_validator("hour_start", "hour_end", "source_checked_at", "checked_at")
    @classmethod
    def utc_timestamps(cls, value: datetime) -> datetime:
        return statistics_utc(value)

    @field_validator("rows", mode="after")
    @classmethod
    def revalidate_rows(cls, value: list[UsageResourceHourRow]) -> list[UsageResourceHourRow]:
        return [UsageResourceHourRow.model_validate(row.model_dump(warnings=False)) for row in value]

    @model_validator(mode="after")
    def exact_completed_scope(self) -> "UsageResourceHourReport":
        completed_resource_hour_request(
            UsageResourceHourRequest(
                source=self.source, report_ref=self.report_ref, hour_start=self.hour_start
            ),
            self.checked_at,
        )
        if self.hour_end != self.hour_start + timedelta(hours=1) or not (
            self.hour_end <= self.source_checked_at <= self.checked_at
        ):
            raise ValueError("Resource statistics require one completed hour and current source observation.")
        resources = [row.resource_ref for row in self.rows]
        if resources != sorted(set(resources)):
            raise ValueError("Resource rows must be sorted and unique.")
        if (
            sum(
                statistic.state != "not_currently_visible"
                for row in self.rows
                for statistic in row.statistics.items
            )
            + sum(row.average_visible for row in self.rows)
            > MAX_RESOURCE_PAIRS
        ):
            raise ValueError("Resource statistics exceed the forty-pair native witness limit.")
        for row in self.rows:
            statistics = row.statistics
            if any(
                getattr(statistics, field) != getattr(self, field)
                for field in (
                    "source",
                    "report_ref",
                    "hour_start",
                    "hour_end",
                    "source_checked_at",
                    "checked_at",
                )
            ):
                raise ValueError("Every resource row must have the exact report, hour and observation scope.")
        return self
