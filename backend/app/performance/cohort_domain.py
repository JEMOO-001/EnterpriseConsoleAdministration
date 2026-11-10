"""Pure admission and exact query-duration summaries for forward observed cohorts."""

from datetime import UTC, datetime, timedelta

from pydantic import ValidationError

from app.performance.cohort_models import (
    MAX_QUERY_DURATION_MS,
    MAXIMUM_COHORT_SAMPLES,
    MINIMUM_COHORT_SAMPLES,
    CohortBaseline,
    CohortCapture,
    CohortReason,
    CohortSample,
)


def capture_reason(capture: CohortCapture) -> CohortReason:
    """Revalidate staging facts; this does not establish durable trace/segment admission."""
    if not isinstance(capture, CohortCapture):
        raise ValueError("A validated private cohort capture is required.")
    try:
        capture = CohortCapture.model_validate(capture, strict=True)
    except (ValidationError, ValueError, TypeError):
        raise ValueError("A validated private cohort capture is required.") from None
    if capture.refusal is not None:
        return capture.refusal
    if capture.completed_at < capture.started_at:
        return "clock_changed"
    query = capture.query
    if query is None:
        return "observation_unavailable"
    if not capture.started_at <= query.checked_at <= capture.completed_at:
        return "clock_changed"
    if query.status != "completed":
        return "query_failed"
    if query.duration_ms is None:
        return "clock_changed"
    if capture.before_digest is None or capture.after_digest is None:
        return "observation_unavailable"
    if capture.before_digest != capture.after_digest:
        return "observations_changed"
    return "admitted"


def _half_string(doubled: int) -> str:
    sign = "-" if doubled < 0 else ""
    magnitude = abs(doubled)
    return f"{sign}{magnitude // 2}{'.5' if magnitude % 2 else ''}"


def build_cohort_baseline(
    selected_duration: int,
    prior: list[CohortSample],
    *,
    selected_started_at: datetime,
) -> CohortBaseline:
    """Summarize at most 50 already owner/segment/version-filtered prior successes.

    Storage owns cohort membership and supplies the newest bounded sample set.
    This boundary independently enforces valid samples, distinct traces and
    strict prior completion; it never reads, backfills or guesses a cohort.
    """
    if type(selected_duration) is not int or not 0 <= selected_duration <= MAX_QUERY_DURATION_MS:
        raise ValueError("The selected query requires bounded integer milliseconds.")
    if (
        type(selected_started_at) is not datetime
        or selected_started_at.tzinfo is None
        or selected_started_at.utcoffset() != timedelta(0)
    ):
        raise ValueError("A selected cohort start requires an aware UTC timestamp.")
    selected_started_at = selected_started_at.astimezone(UTC)
    if type(prior) is not list or len(prior) > MAXIMUM_COHORT_SAMPLES:
        raise ValueError("A cohort baseline requires at most fifty typed prior successes.")
    samples: list[CohortSample] = []
    identifiers: set[str] = set()
    for sample in prior:
        if not isinstance(sample, CohortSample):
            raise ValueError("A cohort baseline requires typed prior successes.")
        try:
            sample = CohortSample.model_validate(sample, strict=True)
        except (ValidationError, ValueError, TypeError):
            raise ValueError("A cohort baseline requires typed prior successes.") from None
        if sample.trace_id in identifiers or sample.completed_at >= selected_started_at:
            raise ValueError("Distinct cohort samples must finish strictly before the selected capture.")
        identifiers.add(sample.trace_id)
        samples.append(sample)
    samples.sort(key=lambda sample: (sample.completed_at, sample.trace_id))
    bounds = {
        "sample_count": len(samples),
        "oldest_sample_at": samples[0].completed_at if samples else None,
        "newest_sample_at": samples[-1].completed_at if samples else None,
    }
    if len(samples) < MINIMUM_COHORT_SAMPLES:
        return CohortBaseline(status="unavailable", reason="insufficient_history", **bounds)
    values = sorted(sample.duration_ms for sample in samples)
    middle = len(values) // 2
    doubled_median = values[middle] * 2 if len(values) % 2 else values[middle - 1] + values[middle]
    return CohortBaseline(
        status="available",
        reason="available",
        median_duration_ms=_half_string(doubled_median),
        difference_ms=_half_string(2 * selected_duration - doubled_median),
        **bounds,
    )
