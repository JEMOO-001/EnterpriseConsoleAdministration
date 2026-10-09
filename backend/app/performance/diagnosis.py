"""Evidence-ranked Console timing diagnosis without inventing phase measurements or causes."""

import re
from collections.abc import Sequence
from datetime import UTC, datetime

from app.core.clock import Clock
from app.operations.catalog import OPERATION_TITLES, STEP_NAMES, ErrorClass, Operation
from app.operations.models import TraceDetail, TraceStep, TraceSummary
from app.performance.models import (
    OperationBaseline,
    PerformanceDiagnosis,
    PerformanceFinding,
    PerformanceStep,
    WallClockGap,
)

MAX_STEPS = 500
MAX_CANDIDATES = 200
BASELINE_SAMPLES = 50
MINIMUM_SAMPLES = 5
MAX_DURATION = 2**63 - 1
PRIVATE_ID = re.compile(r"[a-fA-F0-9]{32}")
TERMINAL_TRACE = frozenset(("succeeded", "failed", "cancelled", "interrupted"))
TERMINAL_STEP = frozenset(("ok", "failed", "cancelled", "interrupted"))
STEP_STATUSES = TERMINAL_STEP | {"pending", "running", "skipped"}
UNKNOWN_PHASE_LIMITATION = "DNS, TCP connect, TLS, load balancer, proxy, Web Adaptor, TTFB, download, service execution and database phase durations are unknown."
LIMITATIONS = [
    "Evidence covers this private Console operation and its recorded steps; it does not establish an end user's complete request path or browser latency.",
    UNKNOWN_PHASE_LIMITATION,
    "Native recorded durations measure Console spans. Wall-clock timestamps describe a separate timeline; overlapping step durations are never summed and gaps are never total duration minus step durations.",
    "Failure codes and duration concentration are observed symptoms; they do not establish an underlying cause, service saturation or a remedy.",
    "No Server report percentile, counter rate, service baseline or host/database/log correlation is inferred from these operation records.",
    "History may be limited by retention and row caps. The caller must verify the exact Portal and current account before supplying private records.",
]


def _id(value: object) -> bool:
    return isinstance(value, str) and PRIVATE_ID.fullmatch(value) is not None


def _utc(value: object) -> datetime | None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(UTC)


def _duration(value: object) -> int | None:
    return value if type(value) is int and 0 <= value <= MAX_DURATION else None


def _code(value: object, minimum: int, maximum: int) -> int | None:
    return value if type(value) is int and minimum <= value <= maximum else None


def _elapsed(start: datetime | None, finish: datetime | None) -> int | None:
    if start is None or finish is None or finish < start:
        return None
    delta = finish - start
    # timedelta.total_seconds() would lose precision for large intervals.
    return (delta.days * 86_400_000_000 + delta.seconds * 1_000_000 + delta.microseconds) // 1000


def _error(value: object) -> ErrorClass | None:
    try:
        return ErrorClass(value)
    except (ValueError, TypeError):
        return None


def _project_step(step: TraceStep) -> PerformanceStep | None:
    if not _id(step.id) or step.status not in STEP_STATUSES or _code(step.number, 1, MAX_STEPS) is None:
        return None
    start, finish = _utc(step.started_at), _utc(step.finished_at)
    measured = _duration(step.duration_ms) if step.status in TERMINAL_STEP and finish is not None else None
    wall = _elapsed(start, finish)
    consistent = not (
        step.status in TERMINAL_STEP
        and (start is None or finish is None)
        or step.status == "running"
        and (start is None or finish is not None)
        or step.started_at is not None
        and start is None
        or step.finished_at is not None
        and finish is None
        or start is not None
        and finish is not None
        and finish < start
        or measured is not None
        and wall is not None
        and abs(measured - wall) > 1
    )
    return PerformanceStep(
        id=step.id,
        number=step.number,
        label=STEP_NAMES.get(step.endpoint, "Recorded Console step"),
        status=step.status,
        started_at=start,
        finished_at=finish,
        duration_ms=None if measured is None else str(measured),
        wall_duration_ms=None if wall is None else str(wall),
        timing_consistent=consistent,
        http_status=_code(step.http_status, 100, 599),
        arcgis_code=_code(step.arcgis_code, 0, 2**31 - 1),
        error_class=_error(step.error_class),
    )


def _baseline(
    trace: TraceSummary, operation: Operation | None, candidates: Sequence[TraceSummary]
) -> OperationBaseline:
    selected_start = _utc(trace.started_at)
    eligible: dict[str, tuple[datetime, int]] = {}
    conflicting_ids: set[str] = set()
    for candidate in candidates:
        start, finish = _utc(candidate.started_at), _utc(candidate.finished_at)
        duration = _duration(candidate.duration_ms)
        if (
            operation is None
            or candidate.actor != trace.actor
            or candidate.operation != operation.value
            or candidate.status not in TERMINAL_TRACE
            or candidate.id == trace.id
            or not _id(candidate.id)
            or start is None
            or finish is None
            or finish < start
            or finish >= selected_start
            or duration is None
        ):
            continue
        value = finish, duration
        if candidate.id in eligible and eligible[candidate.id] != value:
            conflicting_ids.add(candidate.id)
        eligible[candidate.id] = value
    for trace_id in conflicting_ids:
        eligible.pop(trace_id, None)
    newest = sorted(eligible.items(), key=lambda item: (item[1][0], item[0]), reverse=True)[:BASELINE_SAMPLES]
    durations = sorted(value[1] for _, value in newest)
    adequate = len(durations) >= MINIMUM_SAMPLES
    return OperationBaseline(
        availability="available" if adequate else "insufficient_history",
        candidate_count=len(candidates),
        eligible_count=len(eligible),
        excluded_count=len(candidates) - len(eligible),
        sample_count=len(newest),
        median_ms=str(durations[(len(durations) * 50 + 99) // 100 - 1]) if adequate else None,
        p95_ms=str(durations[(len(durations) * 95 + 99) // 100 - 1]) if adequate else None,
        first_completed_at=min((value[0] for _, value in newest), default=None),
        last_completed_at=max((value[0] for _, value in newest), default=None),
        sample_ids=[trace_id for trace_id, _ in newest],
    )


def _timeline(
    steps: list[PerformanceStep], start: datetime, finish: datetime | None
) -> tuple[list[WallClockGap], bool, bool]:
    intervals = [
        (step.started_at, step.finished_at)
        for step in steps
        if step.started_at is not None and step.finished_at is not None
    ]
    consistent = finish is not None and finish >= start and all(step.timing_consistent for step in steps)
    if any(end < begin or begin < start or finish is not None and end > finish for begin, end in intervals):
        consistent = False
    intervals = sorted((begin, end) for begin, end in intervals if end >= begin)
    cursor = None
    overlap = False
    for begin, end in intervals:
        if cursor is not None and begin < cursor:
            overlap = True
        cursor = max(cursor, end) if cursor is not None else end
    if not consistent:
        return [], overlap, False
    gaps = []
    cursor = start
    for begin, end in intervals:
        if begin > cursor:
            gaps.append(
                WallClockGap(
                    started_at=cursor, finished_at=begin, wall_duration_ms=str(_elapsed(cursor, begin))
                )
            )
        cursor = max(cursor, end)
    if cursor < finish:
        gaps.append(
            WallClockGap(
                started_at=cursor, finished_at=finish, wall_duration_ms=str(_elapsed(cursor, finish))
            )
        )
    return gaps, overlap, True


def _findings(
    trace: TraceSummary,
    steps: list[PerformanceStep],
    duration: int | None,
    baseline: OperationBaseline,
    overlap: bool,
    consistent: bool,
) -> list[PerformanceFinding]:
    findings = []
    for step in steps:
        if step.http_status == 200 and step.arcgis_code is not None:
            findings.append(
                PerformanceFinding(
                    code="arcgis_error_in_http_200",
                    rank=100,
                    evidence="observed",
                    message="An ArcGIS error code was recorded inside an HTTP 200 response; HTTP success alone does not establish operation success.",
                    step_ids=[step.id],
                    http_status=step.http_status,
                    arcgis_code=step.arcgis_code,
                    error_class=step.error_class,
                )
            )
    failed = [step for step in steps if step.status == "failed"]
    if failed:
        first = failed[0]
        findings.append(
            PerformanceFinding(
                code="first_failed_step",
                rank=95,
                evidence="observed",
                message="This is the first recorded failed step in Console step order; later failures do not establish its cause.",
                step_ids=[first.id],
                error_class=first.error_class,
                http_status=first.http_status,
                arcgis_code=first.arcgis_code,
            )
        )
        for error in ErrorClass:
            ids = [step.id for step in failed if step.error_class == error]
            if ids:
                findings.append(
                    PerformanceFinding(
                        code="classified_step_failure",
                        rank=90,
                        evidence="observed",
                        message="Recorded failed steps share this allowlisted error classification; the classification describes evidence rather than an established cause.",
                        step_ids=ids,
                        error_class=error,
                    )
                )
    if trace.status == "failed":
        findings.append(
            PerformanceFinding(
                code="operation_failed",
                rank=85,
                evidence="observed",
                message="The Console operation has a recorded failed outcome.",
            )
        )
    if not consistent and (
        trace.status in TERMINAL_TRACE or any(not step.timing_consistent for step in steps)
    ):
        findings.append(
            PerformanceFinding(
                code="timing_disagreement",
                rank=80,
                evidence="observed",
                message="Recorded timestamps and measured spans do not support a consistent complete wall-clock timeline; phase coverage remains unknown.",
                step_ids=[step.id for step in steps if not step.timing_consistent],
            )
        )
    if overlap:
        findings.append(
            PerformanceFinding(
                code="overlapping_steps",
                rank=75,
                evidence="observed",
                message="Recorded step intervals overlap; their measured durations cannot be added to attribute the total Console operation duration.",
            )
        )
    measured = [step for step in steps if step.duration_ms is not None]
    if duration is not None and duration > 0 and measured:
        longest = min(measured, key=lambda step: (-int(step.duration_ms), step.number, step.id))
        if int(longest.duration_ms) <= duration and int(longest.duration_ms) * 2 >= duration:
            findings.append(
                PerformanceFinding(
                    code="duration_concentration",
                    rank=65,
                    evidence="observed",
                    message="One recorded step spans at least half of the measured Console operation duration; this concentration is a timing symptom and does not establish a service, network or database cause.",
                    step_ids=[longest.id],
                    duration_ms=longest.duration_ms,
                )
            )
    if baseline.p95_ms is not None and duration is not None and duration > int(baseline.p95_ms):
        findings.append(
            PerformanceFinding(
                code="above_history_p95",
                rank=60,
                evidence="comparison",
                message="The measured Console operation duration exceeds the observed p95 of the selected earlier completed operations; this comparison does not establish a cause or a service anomaly.",
                duration_ms=str(duration),
            )
        )
    return sorted(findings, key=lambda finding: (-finding.rank, finding.code, tuple(finding.step_ids)))


class PerformanceDiagnoser:
    def __init__(self, clock: Clock | None = None):
        self._clock = clock or Clock()

    def diagnose(
        self, detail: TraceDetail, baseline_candidates: Sequence[TraceSummary] = (), *, omitted_steps: int = 0
    ) -> PerformanceDiagnosis:
        if len(detail.steps) > MAX_STEPS or len(baseline_candidates) > MAX_CANDIDATES:
            raise ValueError(
                "Performance diagnosis accepts at most 500 recorded steps and 200 baseline candidates."
            )
        if type(omitted_steps) is not int or not 0 <= omitted_steps <= 2**31 - 1:
            raise ValueError("Recorded omitted-step counts require a bounded nonnegative integer.")
        trace = detail.trace
        start, finish = _utc(trace.started_at), _utc(trace.finished_at)
        if not _id(trace.id) or start is None or trace.status not in TERMINAL_TRACE | {"running"}:
            raise ValueError("A valid private operation trace with an aware start time is required.")
        if trace.finished_at is not None and finish is None:
            raise ValueError("Recorded operation timestamps require a timezone.")
        try:
            operation = Operation(trace.operation)
        except (ValueError, TypeError):
            operation = None
        projected = [_project_step(step) for step in detail.steps]
        steps = sorted(
            (step for step in projected if step is not None), key=lambda step: (step.number, step.id)
        )
        stored_count = _code(trace.step_count, 0, 2**31 - 1)
        missing = max(stored_count - len(detail.steps), 0) if stored_count is not None else 0
        omitted = omitted_steps + len(detail.steps) - len(steps) + missing
        recorded_complete = omitted == 0 and stored_count == len(steps)
        duration = (
            _duration(trace.duration_ms) if trace.status in TERMINAL_TRACE and finish is not None else None
        )
        wall = _elapsed(start, finish)
        gaps, overlap, consistent = _timeline(steps, start, finish)
        if trace.status not in TERMINAL_TRACE:
            consistent, gaps = False, []
        if duration is not None and wall is not None and abs(duration - wall) > 1:
            consistent, gaps = False, []
        if any(
            step.duration_ms is not None and duration is not None and int(step.duration_ms) > duration
            for step in steps
        ):
            consistent, gaps = False, []
        baseline = _baseline(trace, operation, baseline_candidates)
        notes = list(LIMITATIONS)
        if not recorded_complete:
            gaps = []
            notes.append(
                "Some stored steps are missing or invalid; the projected timeline does not establish complete recorded-step coverage."
            )
        if not consistent:
            notes.append(
                "Wall-clock gaps are withheld when the operation is unfinished or recorded timing cannot establish a consistent timeline."
            )
        if baseline.availability == "insufficient_history":
            notes.append(
                "Fewer than five eligible earlier completed operations are available; median and p95 comparisons remain unknown."
            )
        return PerformanceDiagnosis(
            trace_id=trace.id,
            operation=operation,
            operation_title=OPERATION_TITLES[operation]
            if operation is not None
            else "Unknown Console operation",
            status=trace.status,
            checked_at=self._clock.now().astimezone(UTC),
            started_at=start,
            finished_at=finish,
            duration_ms=None if duration is None else str(duration),
            wall_duration_ms=None if wall is None else str(wall),
            steps=steps,
            omitted_step_count=omitted,
            wall_clock_gaps=gaps,
            overlapping_steps=overlap,
            timeline_consistent=consistent,
            recorded_steps_complete=recorded_complete,
            baseline=baseline,
            findings=_findings(trace, steps, duration, baseline, overlap, consistent),
            limitations=notes,
        )
