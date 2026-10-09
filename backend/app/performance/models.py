"""Safe timing evidence; exact durations use decimal strings for browser precision."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.operations.catalog import ErrorClass, Operation
from app.operations.models import StepStatus, TraceStatus

PrivateId = Annotated[str, Field(pattern=r"^[a-fA-F0-9]{32}$")]
DurationMs = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,18})$")]
HttpStatus = Annotated[int, Field(strict=True, ge=100, le=599)]
ArcgisCode = Annotated[int, Field(strict=True, ge=0, le=2**31 - 1)]


class PerformanceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class PerformanceStep(PerformanceModel):
    id: PrivateId
    number: Annotated[int, Field(strict=True, ge=1, le=500)]
    label: str
    status: StepStatus
    started_at: AwareDatetime | None
    finished_at: AwareDatetime | None
    duration_ms: DurationMs | None
    wall_duration_ms: DurationMs | None
    timing_consistent: bool
    http_status: HttpStatus | None
    arcgis_code: ArcgisCode | None
    error_class: ErrorClass | None


class WallClockGap(PerformanceModel):
    started_at: AwareDatetime
    finished_at: AwareDatetime
    wall_duration_ms: DurationMs
    interpretation: Literal[
        "No recorded step covers this wall-clock interval; its phase and measured duration are unknown."
    ] = "No recorded step covers this wall-clock interval; its phase and measured duration are unknown."


class OperationBaseline(PerformanceModel):
    availability: Literal["available", "insufficient_history"]
    candidate_count: Annotated[int, Field(strict=True, ge=0, le=200)]
    eligible_count: Annotated[int, Field(strict=True, ge=0, le=200)]
    excluded_count: Annotated[int, Field(strict=True, ge=0, le=200)]
    sample_count: Annotated[int, Field(strict=True, ge=0, le=50)]
    minimum_samples: Literal[5] = 5
    sample_limit: Literal[50] = 50
    median_ms: DurationMs | None
    p95_ms: DurationMs | None
    first_completed_at: AwareDatetime | None
    last_completed_at: AwareDatetime | None
    sample_ids: Annotated[list[PrivateId], Field(max_length=50)]
    selection: Literal[
        "At most the newest 50 distinct completed operations with an exact matching account and operation, ending strictly before the selected operation started. All recorded terminal outcomes are included."
    ] = "At most the newest 50 distinct completed operations with an exact matching account and operation, ending strictly before the selected operation started. All recorded terminal outcomes are included."
    interpretation: Literal[
        "These are observed Console operation durations using integer nearest-rank median and p95; they are not a successful-request, service or time-of-week baseline."
    ] = "These are observed Console operation durations using integer nearest-rank median and p95; they are not a successful-request, service or time-of-week baseline."


FindingCode = Literal[
    "arcgis_error_in_http_200",
    "first_failed_step",
    "classified_step_failure",
    "operation_failed",
    "timing_disagreement",
    "overlapping_steps",
    "duration_concentration",
    "above_history_p95",
]


class PerformanceFinding(PerformanceModel):
    code: FindingCode
    rank: Annotated[int, Field(strict=True, ge=0, le=100)]
    evidence: Literal["observed", "comparison"]
    message: str
    step_ids: Annotated[list[PrivateId], Field(max_length=500)] = Field(default_factory=list)
    error_class: ErrorClass | None = None
    http_status: HttpStatus | None = None
    arcgis_code: ArcgisCode | None = None
    duration_ms: DurationMs | None = None


class PerformanceDiagnosis(PerformanceModel):
    trace_id: PrivateId
    operation: Operation | None
    operation_title: str
    status: TraceStatus
    checked_at: AwareDatetime
    started_at: AwareDatetime
    finished_at: AwareDatetime | None
    duration_ms: DurationMs | None
    wall_duration_ms: DurationMs | None
    steps: Annotated[list[PerformanceStep], Field(max_length=500)]
    omitted_step_count: Annotated[int, Field(strict=True, ge=0)]
    wall_clock_gaps: Annotated[list[WallClockGap], Field(max_length=501)]
    overlapping_steps: bool
    timeline_consistent: bool
    recorded_steps_complete: bool
    baseline: OperationBaseline
    findings: Annotated[list[PerformanceFinding], Field(max_length=1000)]
    limitations: list[str]
