"""Pure observed-cohort boundaries, uncertainty and exact query-only comparisons."""

import asyncio
import json
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.operations.catalog import ErrorClass
from app.performance.cohort_domain import build_cohort_baseline, capture_reason
from app.performance.cohort_models import (
    COHORT_VERSION,
    CohortBaseline,
    CohortCapture,
    CohortQueryResult,
    CohortReport,
    CohortRunResponse,
    CohortSample,
)
from app.performance.network_phases import NetworkPhaseCode, NetworkPhaseCollection, NetworkPhaseObserver

START = datetime(2026, 10, 17, 10, tzinfo=UTC)
END = START + timedelta(seconds=1)
DIGEST = "a" * 64


def query(**changes) -> CohortQueryResult:
    values = {
        "probe": "roads-map",
        "source": "gis-primary",
        "status": "completed",
        "checked_at": START + timedelta(milliseconds=500),
        "duration_ms": "3",
        "http_status": 200,
        "arcgis_code": None,
        "error_class": None,
        "returned_count": 0,
        "network_phases": NetworkPhaseCollection(
            status="partial",
            phases=[],
            native_event_names=[],
            unobserved_phase_codes=[],
            issues=[],
            error_class=None,
        ),
    }
    values.update(changes)
    return CohortQueryResult(**values)


def capture(**changes) -> CohortCapture:
    values = {
        "started_at": START,
        "completed_at": END,
        "before_digest": DIGEST,
        "after_digest": DIGEST,
        "query": query(),
    }
    values.update(changes)
    return CohortCapture(**values)


def samples(values: list[int]) -> list[CohortSample]:
    return [
        CohortSample(
            trace_id=f"{index + 1:032x}", completed_at=START - timedelta(minutes=index + 1), duration_ms=value
        )
        for index, value in enumerate(values)
    ]


def report(**changes) -> CohortReport:
    values = {
        "trace_id": "1" * 32,
        "probe": "roads-map",
        "source": "gis-primary",
        "query": query(),
        "started_at": START,
        "completed_at": END,
        "eligibility": "eligible",
        "reason": "admitted",
        "baseline": build_cohort_baseline(3, [], selected_started_at=START),
    }
    values.update(changes)
    return CohortReport(**values)


def test_query_duration_is_bounded_unsigned_integer_text_and_keeps_zero_without_coercion():
    assert query(duration_ms="0").duration_ms == "0"
    assert query(duration_ms="90000").duration_ms == "90000"
    assert query(duration_ms=None).duration_ms is None
    for duration in (0, True, 3.0, "-1", "00", "03", "3.0", "1.5", "90001", "1" * 19):
        with pytest.raises(ValidationError):
            query(duration_ms=duration)


def test_query_outcomes_and_fixed_safe_projection_cannot_claim_failed_work_succeeded():
    failed = query(status="failed", returned_count=None, error_class=ErrorClass.TIMEOUT, http_status=None)
    assert failed.status == "failed" and failed.returned_count is None
    for changes in (
        {"returned_count": False},
        {"returned_count": 1},
        {"returned_count": None},
        {"error_class": ErrorClass.TIMEOUT},
        {"arcgis_code": 500},
        {"http_status": 500},
        {"status": "failed", "error_class": None, "returned_count": None},
        {"version": "service-query-observed-v2"},
        {"probe": "https://private.invalid"},
        {"limitations": ["synthetic-private-message"] * 5},
    ):
        with pytest.raises(ValidationError):
            query(**changes)
    with pytest.raises(ValidationError) as rejected:
        query(native_body="synthetic-private-payload")
    assert "synthetic-private-payload" not in str(rejected.value)


def test_captures_preserve_unknown_and_changed_observations_without_discarding_completed_query():
    assert capture_reason(capture()) == "admitted"
    for changes, reason in (
        ({"before_digest": None}, "observation_unavailable"),
        ({"after_digest": None}, "observation_unavailable"),
        ({"after_digest": "b" * 64}, "observations_changed"),
        ({"query": None}, "observation_unavailable"),
        (
            {"query": query(status="failed", returned_count=None, error_class=ErrorClass.TIMEOUT)},
            "query_failed",
        ),
        ({"query": query(duration_ms=None)}, "clock_changed"),
        ({"refusal": "observation_unavailable"}, "observation_unavailable"),
        ({"refusal": "clock_changed"}, "clock_changed"),
    ):
        observed = capture(**changes)
        assert capture_reason(observed) == reason
        if observed.query is not None and changes.get("query", observed.query).status == "completed":
            assert observed.query.returned_count == 0
    with pytest.raises(ValidationError):
        capture(refusal="observations_changed")
    with pytest.raises(ValidationError):
        capture(refusal="query_failed")


def test_capture_clock_checks_refuse_backward_or_outside_intervals_and_utc_inputs_are_strict():
    assert capture_reason(capture(completed_at=START - timedelta(microseconds=1))) == "clock_changed"
    assert (
        capture_reason(capture(query=query(checked_at=START - timedelta(microseconds=1)))) == "clock_changed"
    )
    assert capture_reason(capture(query=query(checked_at=END + timedelta(microseconds=1)))) == "clock_changed"
    for value in (
        START.replace(tzinfo=None),
        START.astimezone(timezone(timedelta(hours=3))),
        "2026-10-17T10:00:00",
        "2026-10-17T10:00:00.0000001Z",
        1792231200,
    ):
        with pytest.raises(ValidationError):
            query(checked_at=value)
    observed = capture(query=query(checked_at=START + timedelta(microseconds=1)))
    reopened = CohortCapture.model_validate_json(observed.model_dump_json(), strict=True)
    assert reopened.query.checked_at == START + timedelta(microseconds=1)
    assert capture_reason(reopened) == "admitted"


def test_constructed_copied_or_mutated_nested_models_are_revalidated_at_the_domain_boundary():
    forged_query = query().model_copy(update={"duration_ms": "90001"})
    forged = CohortCapture.model_construct(
        started_at=START,
        completed_at=END,
        before_digest=DIGEST,
        after_digest=DIGEST,
        query=forged_query,
        refusal=None,
    )
    with pytest.raises(ValueError, match="validated private cohort capture"):
        capture_reason(forged)
    mutated = capture()
    mutated.query.network_phases.issues.append("synthetic-private-issue")
    with pytest.raises(ValueError, match="validated private cohort capture") as rejected:
        capture_reason(mutated)
    assert "synthetic-private-issue" not in str(rejected.value)
    with pytest.raises(ValueError, match="validated private cohort capture"):
        capture_reason({})


def test_real_transport_phase_capture_roundtrips_strict_json_without_weakening_python_or_unknown_codes():
    async def observed_phases():
        ticks = iter((0, 2_000_000))
        times = iter((START + timedelta(microseconds=100), START + timedelta(microseconds=200)))
        observer = NetworkPhaseObserver(monotonic_ns=lambda: next(ticks), wall_clock=lambda: next(times))
        await observer.trace("http11.send_request_headers.started", object())
        await observer.trace("http11.send_request_headers.complete", object())
        return observer.finish()

    phases = asyncio.run(observed_phases())
    original = capture(query=query(network_phases=phases))
    reopened = CohortCapture.model_validate_json(original.model_dump_json(), strict=True)
    assert reopened.query.network_phases == phases
    assert reopened.query.network_phases.phases[0].code is NetworkPhaseCode.SEND_HEADERS
    assert reopened.query.network_phases.phases[0].started_at == START + timedelta(microseconds=100)
    assert reopened.query.network_phases.unobserved_phase_codes
    assert capture_reason(reopened) == "admitted"

    json_values = json.loads(original.model_dump_json())
    with pytest.raises(ValidationError):
        CohortCapture.model_validate(json_values, strict=True)
    json_values["query"]["network_phases"]["phases"][0]["code"] = "synthetic-private-phase"
    with pytest.raises(ValidationError) as rejected:
        CohortCapture.model_validate_json(json.dumps(json_values), strict=True)
    assert "synthetic-private-phase" not in str(rejected.value)


def test_insufficient_history_retains_only_sample_count_and_bounds_without_comparison_values():
    empty = build_cohort_baseline(3, [], selected_started_at=START)
    assert empty.status == "unavailable" and empty.reason == "insufficient_history"
    assert empty.sample_count == 0 and empty.oldest_sample_at is None and empty.newest_sample_at is None
    insufficient = build_cohort_baseline(3, samples([1, 2, 3, 4]), selected_started_at=START)
    assert insufficient.sample_count == 4
    assert insufficient.median_duration_ms is None and insufficient.difference_ms is None
    assert insufficient.oldest_sample_at == START - timedelta(minutes=4)
    assert insufficient.newest_sample_at == START - timedelta(minutes=1)


def test_exact_even_median_and_negative_half_millisecond_difference_use_no_float_rounding():
    baseline = build_cohort_baseline(3, samples([1, 2, 3, 4, 5, 6]), selected_started_at=START)
    assert baseline.status == "available" and baseline.sample_count == 6
    assert baseline.median_duration_ms == "3.5" and baseline.difference_ms == "-0.5"
    assert baseline.minimum_samples == 5 and baseline.maximum_samples == 50
    assert baseline.oldest_sample_at == START - timedelta(minutes=6)
    assert baseline.newest_sample_at == START - timedelta(minutes=1)
    valid_report = report(baseline=baseline)
    assert valid_report.baseline.difference_ms == "-0.5"


def test_baseline_preserves_zero_and_full_bounded_duration_at_the_sample_cap():
    zero = build_cohort_baseline(0, samples([0] * 5), selected_started_at=START)
    assert zero.median_duration_ms == "0" and zero.difference_ms == "0"
    upper = build_cohort_baseline(0, samples([90000] * 50), selected_started_at=START)
    assert (
        upper.sample_count == 50 and upper.median_duration_ms == "90000" and upper.difference_ms == "-90000"
    )


def test_baseline_refuses_duplicate_nonprior_overcap_or_forged_samples_and_invalid_selected_values():
    valid = samples([1, 2, 3, 4, 5])
    for prior in (
        [valid[0]] * 5,
        [valid[0].model_copy(update={"completed_at": START})],
        [valid[0].model_copy(update={"completed_at": START + timedelta(microseconds=1)})],
        [valid[0].model_copy(update={"status": "failed"})],
        [valid[0].model_copy(update={"duration_ms": True})],
        [valid[0].model_copy(update={"duration_ms": 90001})],
        samples([1] * 51),
        [valid[0].model_dump()],
    ):
        with pytest.raises(ValueError):
            build_cohort_baseline(3, prior, selected_started_at=START)
    for duration in (True, 3.0, -1, 90001, "3"):
        with pytest.raises(ValueError):
            build_cohort_baseline(duration, valid, selected_started_at=START)
    with pytest.raises(ValueError):
        build_cohort_baseline(3, valid, selected_started_at=START.replace(tzinfo=None))


def test_public_baseline_and_report_consistency_reject_false_availability_and_future_or_wrong_differences():
    for changes in (
        {"status": "available", "reason": "available", "sample_count": 4},
        {"status": "unavailable", "reason": "insufficient_history", "sample_count": 5},
        {"status": "unavailable", "reason": "selected_ineligible", "median_duration_ms": "1"},
        {
            "status": "available",
            "reason": "available",
            "sample_count": 5,
            "median_duration_ms": "90000.5",
            "difference_ms": "0",
            "oldest_sample_at": START,
            "newest_sample_at": START,
        },
    ):
        with pytest.raises(ValidationError):
            CohortBaseline(**changes)
    baseline = build_cohort_baseline(3, samples([1, 2, 3, 4, 5, 6]), selected_started_at=START)
    for changes in (
        {"query": query(probe="other")},
        {"eligibility": "pending", "reason": "pending"},
        {"eligibility": "ineligible", "reason": "admitted"},
        {"query": query(duration_ms=None)},
        {"baseline": baseline.model_copy(update={"difference_ms": "0.5"})},
        {"baseline": baseline.model_copy(update={"newest_sample_at": START})},
    ):
        with pytest.raises(ValidationError):
            report(**changes)


def test_provisional_run_and_public_report_never_expose_private_digests_or_preseal_eligibility():
    provisional = CohortRunResponse(query=query())
    assert provisional.recording == "provisional"
    with pytest.raises(ValidationError):
        CohortRunResponse(query=query(), recording="eligible")
    with pytest.raises(ValidationError):
        CohortRunResponse(query=query(), eligibility="eligible")
    pending = report(
        query=None,
        completed_at=None,
        eligibility="pending",
        reason="pending",
        baseline=CohortBaseline(status="unavailable", reason="pending"),
    )
    assert pending.eligibility == "pending"
    public = report().model_dump_json()
    assert DIGEST not in public and "digest" not in public and COHORT_VERSION in public
    assert DIGEST not in repr(capture())
