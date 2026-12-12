"""Retained sums/maxima keep valid partials, zero, missing and invalid evidence distinct."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.monitoring.metrics.hour_statistics import (
    MAX_STATISTIC_BYTES,
    RetainedHourStatistic,
    build_hour_statistics,
    completed_statistics_request,
    mask_hour_statistics,
)
from app.monitoring.metrics.hour_statistics_models import (
    HOUR_STATISTIC_METRICS,
    STATISTIC_UNITS,
    UsageHourStatistics,
)
from app.monitoring.usage.comparison_models import UsageComparisonRequest

HOUR = datetime(2026, 10, 18, 9, tzinfo=UTC)
NOW = HOUR + timedelta(hours=2)
END = HOUR + timedelta(hours=1)
VISIBLE = frozenset(HOUR_STATISTIC_METRICS)


def selection(hour=HOUR):
    return UsageComparisonRequest(
        source="gis", report_ref="report-" + "a" * 16, resource_ref="resource-" + "b" * 16, hour_start=hour
    )


def bucket(**changes):
    fields = dict(
        start_at=HOUR.isoformat(),
        end_at=END.isoformat(),
        value=0,
        complete=True,
        covered_seconds=3600.0,
        native_slices=2,
        missing_slices=0,
        excluded_slices=0,
        limitations=[],
    )
    fields.update(changes)
    return json.dumps(fields)


def retained(metric="RequestCount", **changes):
    fields = dict(
        metric=metric,
        unit=STATISTIC_UNITS[metric],
        series_observed_at=NOW,
        end_at=END,
        observed_at=NOW,
        payload=bucket(),
    )
    fields.update(changes)
    return RetainedHourStatistic(**fields)


def build(candidates=(), *, visible=VISIBLE, now=NOW):
    return build_hour_statistics(
        selection(), candidates, visible_metrics=visible, now=now, source_checked_at=NOW
    )


def test_five_metrics_preserve_zero_partial_sum_maximum_missing_and_no_observations():
    report = build(
        [
            retained(),
            retained(
                "RequestsFailed",
                payload=bucket(
                    value=3,
                    complete=False,
                    covered_seconds=1800.0,
                    missing_slices=1,
                    limitations=["missing_native_value", "uncovered_bucket_time"],
                ),
            ),
            retained("RequestMaxResponseTime", payload=bucket(value=0.25)),
            retained(
                "ServiceRunningInstancesMax",
                payload=bucket(
                    value=None,
                    complete=False,
                    covered_seconds=0.0,
                    native_slices=0,
                    limitations=["no_native_slices"],
                ),
            ),
        ]
    )
    assert tuple(statistic.metric for statistic in report.items) == HOUR_STATISTIC_METRICS
    assert [(statistic.state, statistic.value) for statistic in report.items] == [
        ("complete", 0),
        ("partial", 3),
        ("not_retained", None),
        ("complete", 0.25),
        ("partial", None),
    ]
    assert report.items[1].covered_seconds == 1800 and report.items[1].missing_slices == 1
    assert report.items[3].unit == "seconds" and report.items[3].aggregation == "maximum"
    assert report.items[4].unit == "instances" and report.items[4].native_slices == 0
    assert UsageHourStatistics.model_validate_json(report.model_dump_json()) == report


@pytest.mark.parametrize(
    "changes",
    [
        {"unit": "unverified"},
        {"end_at": END + timedelta(microseconds=1)},
        {"observed_at": NOW + timedelta(microseconds=1)},
        {"observed_at": END - timedelta(microseconds=1)},
        {"observed_at": NOW.replace(tzinfo=None)},
        {"series_observed_at": END - timedelta(microseconds=1)},
        {"series_observed_at": NOW + timedelta(microseconds=1)},
        {"series_observed_at": NOW.replace(tzinfo=None)},
        {"payload": bucket(start_at=(HOUR + timedelta(microseconds=1)).isoformat())},
        {"payload": bucket(end_at=(END - timedelta(microseconds=1)).isoformat())},
        {"payload": bucket(start_at=HOUR.replace(tzinfo=None).isoformat())},
        {"payload": bucket(value=True)},
        {"payload": bucket(value="0")},
        {"payload": bucket(value=0.1)},
        {"payload": bucket(value=-1)},
        {"payload": bucket(value=10**15 + 1)},
        {"payload": bucket(value=float("nan"))},
        {"payload": bucket(value=float("inf"))},
        {"payload": bucket(value=None)},
        {"payload": bucket(complete="true")},
        {"payload": bucket(native_slices=True)},
        {"payload": bucket(native_slices="2")},
        {"payload": bucket(native_slices=0)},
        {"payload": bucket(missing_slices=3)},
        {"payload": bucket(excluded_slices=-1)},
        {"payload": bucket(covered_seconds=float("nan"))},
        {"payload": bucket(covered_seconds=3600.001)},
        {"payload": bucket(complete=False)},
        {"payload": bucket(complete=False, limitations=["uncovered_bucket_time"])},
        {"payload": bucket(value=7, complete=False, missing_slices=2, limitations=["missing_native_value"])},
        {
            "payload": bucket(
                value=None,
                complete=False,
                covered_seconds=1800.0,
                missing_slices=2,
                limitations=["missing_native_value", "uncovered_bucket_time"],
            )
        },
        {
            "payload": bucket(
                value=7,
                complete=False,
                excluded_slices=2,
                limitations=["overlapping_native_intervals"],
            )
        },
        {
            "payload": bucket(
                value=None,
                complete=False,
                covered_seconds=1800.0,
                excluded_slices=2,
                limitations=["overlapping_native_intervals", "uncovered_bucket_time"],
            )
        },
        {"payload": bucket(value=7, complete=False, limitations=["numeric_bound_exceeded"])},
        {"payload": bucket(value=0, complete=False, limitations=["ambiguous_retained_bucket"])},
        {"payload": bucket(private_path="PRIVATE-NATIVE")},
        {"payload": bucket(limitations=["PRIVATE-NATIVE"])},
        {"payload": bucket(limitations=["no_native_slices", "no_native_slices"])},
        {"payload": '{"value":0,"value":7}'},
        {"payload": "PRIVATE-NATIVE"},
        {"payload": "\x00"},
        {"payload": "x" * (MAX_STATISTIC_BYTES + 1)},
        {"payload": '"' + "🔒" * 1100 + '"'},
        {"payload": None},
    ],
)
def test_corrupt_retained_metadata_and_payload_withhold_all_evidence(changes):
    statistic = build([retained(**changes)]).items[0]
    assert statistic.state == "invalid_evidence"
    assert statistic.value is None and statistic.observed_at is None
    assert statistic.covered_seconds is statistic.native_slices is statistic.missing_slices is None
    assert statistic.excluded_slices is None and statistic.limitations == []
    assert "PRIVATE-NATIVE" not in statistic.model_dump_json()


def test_duplicate_retained_metric_and_invalid_series_never_become_a_sum_or_zero():
    duplicate = build([retained(), retained(payload=bucket(value=8))]).items[0]
    invalid = build([retained(invalid=True)]).items[0]
    absent_bucket = build([retained(end_at=None, observed_at=None, payload=None)]).items[0]
    assert duplicate.state == invalid.state == "invalid_evidence"
    assert absent_bucket.state == "not_retained"
    assert duplicate.value is invalid.value is absent_bucket.value is None


def test_visibility_masks_retained_values_without_acquiring_newly_visible_history():
    report = build([retained(), retained("RequestsFailed")], visible=frozenset({"RequestCount"}))
    assert report.items[0].state == "complete" and report.items[1].state == "not_currently_visible"
    final = mask_hour_statistics(report, frozenset({"RequestsFailed"}), now=NOW + timedelta(seconds=1))
    assert all(statistic.state == "not_currently_visible" for statistic in final.items)
    assert all(statistic.value is None and statistic.observed_at is None for statistic in final.items)
    assert final.checked_at == NOW + timedelta(seconds=1)


def test_valid_partial_maxima_and_bounded_integer_counts_remain_unscaled():
    for metric, value in (
        ("RequestCount", 10**15),
        ("ServiceRunningInstancesMax", 7),
        ("RequestMaxResponseTime", 0.0),
    ):
        report = build(
            [
                retained(
                    metric,
                    payload=bucket(
                        value=value,
                        complete=False,
                        covered_seconds=3599.999999,
                        limitations=["uncovered_bucket_time"],
                    ),
                )
            ]
        )
        statistic = report.items[HOUR_STATISTIC_METRICS.index(metric)]
        assert statistic.state == "partial" and statistic.value == value
        assert statistic.covered_seconds == 3599.999999


@pytest.mark.parametrize(
    "coverage",
    [
        {"native_slices": 0, "limitations": ["no_native_slices"]},
        {"missing_slices": 2, "limitations": ["missing_native_value", "uncovered_bucket_time"]},
        {
            "excluded_slices": 2,
            "limitations": ["unknown_slice_start", "uncovered_bucket_time"],
        },
    ],
)
def test_all_unavailable_slices_keep_legitimate_zero_coverage_and_null_partial(coverage):
    statistic = build(
        [retained(payload=bucket(value=None, complete=False, covered_seconds=0.0, **coverage))]
    ).items[0]
    assert statistic.state == "partial" and statistic.value is None
    assert statistic.covered_seconds == 0 and statistic.observed_at == NOW
    assert statistic.limitations == coverage["limitations"]


def test_missing_and_excluded_counts_can_overlap_while_an_accepted_partial_zero_survives():
    statistic = build(
        [
            retained(
                payload=bucket(
                    value=0,
                    complete=False,
                    covered_seconds=1800.0,
                    missing_slices=1,
                    excluded_slices=1,
                    limitations=["missing_native_value", "unknown_slice_start", "uncovered_bucket_time"],
                )
            )
        ]
    ).items[0]
    assert statistic.state == "partial" and statistic.value == 0
    assert statistic.covered_seconds == 1800
    assert statistic.native_slices == statistic.missing_slices + statistic.excluded_slices == 2


def test_source_observation_requires_the_completed_hour_and_survives_report_revalidation():
    for observed in (END, NOW):
        report = build_hour_statistics(
            selection(), [], visible_metrics=VISIBLE, now=NOW, source_checked_at=observed
        )
        assert report.source_checked_at == observed
    for observed in (END - timedelta(microseconds=1), NOW + timedelta(microseconds=1)):
        with pytest.raises(ValueError):
            build_hour_statistics(
                selection(), [], visible_metrics=VISIBLE, now=NOW, source_checked_at=observed
            )
        with pytest.raises(ValueError):
            mask_hour_statistics(build().model_copy(update={"source_checked_at": observed}), VISIBLE, now=NOW)


def test_admission_revalidates_constructed_queries_and_exact_completed_retention_bounds():
    assert completed_statistics_request(
        selection(NOW - timedelta(days=90)), NOW
    ).hour_start == NOW - timedelta(days=90)
    assert completed_statistics_request(selection(END), NOW).hour_start == END
    for query in (
        selection(NOW),
        selection(NOW - timedelta(days=90, hours=1)),
        selection().model_copy(update={"hour_start": HOUR + timedelta(microseconds=1)}),
        selection().model_copy(update={"hour_start": HOUR.replace(tzinfo=None)}),
        selection().model_copy(update={"source": "../PRIVATE-NATIVE"}),
    ):
        with pytest.raises(ValueError):
            completed_statistics_request(query, NOW)
    with pytest.raises(ValueError):
        completed_statistics_request(selection(), NOW.astimezone(timezone(timedelta(hours=1))))


def test_final_mask_refuses_clock_regression_expiry_and_copied_inconsistent_reports():
    report = build([retained()])
    with pytest.raises(ValueError):
        mask_hour_statistics(report, VISIBLE, now=NOW - timedelta(microseconds=1))
    with pytest.raises(ValueError):
        mask_hour_statistics(report, VISIBLE, now=HOUR + timedelta(days=90, microseconds=1))
    with pytest.raises(ValueError):
        mask_hour_statistics(
            report.model_copy(update={"hour_end": END + timedelta(microseconds=1)}), VISIBLE, now=NOW
        )
    with pytest.raises(ValueError):
        mask_hour_statistics(
            report.model_copy(
                update={
                    "items": [report.items[0].model_copy(update={"state": "not_retained"}), *report.items[1:]]
                }
            ),
            VISIBLE,
            now=NOW,
        )
    with pytest.raises(ValidationError):
        UsageHourStatistics.model_validate(report.model_dump() | {"items": [report.items[0]] * 5})
    corrupted = replace(
        retained(), observed_at=NOW - timedelta(seconds=1), series_observed_at=NOW - timedelta(seconds=2)
    )
    assert build([corrupted]).items[0].state == "invalid_evidence"
