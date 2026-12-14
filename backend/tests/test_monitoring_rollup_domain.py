"""Native interval evidence, corrections, and honest bounded rollup behavior."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.monitoring.usage.rollup_models import MAX_USAGE_VALUE, NativeUsageSlice
from app.monitoring.usage.usage_models import ReportDescriptor, UsagePoint, UsageReportResult, UsageSeries
from app.monitoring.usage.usage_rollups import UsageRollupBuilder, merge_native_slices, project_native_usage

START = datetime(2026, 10, 8, tzinfo=UTC)
REPORT_REF = "report-" + "a" * 16
RESOURCE_REF = "resource-" + "b" * 16


def native(start, end, value, *, metric="RequestCount", observed=60):
    return NativeUsageSlice(
        source="gis",
        report_ref=REPORT_REF,
        resource_ref=RESOURCE_REF,
        metric=metric,
        unit="seconds"
        if "ResponseTime" in metric
        else "instances"
        if metric == "ServiceRunningInstancesMax"
        else "requests",
        start_at=None if start is None else START + timedelta(minutes=start),
        end_at=START + timedelta(minutes=end),
        observed_at=START + timedelta(minutes=observed),
        value=value,
        missing="not_reported" if value is None else None,
        report_complete=True,
    )


def build(slices, *, minutes=5, resolution="five_minutes", counts=()):
    return UsageRollupBuilder().build(
        slices,
        resolution,
        START,
        START + timedelta(minutes=minutes),
        request_counts=counts,
    )


def test_projection_uses_only_preceding_ending_in_same_report_and_preserves_null_zero():
    report = UsageReportResult(
        target="gis",
        checked_at=START + timedelta(hours=1),
        report=ReportDescriptor(report_ref=REPORT_REF, period="LAST_DAY", requested_interval_minutes=30),
        complete=True,
        series=[
            UsageSeries(
                resource_ref=RESOURCE_REF,
                metric="RequestCount",
                unit="requests",
                points=[
                    UsagePoint(end_at=START, value=4),
                    UsagePoint(end_at=START + timedelta(minutes=5), value=None, missing="not_reported"),
                    UsagePoint(end_at=START + timedelta(minutes=10), value=0),
                ],
            )
        ],
    )
    slices = project_native_usage(report)
    assert [item.start_at for item in slices] == [None, START, START + timedelta(minutes=5)]
    assert [item.value for item in slices] == [4, None, 0]
    assert slices[1].missing == "not_reported" and slices[2].missing is None
    assert type(slices[0].value) is int
    # A later overlapping report begins without a predecessor; it cannot inherit
    # width from the earlier collection or from requested_interval_minutes.
    report.checked_at += timedelta(minutes=1)
    report.series[0].points = report.series[0].points[1:]
    merged = merge_native_slices(slices, project_native_usage(report))
    assert merged[1].start_at is None and merged[1].value is None


@pytest.mark.parametrize("value", [-1, 0.5, float("inf"), float("nan"), MAX_USAGE_VALUE + 1])
def test_invalid_native_count_stays_missing_in_retained_projection(value):
    report = UsageReportResult(
        target="gis",
        checked_at=START + timedelta(hours=1),
        report=ReportDescriptor(report_ref=REPORT_REF, period="LAST_DAY"),
        complete=True,
        series=[
            UsageSeries(
                resource_ref=RESOURCE_REF,
                metric="RequestCount",
                unit="requests",
                points=[
                    UsagePoint(end_at=START, value=0),
                    UsagePoint(end_at=START + timedelta(minutes=5), value=value),
                ],
            )
        ],
    )
    retained = project_native_usage(report)
    assert retained[-1].value is None and retained[-1].missing == "invalid_value"
    bucket = build(retained).buckets[0]
    assert bucket.value is None and bucket.missing_slices == 1 and not bucket.complete


def test_unverified_native_unit_is_not_aggregated_as_a_verified_measurement():
    report = UsageReportResult(
        target="gis",
        checked_at=START + timedelta(hours=1),
        report=ReportDescriptor(report_ref=REPORT_REF, period="LAST_DAY"),
        complete=True,
        series=[
            UsageSeries(
                resource_ref=RESOURCE_REF,
                metric="RequestMaxResponseTime",
                unit="unverified",
                points=[
                    UsagePoint(end_at=START, value=0),
                    UsagePoint(end_at=START + timedelta(minutes=5), value=1000),
                ],
            )
        ],
    )
    retained = project_native_usage(report)
    assert retained[-1].value is None and retained[-1].missing == "invalid_unit"
    assert build(retained).buckets[0].value is None


@pytest.mark.parametrize("latest_value", [7, None, 0])
def test_repeated_overlapping_collections_replace_corrected_slice_without_addition(latest_value):
    original = [native(0, 2, 10), native(2, 5, 20)]
    latest = native(2, 5, latest_value, observed=61)
    merged = merge_native_slices(original, [original[0], latest, latest])
    assert len(merged) == 2
    result = build(merged).buckets[0]
    expected = 10 + latest_value if latest_value is not None else 10
    assert result.value == expected
    assert result.complete is (latest_value is not None)
    assert result.missing_slices == (latest_value is None)
    # Old observations cannot revert a correction on a repeated merge.
    assert merge_native_slices(merged, original) == merged


def test_equal_observation_time_with_conflicting_values_is_unknown_in_either_order():
    left, right = native(0, 5, 2), native(0, 5, 8)
    for observations in ([left, right], [right, left]):
        result = build(observations).buckets[0]
        assert result.value is None and not result.complete
        assert result.missing_slices == 1
        assert "missing_native_value" in result.limitations


@pytest.mark.parametrize(
    ("metric", "values", "expected"),
    [
        ("RequestCount", [2, 3], 5),
        ("RequestsFailed", [0, 3], 3),
        ("RequestsTimedOut", [0, 0], 0),
        ("RequestMaxResponseTime", [0.5, 2.5], 2.5),
        ("ServiceRunningInstancesMax", [2, 7], 7),
        ("ServiceRunningInstancesMax", [2.0, 7.0], 7),
    ],
)
def test_disjoint_native_intervals_cover_bucket_with_metric_correct_aggregation(metric, values, expected):
    result = build([native(0, 2, values[0], metric=metric), native(2, 5, values[1], metric=metric)])
    bucket = result.buckets[0]
    assert result.complete and bucket.complete
    assert bucket.value == expected and bucket.covered_seconds == 300
    assert bucket.native_slices == 2 and not bucket.limitations
    if metric in ("RequestCount", "RequestsFailed", "RequestsTimedOut", "ServiceRunningInstancesMax"):
        assert type(bucket.value) is int


def test_thirty_minute_native_count_is_not_split_into_five_minute_buckets():
    result = build([native(0, 30, 600)], minutes=30)
    assert not result.complete and len(result.buckets) == 6
    for bucket in result.buckets:
        assert bucket.value is None and bucket.covered_seconds == 0
        assert bucket.excluded_slices == 1 and not bucket.complete
        assert "interval_crosses_bucket" in bucket.limitations
    # The same native interval fits an hourly bucket, but half-hour coverage does
    # not establish a whole-hour total.
    hourly = build([native(0, 30, 600)], minutes=60, resolution="hourly").buckets[0]
    assert hourly.value == 600 and hourly.covered_seconds == 1800
    assert not hourly.complete and "uncovered_bucket_time" in hourly.limitations


def test_interval_crossing_bucket_or_query_boundary_stays_excluded():
    result = build([native(-1, 2, 7), native(4, 6, 8)], minutes=10)
    assert [bucket.value for bucket in result.buckets] == [None, None]
    assert [bucket.excluded_slices for bucket in result.buckets] == [2, 1]
    assert all("interval_crosses_bucket" in bucket.limitations for bucket in result.buckets)


def test_unknown_first_width_and_empty_bucket_do_not_become_zero():
    result = build([native(None, 5, 500)], minutes=10)
    first, empty = result.buckets
    assert first.value is None and first.native_slices == 1 and first.excluded_slices == 1
    assert "unknown_slice_start" in first.limitations
    assert empty.value is None and empty.native_slices == 0
    assert empty.limitations == ["no_native_slices"]
    assert not first.complete and not empty.complete


def test_gap_and_null_preserve_partial_observed_sum_and_known_zero():
    result = build([native(0, 1, 0), native(2, 3, None), native(3, 5, 8)]).buckets[0]
    assert result.value == 8 and result.covered_seconds == 180
    assert result.native_slices == 3 and result.missing_slices == 1
    assert not result.complete
    assert {"uncovered_bucket_time", "missing_native_value"} <= set(result.limitations)


def test_overlapping_native_intervals_are_not_added_or_arbitrarily_selected():
    result = build([native(0, 3, 4), native(2, 4, 5), native(4, 5, 2)]).buckets[0]
    assert result.value == 2 and result.covered_seconds == 60
    assert result.native_slices == 3 and result.excluded_slices == 2
    assert not result.complete and "overlapping_native_intervals" in result.limitations


def test_average_uses_exact_same_native_interval_request_counts_not_mean_of_means():
    averages = [
        native(0, 2, 1.0, metric="RequestAvgResponseTime"),
        native(2, 5, 9.0, metric="RequestAvgResponseTime"),
    ]
    counts = [native(0, 2, 9), native(2, 5, 1)]
    bucket = build(averages, counts=counts).buckets[0]
    assert bucket.value == 1.8 and bucket.complete
    assert bucket.covered_seconds == 300 and not bucket.limitations


@pytest.mark.parametrize(
    "counts",
    [[], [(0, 2, 9)], [(0, 3, 9), (3, 5, 1)], [(0, 2, 9), (2, 5, None)], [(0, 2, 9), (2, 5, 1), (1, 4, 7)]],
)
def test_missing_or_different_interval_weights_make_entire_average_unknown(counts):
    averages = [
        native(0, 2, 1.0, metric="RequestAvgResponseTime"),
        native(2, 5, 9.0, metric="RequestAvgResponseTime"),
    ]
    bucket = build(averages, counts=[native(*values) for values in counts]).buckets[0]
    assert bucket.value is None and not bucket.complete
    assert "request_count_weight_missing" in bucket.limitations


def test_zero_total_request_weight_and_missing_average_remain_unknown():
    averages = [
        native(0, 2, 1.0, metric="RequestAvgResponseTime"),
        native(2, 5, 9.0, metric="RequestAvgResponseTime"),
    ]
    zero = build(averages, counts=[native(0, 2, 0), native(2, 5, 0)]).buckets[0]
    assert zero.value is None and "zero_request_count_weight" in zero.limitations
    averages[1] = native(2, 5, None, metric="RequestAvgResponseTime")
    missing = build(averages, counts=[native(0, 2, 1), native(2, 5, 1)]).buckets[0]
    assert missing.value is None and missing.missing_slices == 1
    assert "missing_native_value" in missing.limitations


def test_incomplete_native_source_cannot_mark_whole_bucket_complete():
    item = native(0, 5, 0).model_copy(update={"report_complete": False})
    bucket = build([item]).buckets[0]
    assert bucket.value == 0 and bucket.covered_seconds == 300
    assert not bucket.complete and "incomplete_native_report" in bucket.limitations


@pytest.mark.parametrize("metric", ["RequestCount", "RequestAvgResponseTime"])
def test_aggregate_numeric_bound_is_unknown_without_rounding_or_clamping(metric):
    values = [native(0, 2, MAX_USAGE_VALUE, metric=metric), native(2, 5, 1, metric=metric)]
    counts = [native(0, 2, MAX_USAGE_VALUE), native(2, 5, 1)] if metric == "RequestAvgResponseTime" else []
    bucket = build(values, counts=counts).buckets[0]
    assert bucket.value is None and not bucket.complete
    assert "numeric_bound_exceeded" in bucket.limitations
    if metric == "RequestCount":
        exact = build([native(0, 2, MAX_USAGE_VALUE - 1), native(2, 5, 1)]).buckets[0]
        assert exact.value == MAX_USAGE_VALUE and type(exact.value) is int and exact.complete


def test_timezone_offsets_normalize_to_utc_and_exact_bucket_end_belongs_to_previous_bucket():
    utc_plus_3 = timezone(timedelta(hours=3))
    item = native(0, 5, 7)
    offset_item = NativeUsageSlice.model_validate(
        {
            **item.model_dump(),
            "start_at": item.start_at.astimezone(utc_plus_3),
            "end_at": item.end_at.astimezone(utc_plus_3),
            "observed_at": item.observed_at.astimezone(utc_plus_3),
        }
    )
    result = UsageRollupBuilder().build(
        [offset_item],
        "five_minutes",
        START.astimezone(utc_plus_3),
        (START + timedelta(minutes=10)).astimezone(utc_plus_3),
    )
    assert result.from_time == START and result.from_time.tzinfo is UTC
    assert [bucket.value for bucket in result.buckets] == [7, None]
    assert result.buckets[0].complete and not result.buckets[1].complete


@pytest.mark.parametrize("change", ["resource_ref", "report_ref", "source", "metric"])
def test_native_series_identity_is_not_pooled_across_private_sources(change):
    item = native(0, 5, 2)
    replacements = {
        "resource_ref": "resource-" + "c" * 16,
        "report_ref": "report-" + "d" * 16,
        "source": "other",
        "metric": "RequestsFailed",
    }
    other = item.model_copy(update={change: replacements[change]})
    with pytest.raises(ValueError, match="exactly one"):
        build([item, other])
    if change != "metric":
        average = item.model_copy(update={"metric": "RequestAvgResponseTime", "unit": "seconds"})
        with pytest.raises(ValueError, match="same native"):
            build([average], counts=[other])


@pytest.mark.parametrize(
    ("start", "stop"),
    [
        (START.replace(tzinfo=None), START + timedelta(minutes=5)),
        (START, START),
        (START + timedelta(minutes=1), START + timedelta(minutes=5)),
        (START, START + timedelta(minutes=5 * 4097)),
    ],
)
def test_unsafe_or_unbounded_bucket_windows_are_rejected(start, stop):
    with pytest.raises(ValueError):
        UsageRollupBuilder().build([native(0, 5, 2)], "five_minutes", start, stop)


def test_coarse_interval_work_is_bounded_before_materializing_every_combination():
    intervals = [native(0, 5 * (4096 - index), 1) for index in range(26)]
    with pytest.raises(ValueError, match="bounded bucket work"):
        build(intervals, minutes=5 * 4096)
