"""Admit one retained weighted hour without reading weekly comparison candidates."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from app.monitoring.metrics.hour_statistics import RetainedHourStatistic, completed_statistics_request
from app.monitoring.metrics.hour_statistics_models import statistics_utc
from app.monitoring.metrics.resource_average_models import ResourceAverageHour, ResourceAverageReason
from app.monitoring.usage.comparison import RetainedComparisonHour, retained_average_hour
from app.monitoring.usage.comparison_models import UsageComparisonRequest


def unavailable_resource_average(
    start_at: datetime, reason: ResourceAverageReason = "not_retained"
) -> ResourceAverageHour:
    return ResourceAverageHour(
        start_at=start_at,
        end_at=start_at + timedelta(hours=1),
        observed_at=None,
        value_seconds=None,
        eligible=False,
        reason=reason,
    )


def resource_average_hour(
    query: UsageComparisonRequest, retained: Sequence[RetainedHourStatistic], *, now: datetime
) -> ResourceAverageHour:
    """The stored complete bucket already used matching native request-count weights."""
    query = completed_statistics_request(query, now)
    now = statistics_utc(now)
    if len(retained) > 1:
        return unavailable_resource_average(query.hour_start, "invalid_retained_evidence")
    if not retained:
        return unavailable_resource_average(query.hour_start)
    item = retained[0]
    end = query.hour_start + timedelta(hours=1)
    try:
        if (
            not isinstance(item, RetainedHourStatistic)
            or item.invalid
            or item.metric != "RequestAvgResponseTime"
            or item.unit != "seconds"
            or not end <= statistics_utc(item.series_observed_at) <= now
        ):
            return unavailable_resource_average(query.hour_start, "invalid_retained_evidence")
        if item.end_at is None:
            return unavailable_resource_average(query.hour_start)
        if (
            statistics_utc(item.end_at) != end
            or not end <= statistics_utc(item.observed_at) <= item.series_observed_at
        ):
            return unavailable_resource_average(query.hour_start, "invalid_retained_evidence")
        selected = retained_average_hour(
            query.hour_start,
            [RetainedComparisonHour(item.end_at, item.observed_at, item.payload)],
            item.unit,
            now,
        )
        fields = selected.model_dump(warnings=False)
        if selected.reason not in ("eligible", "incomplete_hour"):
            fields["observed_at"] = None
        return ResourceAverageHour.model_validate(fields)
    except (ValueError, TypeError, AttributeError, OverflowError):
        return unavailable_resource_average(query.hour_start, "invalid_retained_evidence")
