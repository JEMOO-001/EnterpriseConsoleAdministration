"""Complete weighted-hour admission preserves missing evidence and strict public scope."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.monitoring.metrics.hour_statistics import RetainedHourStatistic
from app.monitoring.metrics.resource_average import resource_average_hour, unavailable_resource_average
from app.monitoring.metrics.resource_average_models import ResourceAverageHour
from app.monitoring.usage.comparison import (
    RetainedComparisonHour,
    UsageComparisonBuilder,
    retained_average_hour,
)
from app.monitoring.usage.comparison_models import UsageComparisonRequest
from app.monitoring.usage.rollup_models import UsageRollupBucket

HOUR = datetime(2026, 10, 19, 9, tzinfo=UTC)
END = HOUR + timedelta(hours=1)
NOW = END + timedelta(hours=1)
QUERY = UsageComparisonRequest(
    source="gis", report_ref="report-" + "a" * 16, resource_ref="resource-" + "b" * 16, hour_start=HOUR
)


def payload(**changes):
    return UsageRollupBucket(
        **(
            dict(
                start_at=HOUR,
                end_at=END,
                value=3.8,
                complete=True,
                covered_seconds=3600.0,
                native_slices=2,
                missing_slices=0,
                excluded_slices=0,
                limitations=[],
            )
            | changes
        )
    ).model_dump_json()


def retained(**changes):
    return RetainedHourStatistic(
        **(
            dict(
                metric="RequestAvgResponseTime",
                unit="seconds",
                series_observed_at=NOW,
                end_at=END,
                observed_at=NOW,
                payload=payload(),
            )
            | changes
        )
    )


def test_selected_average_reuses_complete_comparison_hour_admission_and_real_zero():
    for value in (0.0, 3.8):
        item = retained(payload=payload(value=value))
        projected = resource_average_hour(QUERY, [item], now=NOW)
        comparison = RetainedComparisonHour(END, NOW, item.payload)
        shared = retained_average_hour(HOUR, [comparison], "seconds", NOW)
        assert UsageComparisonBuilder._hour(HOUR, [comparison], "seconds", NOW) == shared
        assert projected.value_seconds == shared.value_seconds == value
        assert projected.eligible and projected.reason == "eligible"
        assert projected.metric == "RequestAvgResponseTime"
        assert projected.unit == "seconds" and projected.aggregation == "request_weighted_mean"
        assert ResourceAverageHour.model_validate_json(projected.model_dump_json()) == projected


@pytest.mark.parametrize(
    "changes",
    [
        {"unit": "requests"},
        {"metric": "RequestCount"},
        {"invalid": True},
        {"series_observed_at": END - timedelta(microseconds=1)},
        {"series_observed_at": NOW + timedelta(microseconds=1)},
        {"series_observed_at": NOW - timedelta(microseconds=1)},
        {"observed_at": END - timedelta(microseconds=1)},
        {"observed_at": NOW + timedelta(microseconds=1)},
        {"observed_at": NOW.replace(tzinfo=None)},
        {"end_at": END + timedelta(microseconds=1)},
        {"payload": "PRIVATE-NATIVE"},
        {"payload": payload().replace('"value":3.8', '"value":0,"value":3.8')},
        {"payload": payload().replace('"value":3.8', '"value":NaN')},
        {"payload": payload().replace('"native_slices":2', '"native_slices":"2"')},
        {"payload": '"' + "🔒" * 1100 + '"'},
        {"payload": payload(start_at=HOUR + timedelta(microseconds=1))},
        {"payload": payload(value=None, complete=False, limitations=["request_count_weight_missing"])},
        {"payload": payload(value=None, complete=False, limitations=["zero_request_count_weight"])},
    ],
)
def test_invalid_or_unweighted_average_never_has_a_value_or_retained_observation(changes):
    result = resource_average_hour(QUERY, [retained(**changes)], now=NOW)
    assert not result.eligible
    assert result.value_seconds is result.observed_at is None
    assert "PRIVATE-NATIVE" not in result.model_dump_json()


def test_partial_hour_stays_unrankable_and_duplicate_or_missing_buckets_stay_unknown():
    item = retained(
        payload=payload(
            value=3.8, complete=False, covered_seconds=1800.0, limitations=["uncovered_bucket_time"]
        )
    )
    result = resource_average_hour(QUERY, [item], now=NOW)
    assert result.reason == "incomplete_hour" and not result.eligible
    assert result.value_seconds is None and result.observed_at == NOW
    assert resource_average_hour(QUERY, [], now=NOW) == unavailable_resource_average(HOUR)
    assert resource_average_hour(QUERY, [retained(end_at=None)], now=NOW).reason == "not_retained"
    duplicate = resource_average_hour(QUERY, [retained(), retained()], now=NOW)
    assert duplicate.reason == "invalid_retained_evidence"
    assert duplicate.observed_at is duplicate.value_seconds is None


@pytest.mark.parametrize(
    "changes",
    [
        {"eligible": "true"},
        {"eligible": 1},
        {"reason": "before_declared_boundary"},
        {"metric": "RequestP95ResponseTime"},
        {"aggregation": "mean"},
        {"unit": "milliseconds"},
        {"start_at": HOUR + timedelta(minutes=1)},
        {"end_at": END + timedelta(microseconds=1)},
        {"observed_at": END - timedelta(microseconds=1)},
        {"observed_at": NOW.replace(tzinfo=timezone(timedelta(hours=1)))},
        {"observed_at": None},
        {"value_seconds": None},
        {"value_seconds": True},
        {"value_seconds": "3.8"},
        {"value_seconds": float("nan")},
        {"value_seconds": float("inf")},
        {"value_seconds": -1.0},
        {"value_seconds": 10.0**15 + 1},
        {"eligible": False},
        {"reason": "incomplete_hour"},
        {"private_path": "PRIVATE-NATIVE"},
    ],
)
def test_public_average_rejects_incoherent_values_or_unapproved_metadata(changes):
    valid = resource_average_hour(QUERY, [retained()], now=NOW)
    with pytest.raises((ValidationError, ValueError)):
        ResourceAverageHour.model_validate(valid.model_dump() | changes)


def test_unavailable_average_cannot_preserve_private_observation_or_values():
    missing = unavailable_resource_average(HOUR)
    assert missing.value_seconds is missing.observed_at is None and not missing.eligible
    for changes in ({"observed_at": NOW}, {"value_seconds": 0.0}, {"reason": "eligible"}):
        with pytest.raises((ValidationError, ValueError)):
            ResourceAverageHour.model_validate(missing.model_dump() | changes)


def test_average_hour_revalidates_copied_selection_and_retention():
    for query, now in (
        (QUERY.model_copy(update={"hour_start": HOUR + timedelta(minutes=1)}), NOW),
        (QUERY, END - timedelta(microseconds=1)),
        (QUERY, NOW + timedelta(days=90)),
    ):
        with pytest.raises(ValueError):
            resource_average_hour(query, [retained()], now=now)
