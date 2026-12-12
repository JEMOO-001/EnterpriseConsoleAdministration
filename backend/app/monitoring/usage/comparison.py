"""Validate bounded retained hourly evidence without inventing native measurements."""

import json
import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from pydantic import ValidationError

from app.monitoring.usage.comparison_models import (
    MAX_PERCENT_DIFFERENCE,
    MINIMUM_SAMPLES,
    PRIOR_WEEKS,
    ComparisonHour,
    HourlyAverageBaseline,
    UsageComparisonReport,
    UsageComparisonRequest,
)
from app.monitoring.usage.rollup_models import MAX_USAGE_VALUE, UsageRollupBucket, utc_time

MAX_BUCKET_BYTES = 4096
MAX_CANDIDATES = PRIOR_WEEKS + 1


@dataclass(frozen=True)
class RetainedComparisonHour:
    end_at: datetime
    observed_at: datetime
    payload: str | None


def completed_request(query: UsageComparisonRequest, now: datetime) -> UsageComparisonRequest:
    """Copied or constructed frozen inputs still require validation before any work."""
    if not isinstance(query, UsageComparisonRequest):
        raise ValueError("A completed aligned UTC comparison hour is required.")
    try:
        validated = UsageComparisonRequest.model_validate(query.model_dump(warnings=False))
        if validated.hour_start + timedelta(hours=1) > utc_time(now):
            raise ValueError("Comparison hours must be completed.")
        return validated
    except (ValidationError, ValueError, TypeError, OverflowError):
        raise ValueError("A completed aligned UTC comparison hour is required.") from None


def comparison_starts(query: UsageComparisonRequest) -> tuple[datetime, ...]:
    return tuple(query.hour_start - timedelta(weeks=week) for week in range(MAX_CANDIDATES))


def comparison_read_starts(query: UsageComparisonRequest) -> tuple[datetime, ...]:
    """Only whole allowed slots are read; the selected hour remains independently evidenced."""
    return tuple(
        start
        for index, start in enumerate(comparison_starts(query))
        if index == 0 or query.baseline_since is None or start >= query.baseline_since
    )


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate retained bucket fields are unavailable.")
        result[key] = value
    return result


def _nonfinite(value: str) -> None:
    raise ValueError("Nonfinite retained bucket fields are unavailable.")


def _bucket(payload: object) -> UsageRollupBucket | None:
    if type(payload) is not str or len(payload) > MAX_BUCKET_BYTES:
        return None
    try:
        if len(payload.encode("utf-8")) > MAX_BUCKET_BYTES:
            return None
        json.loads(payload, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
        return UsageRollupBucket.model_validate_json(payload, strict=True)
    except (ValidationError, ValueError, TypeError, UnicodeError, RecursionError):
        return None


def _capture(value: object, end: datetime, now: datetime) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    try:
        observed = utc_time(value)
        return observed if end <= observed <= now else None
    except (ValueError, OverflowError):
        return None


class UsageComparisonBuilder:
    """Compare one selected hour against independently evidenced preceding weekly hours."""

    def build(
        self,
        query: UsageComparisonRequest,
        candidates: Sequence[RetainedComparisonHour],
        *,
        unit: str | None,
        now: datetime,
        source_checked_at: datetime,
    ) -> UsageComparisonReport:
        query = completed_request(query, now)
        now = utc_time(now)
        if len(candidates) > MAX_CANDIDATES:
            raise ValueError("Comparison candidates exceed the bounded work limit.")
        starts = comparison_starts(query)
        expected_ends = {start + timedelta(hours=1) for start in comparison_read_starts(query)}
        by_end = defaultdict(list)
        for item in candidates:
            if not isinstance(item, RetainedComparisonHour) or not isinstance(item.end_at, datetime):
                continue
            try:
                end = utc_time(item.end_at)
            except (ValueError, OverflowError):
                continue
            if end in expected_ends:
                by_end[end].append(item)
        hours = []
        for index, start in enumerate(starts):
            if index and query.baseline_since is not None and start < query.baseline_since:
                # This is an excluded candidate slot, not a claim that retained evidence exists.
                # Never project its payload or capture timestamp, even for direct builder callers.
                hours.append(
                    ComparisonHour(
                        start_at=start,
                        end_at=start + timedelta(hours=1),
                        observed_at=None,
                        value_seconds=None,
                        eligible=False,
                        reason="before_declared_boundary",
                    )
                )
            else:
                hours.append(self._hour(start, by_end[start + timedelta(hours=1)], unit, now))
        selected, prior = hours[0], hours[1:]
        values = sorted(hour.value_seconds for hour in prior if hour.eligible)
        median = None
        availability = "insufficient_history"
        if len(values) >= MINIMUM_SAMPLES:
            availability = "available"
            middle = len(values) // 2
            median = values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
            if not math.isfinite(median) or median == 0 and values[middle] > 0:
                median, availability = None, "numeric_precision_unavailable"
        baseline = HourlyAverageBaseline(
            availability=availability,
            sample_count=len(values),
            excluded_count=PRIOR_WEEKS - len(values),
            median_seconds=median,
        )
        difference = percentage = None
        if availability != "available":
            comparison_availability = reason = availability
        elif not selected.eligible:
            comparison_availability = reason = "selected_hour_unavailable"
        else:
            comparison_availability, reason = "available", None
            difference = abs(selected.value_seconds - median)
            if median == 0:
                reason = "zero_baseline"
            else:
                with localcontext() as context:
                    context.prec = 80
                    exact = (
                        (Decimal.from_float(selected.value_seconds) - Decimal.from_float(median))
                        * 100
                        / Decimal.from_float(median)
                    )
                percentage = float(exact)
                if (
                    not math.isfinite(percentage)
                    or abs(percentage) > MAX_PERCENT_DIFFERENCE
                    or percentage == 0
                    and exact != 0
                ):
                    percentage, reason = None, "numeric_precision_unavailable"
        return UsageComparisonReport(
            source=query.source,
            report_ref=query.report_ref,
            resource_ref=query.resource_ref,
            hour_start=query.hour_start,
            hour_end=query.hour_start + timedelta(hours=1),
            source_checked_at=utc_time(source_checked_at),
            baseline_since=query.baseline_since,
            boundary_basis="not_supplied" if query.baseline_since is None else "operator_declared",
            selected=selected,
            prior_hours=prior,
            baseline=baseline,
            comparison_availability=comparison_availability,
            absolute_difference_seconds=difference,
            percent_difference=percentage,
            percent_unavailable_reason=reason,
        )

    @staticmethod
    def _hour(
        start: datetime, candidates: list[RetainedComparisonHour], unit: str | None, now: datetime
    ) -> ComparisonHour:
        return retained_average_hour(start, candidates, unit, now)


def retained_average_hour(
    start: datetime, candidates: Sequence[RetainedComparisonHour], unit: str | None, now: datetime
) -> ComparisonHour:
    """Apply the existing complete selected-hour admission independently of baselines."""
    end = start + timedelta(hours=1)
    observed = value = None
    reason = "not_retained"
    if len(candidates) > 1:
        reason = "invalid_retained_evidence"
    elif candidates:
        item = candidates[0]
        observed = _capture(item.observed_at, end, now)
        bucket = _bucket(item.payload)
        reason = "invalid_retained_evidence"
        if bucket is not None:
            try:
                geometry = utc_time(bucket.start_at) == start and utc_time(bucket.end_at) == end
            except (ValueError, OverflowError):
                geometry = False
            if not geometry:
                reason = "invalid_interval"
            elif observed is None:
                reason = "invalid_capture_time"
            elif unit != "seconds":
                reason = "unverified_unit"
            elif (
                type(bucket.value) not in (int, float)
                or not 0 <= bucket.value <= MAX_USAGE_VALUE
                or not math.isfinite(bucket.value)
            ):
                reason = "invalid_value"
            elif (
                not bucket.complete
                or bucket.covered_seconds != 3600
                or bucket.native_slices < 1
                or bucket.missing_slices
                or bucket.excluded_slices
                or bucket.limitations
            ):
                reason = "incomplete_hour"
            else:
                value, reason = float(bucket.value), "eligible"
    return ComparisonHour(
        start_at=start,
        end_at=end,
        observed_at=observed,
        value_seconds=value,
        eligible=reason == "eligible",
        reason=reason,
    )
