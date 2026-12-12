"""Public resource/hour contracts reject copied identities and misleading evidence."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.monitoring.metrics.hour_statistics import build_hour_statistics
from app.monitoring.metrics.resource_average import unavailable_resource_average
from app.monitoring.metrics.resource_table_models import (
    MAX_RESOURCE_PAIRS,
    UsageResourceHourReport,
    UsageResourceHourRequest,
    UsageResourceHourRow,
    completed_resource_hour_request,
    validate_resource_pairs,
)
from app.monitoring.usage.comparison_models import UsageComparisonRequest

HOUR = datetime(2026, 10, 19, 9, tzinfo=UTC)
END = HOUR + timedelta(hours=1)
NOW = HOUR + timedelta(hours=2)
REPORT = "report-" + "a" * 16
RESOURCE = "resource-" + "b" * 16


def query(**changes):
    return UsageResourceHourRequest(**(dict(source="gis", report_ref=REPORT, hour_start=HOUR) | changes))


def row(resource=RESOURCE, **changes):
    selected = UsageComparisonRequest(source="gis", report_ref=REPORT, resource_ref=resource, hour_start=HOUR)
    statistics = build_hour_statistics(
        selected, [], visible_metrics=frozenset({"RequestCount"}), now=NOW, source_checked_at=NOW
    )
    return UsageResourceHourRow(
        **(dict(resource_ref=resource, statistics=statistics, average_visible=False) | changes)
    )


def report(rows=None, **changes):
    return UsageResourceHourReport(
        **(
            dict(
                source="gis",
                report_ref=REPORT,
                hour_start=HOUR,
                hour_end=END,
                source_checked_at=NOW,
                checked_at=NOW,
                rows=[row()] if rows is None else rows,
                native_report_complete=False,
                visibility_changed=False,
            )
            | changes
        )
    )


def test_http_selection_accepts_aware_utc_iso_and_preserves_one_completed_scope():
    for timestamp in (HOUR, HOUR.isoformat(), "2026-10-19T09:00:00Z"):
        selected = completed_resource_hour_request(query(hour_start=timestamp), NOW)
        assert selected.hour_start == HOUR
    selected = report()
    assert selected.coverage == "not_established"
    assert selected.continuity == "unknown"
    assert selected.ranking_scope == "returned_currently_visible_resources"
    assert selected.rows[0].statistics.items[0].state == "not_retained"
    assert selected.rows[0].statistics.items[1].state == "not_currently_visible"
    assert report(rows=[]).rows == []
    assert UsageResourceHourReport.model_validate_json(selected.model_dump_json()) == selected


@pytest.mark.parametrize(
    "timestamp",
    [
        0,
        True,
        b"2026-10-19T09:00:00Z",
        "2026-10-19",
        "2026-10-19T09:00:00",
        "2026-10-19T09:00:00.0000000Z",
        "2026-10-19T09:00:00Z " + "x" * 40,
        HOUR.replace(tzinfo=None),
        HOUR.replace(tzinfo=timezone(timedelta(hours=1))),
        HOUR + timedelta(minutes=1),
        HOUR + timedelta(microseconds=1),
    ],
)
def test_selection_requires_bounded_explicit_aligned_utc_timestamp(timestamp):
    with pytest.raises((ValidationError, ValueError)):
        query(hour_start=timestamp)


@pytest.mark.parametrize(
    "changes",
    [
        {"source": 1},
        {"source": "gis/../hidden"},
        {"report_ref": "report-" + "A" * 16},
        {"hour_start": HOUR + timedelta(days=1)},
        {"hour_start": HOUR - timedelta(days=91)},
        {"hour_start": HOUR + timedelta(minutes=5)},
    ],
)
def test_copied_or_constructed_request_is_revalidated_before_work(changes):
    selected = query().model_copy(update=changes)
    with pytest.raises(ValueError):
        completed_resource_hour_request(selected, NOW)
    constructed = UsageResourceHourRequest.model_construct(**(query().model_dump() | changes))
    with pytest.raises(ValueError):
        completed_resource_hour_request(constructed, NOW)


def test_request_does_not_accept_a_resource_selector_or_preserve_hidden_copied_fields():
    with pytest.raises(ValidationError):
        query(resource_ref=RESOURCE)
    with pytest.raises(ValueError):
        completed_resource_hour_request(query().model_copy(update={"resource_ref": RESOURCE}), NOW)


def test_retention_is_exact_and_completed_hour_must_end_by_now():
    boundary = NOW - timedelta(days=90)
    aligned_now = NOW.replace(minute=0, second=0, microsecond=0)
    assert completed_resource_hour_request(query(hour_start=boundary), aligned_now).hour_start == boundary
    with pytest.raises(ValueError):
        completed_resource_hour_request(query(hour_start=boundary), aligned_now + timedelta(microseconds=1))
    assert completed_resource_hour_request(query(), END).hour_start == HOUR
    with pytest.raises(ValueError):
        completed_resource_hour_request(query(), END - timedelta(microseconds=1))


def test_pair_allowlist_is_exact_and_forty_pairs_total_across_resources():
    pairs = frozenset((f"resource-{index:016x}", "RequestCount") for index in range(MAX_RESOURCE_PAIRS))
    assert validate_resource_pairs(pairs) == tuple(sorted(pairs))
    assert validate_resource_pairs(frozenset()) == ()
    with pytest.raises(ValueError):
        validate_resource_pairs(pairs | {(RESOURCE, "RequestsFailed")})


@pytest.mark.parametrize(
    "pairs",
    [
        {(RESOURCE, "RequestCount")},
        [(RESOURCE, "RequestCount")],
        frozenset({("PRIVATE-NATIVE", "RequestCount")}),
        frozenset({(RESOURCE, "RequestP95ResponseTime")}),
        frozenset({(RESOURCE, "RequestCount", "extra")}),
        frozenset({(RESOURCE, 0)}),
        frozenset({RESOURCE}),
    ],
)
def test_pair_input_does_not_silently_coerce_or_drop_unknown_native_dimensions(pairs):
    with pytest.raises((ValidationError, ValueError)):
        validate_resource_pairs(pairs)


@pytest.mark.parametrize(
    "changes",
    [
        {"resource_ref": "resource-" + "c" * 16},
        {"average_visible": "true"},
        {"average_visible": 1},
        {"private_url": "PRIVATE-NATIVE"},
    ],
)
def test_row_rejects_mismatched_identity_and_unapproved_metadata(changes):
    with pytest.raises((ValidationError, ValueError)):
        UsageResourceHourRow.model_validate(row().model_dump() | changes)


def test_copied_statistic_children_are_revalidated_before_public_projection():
    selected = row()
    statistic = selected.statistics.items[0].model_copy(update={"value": 999})
    unsafe = selected.statistics.model_copy(update={"items": [statistic, *selected.statistics.items[1:]]})
    with pytest.raises((ValidationError, ValueError)):
        row(statistics=unsafe)
    hidden = selected.statistics.model_copy(
        update={
            "items": [
                item.model_copy(update={"state": "not_currently_visible"})
                for item in selected.statistics.items
            ]
        }
    )
    with pytest.raises((ValidationError, ValueError)):
        row(statistics=hidden)
    unsafe_row = selected.model_copy(update={"statistics": unsafe})
    with pytest.raises((ValidationError, ValueError)):
        report(rows=[unsafe_row])


@pytest.mark.parametrize(
    "field,value",
    [
        ("source", "other"),
        ("report_ref", "report-" + "b" * 16),
        ("hour_start", HOUR - timedelta(hours=1)),
        ("hour_end", END - timedelta(hours=1)),
        ("source_checked_at", NOW - timedelta(microseconds=1)),
        ("checked_at", NOW + timedelta(microseconds=1)),
    ],
)
def test_every_nested_statistics_scope_must_match_outer_report(field, value):
    selected = row()
    unsafe = selected.model_copy(update={"statistics": selected.statistics.model_copy(update={field: value})})
    with pytest.raises((ValidationError, ValueError)):
        report(rows=[unsafe])


def test_rows_are_sorted_unique_and_bounded_without_ranking_or_global_claims():
    rows = [row(f"resource-{index:016x}") for index in range(40)]
    assert len(report(rows=rows).rows) == 40
    for invalid in (rows[::-1], [rows[0], rows[0]], [*rows, row(RESOURCE)]):
        with pytest.raises((ValidationError, ValueError)):
            report(rows=invalid)
    for changes in (
        {"native_report_complete": 1},
        {"visibility_changed": "false"},
        {"coverage": "complete"},
        {"ranking_scope": "all_services"},
        {"continuity": "established"},
        {"health": "healthy"},
        {"hour_end": END + timedelta(microseconds=1)},
        {"source_checked_at": END - timedelta(microseconds=1)},
    ):
        with pytest.raises((ValidationError, ValueError)):
            report(**changes)


def test_report_cannot_claim_more_visible_cells_than_forty_pair_native_witness():
    rows = [row(f"resource-{index:016x}") for index in range(40)]
    selected = rows[0]
    extra_visible = selected.statistics.items[1].model_copy(update={"state": "not_retained"})
    statistics = selected.statistics.model_copy(
        update={
            "items": [selected.statistics.items[0], extra_visible, *selected.statistics.items[2:]],
        }
    )
    rows[0] = selected.model_copy(update={"statistics": statistics})
    with pytest.raises((ValidationError, ValueError)):
        report(rows=rows)


def test_average_pair_is_allowlisted_and_counts_toward_the_same_forty_pair_budget():
    assert validate_resource_pairs(frozenset({(RESOURCE, "RequestAvgResponseTime")})) == (
        (RESOURCE, "RequestAvgResponseTime"),
    )
    rows = [row(f"resource-{index:016x}", average_visible=True) for index in range(20)]
    assert len(report(rows=rows).rows) == 20
    with pytest.raises((ValidationError, ValueError)):
        report(rows=[*rows, row(RESOURCE)])


def test_average_only_row_keeps_other_statistics_hidden_and_revalidates_copied_average():
    selected = UsageComparisonRequest(source="gis", report_ref=REPORT, resource_ref=RESOURCE, hour_start=HOUR)
    statistics = build_hour_statistics(
        selected, [], visible_metrics=frozenset(), now=NOW, source_checked_at=NOW
    )
    average = unavailable_resource_average(HOUR)
    selected_row = row(statistics=statistics, average_visible=True, average=average)
    assert all(item.state == "not_currently_visible" for item in selected_row.statistics.items)
    assert report(rows=[selected_row]).rows[0].average == average
    for changes in (
        {"average_visible": False},
        {"average": average.model_copy(update={"value_seconds": 0.0})},
        {"average": average.model_copy(update={"start_at": HOUR - timedelta(hours=1)})},
        {
            "average": average.model_copy(
                update={
                    "reason": "eligible",
                    "eligible": True,
                    "value_seconds": 0.0,
                    "observed_at": NOW + timedelta(microseconds=1),
                }
            )
        },
    ):
        with pytest.raises((ValidationError, ValueError)):
            UsageResourceHourRow.model_validate(selected_row.model_dump() | changes)
        with pytest.raises((ValidationError, ValueError)):
            report(rows=[selected_row.model_copy(update=changes)])
