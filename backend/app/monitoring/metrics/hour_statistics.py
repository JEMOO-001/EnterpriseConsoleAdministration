"""Validate bounded retained buckets and preserve partial sum/maximum evidence."""

import json
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import ValidationError

from app.monitoring.metrics.hour_statistics_models import (
    HOUR_STATISTIC_METRICS,
    HOUR_STATISTIC_UNITS,
    HourStatisticMetric,
    HourStatisticsModel,
    HourStatisticState,
    UsageHourStatistic,
    UsageHourStatistics,
    statistics_utc,
)
from app.monitoring.usage.comparison import completed_request
from app.monitoring.usage.comparison_models import UsageComparisonRequest
from app.monitoring.usage.rollup_models import UsageRollupBucket

MAX_STATISTIC_BYTES = 4096
STATISTICS_DAYS = 90


@dataclass(frozen=True)
class RetainedHourStatistic:
    metric: str
    unit: str
    series_observed_at: datetime
    end_at: datetime | None
    observed_at: datetime | None
    payload: str | None
    invalid: bool = False


class _RetainedBucket(UsageRollupBucket):
    model_config = HourStatisticsModel.model_config


def completed_statistics_request(query: UsageComparisonRequest, now: datetime) -> UsageComparisonRequest:
    now = statistics_utc(now)
    query = completed_request(query, now)
    if query.hour_start < now - timedelta(days=STATISTICS_DAYS):
        raise ValueError("Choose a completed UTC hour within the last 90 days.")
    return query


def unavailable_statistic(metric: HourStatisticMetric, state: HourStatisticState) -> UsageHourStatistic:
    unit = HOUR_STATISTIC_UNITS[metric]
    return UsageHourStatistic(
        metric=metric,
        unit=unit,
        aggregation="sum" if unit == "requests" else "maximum",
        state=state,
        value=None,
        covered_seconds=None,
        native_slices=None,
        missing_slices=None,
        excluded_slices=None,
        limitations=[],
        observed_at=None,
    )


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    fields = {}
    for key, field in pairs:
        if key in fields:
            raise ValueError("Duplicate retained fields are unavailable.")
        fields[key] = field
    return fields


def _nonfinite(token: str) -> None:
    raise ValueError("Nonfinite retained values are unavailable.")


def _statistic(
    metric: HourStatisticMetric, retained: RetainedHourStatistic, query: UsageComparisonRequest, now: datetime
) -> UsageHourStatistic:
    unavailable = unavailable_statistic(metric, "invalid_evidence")
    try:
        end = query.hour_start + timedelta(hours=1)
        if (
            retained.invalid
            or retained.unit != HOUR_STATISTIC_UNITS[metric]
            or not end <= statistics_utc(retained.series_observed_at) <= now
        ):
            return unavailable
        if retained.end_at is None:
            return unavailable_statistic(metric, "not_retained")
        if (
            statistics_utc(retained.end_at) != end
            or not end <= statistics_utc(retained.observed_at) <= now
            or retained.observed_at > retained.series_observed_at
            or type(retained.payload) is not str
            or len(retained.payload.encode("utf-8")) > MAX_STATISTIC_BYTES
        ):
            return unavailable
        json.loads(retained.payload, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
        bucket = _RetainedBucket.model_validate_json(retained.payload, strict=True)
        if statistics_utc(bucket.start_at) != query.hour_start or statistics_utc(bucket.end_at) != end:
            return unavailable
        unit = HOUR_STATISTIC_UNITS[metric]
        return UsageHourStatistic(
            metric=metric,
            unit=unit,
            aggregation="sum" if unit == "requests" else "maximum",
            state="complete" if bucket.complete else "partial",
            value=bucket.value,
            covered_seconds=bucket.covered_seconds,
            native_slices=bucket.native_slices,
            missing_slices=bucket.missing_slices,
            excluded_slices=bucket.excluded_slices,
            limitations=bucket.limitations,
            observed_at=retained.observed_at,
        )
    except (
        ValidationError,
        ValueError,
        TypeError,
        AttributeError,
        OverflowError,
        UnicodeError,
        RecursionError,
    ):
        return unavailable


def build_hour_statistics(
    query: UsageComparisonRequest,
    retained: Sequence[RetainedHourStatistic],
    *,
    visible_metrics: frozenset[str],
    now: datetime,
    source_checked_at: datetime,
) -> UsageHourStatistics:
    # Missing / zero / partial / invalid / no-longer-visible remain distinct.
    query = completed_statistics_request(query, now)
    if len(retained) > 5:
        raise ValueError("Hour statistics exceed the five-series work limit.")
    by_metric = defaultdict(list)
    for statistic in retained:
        by_metric[statistic.metric].append(statistic)
    statistics = []
    for metric in HOUR_STATISTIC_METRICS:
        candidates = by_metric[metric]
        if metric not in visible_metrics:
            statistic = unavailable_statistic(metric, "not_currently_visible")
        elif len(candidates) > 1:
            statistic = unavailable_statistic(metric, "invalid_evidence")
        elif not candidates:
            statistic = unavailable_statistic(metric, "not_retained")
        else:
            statistic = _statistic(metric, candidates[0], query, now)
        statistics.append(statistic)
    return UsageHourStatistics(
        source=query.source,
        report_ref=query.report_ref,
        resource_ref=query.resource_ref,
        hour_start=query.hour_start,
        hour_end=query.hour_start + timedelta(hours=1),
        source_checked_at=source_checked_at,
        checked_at=now,
        items=statistics,
    )


def mask_hour_statistics(
    report: UsageHourStatistics, visible_metrics: frozenset[str], *, now: datetime
) -> UsageHourStatistics:
    """Final visibility can remove evidence; it cannot acquire newly visible history."""
    if not isinstance(report, UsageHourStatistics):
        raise ValueError("A typed hour statistics report is required.")
    report = UsageHourStatistics.model_validate(report.model_dump(warnings=False))
    now = statistics_utc(now)
    if now < report.checked_at or now < report.source_checked_at:
        raise ValueError("The UTC statistics clock changed during the read.")
    completed_statistics_request(
        UsageComparisonRequest(
            source=report.source,
            report_ref=report.report_ref,
            resource_ref=report.resource_ref,
            hour_start=report.hour_start,
        ),
        now,
    )
    return UsageHourStatistics.model_validate(
        report.model_dump(warnings=False)
        | {
            "checked_at": now,
            "items": [
                statistic
                if statistic.metric in visible_metrics
                else unavailable_statistic(statistic.metric, "not_currently_visible")
                for statistic in report.items
            ],
        }
    )
