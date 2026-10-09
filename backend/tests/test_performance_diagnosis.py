"""Semantic timing and privacy fixtures for the bounded pure Console diagnoser."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.operations.models import TraceDetail, TraceStep, TraceSummary
from app.performance.diagnosis import PerformanceDiagnoser
from tests.operations_support import ManualClock

NOW = datetime(2026, 10, 9, 12, tzinfo=UTC)
TRACE_START = NOW - timedelta(minutes=1)
PRIVATE = "PRIVATE_PASSWORD_SUBJECT_URL_SQL_SEARCH_SENTINEL"


def summary(number=1, **changes):
    return TraceSummary.model_validate(
        {
            "id": f"{number:032x}",
            "operation": "content.search",
            "actor": "ExactOperator",
            "status": "succeeded",
            "started_at": TRACE_START,
            "finished_at": TRACE_START + timedelta(seconds=1),
            "duration_ms": 1000,
            "step_count": 0,
            "summary": PRIVATE,
            "job_id": f"{99:032x}",
            **changes,
        }
    )


def step(number=1, **changes):
    return TraceStep.model_validate(
        {
            "id": f"{1000 + number:032x}",
            "number": number,
            "name": PRIVATE,
            "status": "ok",
            "started_at": TRACE_START,
            "finished_at": TRACE_START + timedelta(milliseconds=500),
            "duration_ms": 500,
            "method": "GET",
            "endpoint": "sharing/rest/search",
            "target": f"{777:032x}",
            "http_status": 200,
            "arcgis_code": None,
            "error_class": None,
            "retries": 0,
            "message": PRIVATE,
            "recovery": PRIVATE,
            **changes,
        }
    )


def detail(*steps, trace=None):
    return TraceDetail(
        trace=trace or summary(step_count=len(steps)), steps=list(steps), notes=[PRIVATE], scope=PRIVATE
    )


def earlier(number, duration=100, **changes):
    end = TRACE_START - timedelta(seconds=number)
    return summary(
        number + 100,
        **{
            "started_at": end - timedelta(milliseconds=duration),
            "finished_at": end,
            "duration_ms": duration,
            **changes,
        },
    )


def diagnose(trace_detail, candidates=()):
    return PerformanceDiagnoser(ManualClock(NOW)).diagnose(trace_detail, candidates)


def codes(result):
    return [finding.code for finding in result.findings]


def test_projects_measured_native_spans_and_only_catalog_labels_with_private_safe_ids():
    native = step(endpoint="sharing/rest/content/items/{itemId}")
    result = diagnose(detail(native))
    assert result.trace_id == f"{1:032x}" and result.duration_ms == result.wall_duration_ms == "1000"
    assert result.operation == "content.search" and result.operation_title == "Content search"
    [projected] = result.steps
    assert projected.label == "Read item metadata" and projected.duration_ms == "500"
    assert projected.http_status == 200 and projected.arcgis_code is None
    assert projected.id == native.id and projected.timing_consistent
    serialized = result.model_dump_json()
    assert PRIVATE not in serialized and "ExactOperator" not in serialized
    assert f"{777:032x}" not in serialized and f"{99:032x}" not in serialized
    assert any("browser latency" in note for note in result.limitations)
    assert any("DNS, TCP connect, TLS" in note and "unknown" in note for note in result.limitations)


def test_real_zero_is_measured_while_unfinished_and_missing_values_remain_unknown():
    zero = step(finished_at=TRACE_START, duration_ms=0)
    result = diagnose(detail(zero, trace=summary(duration_ms=0, finished_at=TRACE_START, step_count=1)))
    assert result.duration_ms == "0" and result.steps[0].duration_ms == "0"
    assert result.timeline_consistent and "duration_concentration" not in codes(result)
    missing = diagnose(detail(step(duration_ms=None), trace=summary(duration_ms=None, step_count=1)))
    assert missing.duration_ms is missing.steps[0].duration_ms is None
    unfinished = diagnose(
        detail(
            step(status="running", finished_at=None, duration_ms=123),
            trace=summary(status="running", finished_at=None, duration_ms=456, step_count=1),
        )
    )
    assert unfinished.duration_ms is unfinished.steps[0].duration_ms is None
    assert unfinished.wall_clock_gaps == [] and not unfinished.timeline_consistent


def test_overlapping_steps_are_not_summed_or_subtracted_to_attribute_operation_time():
    first = step(finished_at=TRACE_START + timedelta(milliseconds=800), duration_ms=800)
    second = step(
        2,
        started_at=TRACE_START + timedelta(milliseconds=200),
        finished_at=TRACE_START + timedelta(milliseconds=900),
        duration_ms=700,
    )
    result = diagnose(detail(first, second))
    assert result.overlapping_steps and result.timeline_consistent
    assert result.duration_ms == "1000" and [item.duration_ms for item in result.steps] == ["800", "700"]
    [gap] = result.wall_clock_gaps
    assert gap.started_at == TRACE_START + timedelta(milliseconds=900)
    assert gap.finished_at == TRACE_START + timedelta(seconds=1) and gap.wall_duration_ms == "100"
    assert "overlapping_steps" in codes(result) and "duration_concentration" in codes(result)
    assert "phase and measured duration are unknown" in gap.interpretation
    assert any("never summed" in note for note in result.limitations)


def test_disjoint_intervals_show_only_wall_clock_gaps_without_phase_attribution():
    first = step(
        started_at=TRACE_START + timedelta(milliseconds=100),
        finished_at=TRACE_START + timedelta(milliseconds=300),
        duration_ms=200,
    )
    second = step(
        2,
        started_at=TRACE_START + timedelta(milliseconds=500),
        finished_at=TRACE_START + timedelta(milliseconds=900),
        duration_ms=400,
    )
    result = diagnose(detail(second, first))
    assert [item.number for item in result.steps] == [1, 2]
    assert not result.overlapping_steps and [gap.wall_duration_ms for gap in result.wall_clock_gaps] == [
        "100",
        "200",
        "100",
    ]
    assert all("unknown" in gap.interpretation for gap in result.wall_clock_gaps)


@pytest.mark.parametrize(
    "mutation",
    ["trace_clock_jump", "step_clock_jump", "backwards_step", "outside_trace", "step_exceeds_total"],
)
def test_wall_clock_and_monotonic_disagreement_withholds_gap_coverage(mutation):
    item = step()
    trace = summary(step_count=1)
    if mutation == "trace_clock_jump":
        trace = trace.model_copy(update={"finished_at": TRACE_START + timedelta(seconds=60)})
    elif mutation == "step_clock_jump":
        item = item.model_copy(update={"finished_at": TRACE_START + timedelta(milliseconds=800)})
    elif mutation == "backwards_step":
        item = item.model_copy(update={"finished_at": TRACE_START - timedelta(milliseconds=1)})
    elif mutation == "outside_trace":
        item = item.model_copy(
            update={
                "started_at": TRACE_START - timedelta(milliseconds=100),
                "finished_at": TRACE_START + timedelta(milliseconds=400),
            }
        )
    else:
        item = item.model_copy(
            update={"duration_ms": 1200, "finished_at": TRACE_START + timedelta(milliseconds=1200)}
        )
    result = diagnose(detail(item, trace=trace))
    assert not result.timeline_consistent and result.wall_clock_gaps == []
    assert "timing_disagreement" in codes(result)
    assert result.duration_ms == "1000" and result.steps[0].duration_ms is not None


def test_first_failure_http_200_arcgis_error_outranks_timing_symptoms_without_raw_causes():
    later = step(3, status="failed", error_class="NETWORK", http_status=504)
    first = step(2, status="failed", error_class="PORTAL_API_ERROR", arcgis_code=400)
    result = diagnose(detail(later, step(), first, trace=summary(status="failed", step_count=3)))
    assert codes(result)[:2] == ["arcgis_error_in_http_200", "first_failed_step"]
    body_error, first_failure = result.findings[:2]
    assert body_error.step_ids == first_failure.step_ids == [first.id]
    assert body_error.http_status == 200 and body_error.arcgis_code == 400
    assert first_failure.error_class == "PORTAL_API_ERROR"
    assert [finding.rank for finding in result.findings] == sorted(
        (finding.rank for finding in result.findings), reverse=True
    )
    assert PRIVATE not in result.model_dump_json()
    assert any("does not establish" in finding.message for finding in result.findings)


def test_unknown_operation_step_and_error_classes_use_fixed_generic_projection():
    result = diagnose(
        detail(
            step(status="failed", name=PRIVATE, endpoint=PRIVATE, error_class=PRIVATE),
            trace=summary(operation=PRIVATE, status="failed", step_count=1),
        ),
        [earlier(1, operation=PRIVATE)],
    )
    assert result.operation is None and result.operation_title == "Unknown Console operation"
    assert result.steps[0].label == "Recorded Console step" and result.steps[0].error_class is None
    assert result.baseline.sample_count == 0 and PRIVATE not in result.model_dump_json()
    assert "first_failed_step" in codes(result) and "classified_step_failure" not in codes(result)


def test_invalid_constructed_native_codes_are_withheld_and_missing_completed_times_prevent_gap_claims():
    native = step().model_copy(update={"http_status": 700, "arcgis_code": True, "started_at": None})
    result = diagnose(detail(native))
    assert result.steps[0].http_status is result.steps[0].arcgis_code is None
    assert result.steps[0].duration_ms == "500" and result.steps[0].wall_duration_ms is None
    assert not result.timeline_consistent and result.wall_clock_gaps == []
    assert "arcgis_error_in_http_200" not in codes(result) and "timing_disagreement" in codes(result)


def test_running_operation_still_flags_observed_completed_step_timing_disagreement():
    native = step(duration_ms=100)
    result = diagnose(
        detail(native, trace=summary(status="running", finished_at=None, duration_ms=None, step_count=1))
    )
    assert result.duration_ms is None and result.steps[0].duration_ms == "100"
    assert not result.timeline_consistent and "timing_disagreement" in codes(result)


def test_baseline_minimum_five_causal_matching_samples_and_exact_nearest_rank_statistics():
    result = diagnose(
        detail(), [earlier(number, duration) for number, duration in enumerate((100, 200, 300, 400, 500), 1)]
    )
    baseline = result.baseline
    assert baseline.availability == "available" and baseline.sample_count == baseline.eligible_count == 5
    assert baseline.median_ms == "300" and baseline.p95_ms == "500"
    assert baseline.first_completed_at == TRACE_START - timedelta(seconds=5)
    assert baseline.last_completed_at == TRACE_START - timedelta(seconds=1)
    assert "above_history_p95" in codes(result)
    assert "integer nearest-rank" in baseline.interpretation and "time-of-week" in baseline.interpretation
    sparse = diagnose(detail(), [earlier(number, 0) for number in range(1, 5)]).baseline
    assert sparse.sample_count == 4 and sparse.median_ms is sparse.p95_ms is None
    zeros = diagnose(detail(), [earlier(number, 0) for number in range(1, 6)]).baseline
    assert zeros.median_ms == zeros.p95_ms == "0"


def test_baseline_excludes_same_selected_future_equal_end_case_owner_and_operation_mix():
    candidates = [earlier(number) for number in range(1, 6)]
    candidates.extend(
        [
            earlier(6, actor="exactoperator"),
            earlier(7, actor="OtherOperator"),
            earlier(8, operation="content.detail"),
            earlier(9, status="running"),
            earlier(10, duration_ms=None),
            earlier(11, duration_ms=-1),
            earlier(12, finished_at=TRACE_START),
            earlier(13, finished_at=TRACE_START + timedelta(seconds=1)),
            summary(),
            earlier(14, started_at=TRACE_START - timedelta(seconds=1)),
        ]
    )
    baseline = diagnose(detail(), candidates).baseline
    assert baseline.candidate_count == 15 and baseline.eligible_count == baseline.sample_count == 5
    assert baseline.excluded_count == 10
    assert baseline.sample_ids == [f"{number + 100:032x}" for number in range(1, 6)]


def test_baseline_includes_terminal_outcomes_and_selects_newest_fifty_before_statistics():
    candidates = [
        earlier(number, duration=number, status=("failed" if number % 2 else "cancelled"))
        for number in range(1, 201)
    ]
    result = diagnose(detail(), list(reversed(candidates)))
    assert result.baseline.candidate_count == result.baseline.eligible_count == 200
    assert (
        result.baseline.sample_count == 50
        and result.baseline.median_ms == "25"
        and result.baseline.p95_ms == "48"
    )
    assert result.baseline.sample_ids == [f"{number + 100:032x}" for number in range(1, 51)]
    assert "All recorded terminal outcomes" in result.baseline.selection


def test_duplicate_baseline_ids_cannot_fabricate_minimum_history_and_conflicts_are_order_independent():
    first = earlier(1)
    duplicates = diagnose(detail(), [first] * 5).baseline
    assert duplicates.sample_count == duplicates.eligible_count == 1 and duplicates.p95_ms is None
    conflicting = first.model_copy(update={"duration_ms": 999})
    candidates = [first, conflicting, *(earlier(number) for number in range(2, 6))]
    a = diagnose(detail(), candidates).baseline
    b = diagnose(detail(), list(reversed(candidates))).baseline
    assert a == b and a.sample_count == 4 and a.p95_ms is None


def test_extreme_actual_integer_durations_and_percentiles_never_pass_through_float_arithmetic():
    extreme = 2**63 - 1
    # Large native duration deliberately disagrees with the wall clock, and remains exact.
    result = diagnose(
        detail(step(duration_ms=extreme), trace=summary(duration_ms=extreme, step_count=1)),
        [earlier(number, 100).model_copy(update={"duration_ms": extreme - number}) for number in range(1, 6)],
    )
    assert result.duration_ms == result.steps[0].duration_ms == str(extreme)
    assert result.baseline.median_ms == str(extreme - 3) and result.baseline.p95_ms == str(extreme - 1)
    assert '"9223372036854775807"' in result.model_dump_json()
    assert not result.timeline_consistent and result.wall_clock_gaps == []


@pytest.mark.parametrize("bad", [-1, 2**63, True, 1.5, "12"])
def test_untrusted_constructed_native_duration_values_are_never_measured_or_used_in_baseline(bad):
    trace = summary().model_copy(update={"duration_ms": bad})
    native = step().model_copy(update={"duration_ms": bad})
    sample = earlier(1).model_copy(update={"duration_ms": bad})
    result = diagnose(detail(native, trace=trace), [sample])
    assert result.duration_ms is result.steps[0].duration_ms is None
    assert result.baseline.sample_count == 0


def test_ids_and_utc_times_are_bounded_and_malformed_steps_do_not_leak_or_create_coverage():
    plus_three = timezone(timedelta(hours=3))
    native = step(
        started_at=TRACE_START.astimezone(plus_three),
        finished_at=(TRACE_START + timedelta(milliseconds=500)).astimezone(plus_three),
    )
    invalid = step(2).model_copy(update={"id": PRIVATE})
    result = diagnose(
        detail(
            invalid,
            native,
            trace=summary(
                started_at=TRACE_START.astimezone(plus_three),
                finished_at=(TRACE_START + timedelta(seconds=1)).astimezone(plus_three),
                step_count=2,
            ),
        )
    )
    assert result.started_at.tzinfo == result.finished_at.tzinfo == UTC
    assert result.steps[0].started_at.tzinfo == result.steps[0].finished_at.tzinfo == UTC
    assert result.omitted_step_count == 1 and PRIVATE not in result.model_dump_json()
    assert any("missing or invalid" in note for note in result.limitations)
    with pytest.raises(ValueError, match="valid private operation"):
        diagnose(detail(trace=summary(id=PRIVATE)))
    with pytest.raises(ValueError, match="aware start"):
        diagnose(detail(trace=summary(started_at=TRACE_START.replace(tzinfo=None))))


def test_step_and_candidate_bounds_fail_before_processing_unbounded_objects():
    class Unreadable:
        def __getattribute__(self, name):
            pytest.fail("An oversized sequence was inspected before its bound check.")

    with pytest.raises(ValueError, match="at most 500"):
        diagnose(TraceDetail.model_construct(trace=Unreadable(), steps=[Unreadable()] * 501))
    with pytest.raises(ValueError, match="200 baseline"):
        diagnose(detail(), [Unreadable()] * 201)


def test_stored_omission_metadata_and_step_count_cutoff_withhold_gap_coverage():
    known = PerformanceDiagnoser(ManualClock(NOW)).diagnose(detail(step()), omitted_steps=3)
    assert known.omitted_step_count == 3 and not known.recorded_steps_complete
    assert known.wall_clock_gaps == [] and known.timeline_consistent
    truncated = diagnose(detail(step(), trace=summary(step_count=10)))
    assert truncated.omitted_step_count == 9 and not truncated.recorded_steps_complete
    assert truncated.wall_clock_gaps == []
    with pytest.raises(ValueError, match="omitted-step"):
        PerformanceDiagnoser().diagnose(detail(), omitted_steps=True)


def test_maximum_supported_steps_are_deterministic_and_keep_actual_step_order():
    native = [
        step(number, duration_ms=0, started_at=TRACE_START, finished_at=TRACE_START)
        for number in range(1, 501)
    ]
    a = diagnose(detail(*native))
    b = diagnose(detail(*reversed(native)))
    assert a == b and len(a.steps) == 500
    assert [item.number for item in a.steps] == list(range(1, 501))
