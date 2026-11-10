"""Strict query-only measurements and private sampled-observation cohort contracts."""

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.operations.catalog import ErrorClass
from app.performance.network_phases import NetworkPhaseCollection
from app.performance.types import ArcgisCode, HttpStatus

COHORT_VERSION = "service-query-observed-v1"
MAX_QUERY_DURATION_MS = 90_000
MINIMUM_COHORT_SAMPLES = 5
MAXIMUM_COHORT_SAMPLES = 50
CohortVersion = Literal["service-query-observed-v1"]
CohortAlias = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
CohortId = Annotated[str, Field(strict=True, pattern=r"^[a-f0-9]{32}$")]
CohortDigest = Annotated[str, Field(strict=True, pattern=r"^[a-f0-9]{64}$")]
CohortRefusal = Literal["observation_unavailable", "observations_changed", "query_failed", "clock_changed"]
CohortReason = Literal[
    "pending",
    "admitted",
    "observation_unavailable",
    "observations_changed",
    "query_failed",
    "clock_changed",
    "overlap",
    "superseded",
    "trace_not_successful",
    "capture_missing",
    "predecessor_gap",
]
CohortBaselineReason = Literal[
    "available", "insufficient_history", "selected_ineligible", "pending", "capture_missing"
]


def _utc_input(value: object) -> datetime:
    if type(value) is str:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]00:00)", value) is None:
            raise ValueError("Cohort timestamps require aware UTC values.")
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            raise ValueError("Cohort timestamps require aware UTC values.") from None
    if type(value) is not datetime or value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("Cohort timestamps require aware UTC values.")
    return value.astimezone(UTC)


CohortTime = Annotated[datetime, BeforeValidator(_utc_input)]


def _query_duration(value: str) -> str:
    if int(value) > MAX_QUERY_DURATION_MS:
        raise ValueError("A query-only duration must be bounded integer milliseconds.")
    return value


CohortDuration = Annotated[
    str, Field(strict=True, pattern=r"^(0|[1-9][0-9]{0,4})$"), AfterValidator(_query_duration)
]


def half_milliseconds(value: str, *, signed: bool = False) -> int:
    """Parse the canonical public integer/half-millisecond form without floats."""
    pattern = r"-?(0|[1-9][0-9]{0,4})(?:\.5)?" if signed else r"(0|[1-9][0-9]{0,4})(?:\.5)?"
    if type(value) is not str or re.fullmatch(pattern, value) is None or value == "-0":
        raise ValueError("A bounded exact half-millisecond value is required.")
    negative = value.startswith("-")
    whole, _, fraction = value.removeprefix("-").partition(".")
    doubled = int(whole) * 2 + (1 if fraction else 0)
    if doubled > 2 * MAX_QUERY_DURATION_MS:
        raise ValueError("A bounded exact half-millisecond value is required.")
    return -doubled if negative else doubled


def _unsigned_half(value: str) -> str:
    half_milliseconds(value)
    return value


def _signed_half(value: str) -> str:
    half_milliseconds(value, signed=True)
    return value


HalfMilliseconds = Annotated[str, Field(strict=True), AfterValidator(_unsigned_half)]
SignedHalfMilliseconds = Annotated[str, Field(strict=True), AfterValidator(_signed_half)]


class CohortModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always", hide_input_in_errors=True
    )


COHORT_QUERY_LIMITATIONS = (
    "This is one fixed empty-count query for a configured service using the signed-in operator's scoped credential; a returned zero does not establish zero database work or another identity's access.",
    "The Console duration measures only the final query request, response reading and validation; registration, lifecycle and layer observations are separate supporting reads.",
    "Matching sampled registration, lifecycle and layer metadata establish only observed agreement, not physical continuity, an unchanged deployment or a complete lifecycle history.",
    "Native transport intervals describe the final query only; separate DNS and TCP, pure TTFB, service execution and database duration remain unknown.",
    "Comparisons use successful prior query-only measurements in the same observed segment and version; no component health, uninterrupted operation or cause is established.",
)


class CohortQueryResult(CohortModel):
    probe: CohortAlias
    source: CohortAlias
    version: CohortVersion = COHORT_VERSION
    status: Literal["completed", "failed"]
    checked_at: CohortTime
    duration_ms: CohortDuration | None
    http_status: HttpStatus | None
    arcgis_code: ArcgisCode | None
    error_class: ErrorClass | None
    returned_count: Annotated[int, Field(strict=True, ge=0, le=0)] | None
    network_phases: NetworkPhaseCollection
    limitations: Annotated[list[str], Field(min_length=5, max_length=5)] = Field(
        default_factory=lambda: list(COHORT_QUERY_LIMITATIONS)
    )

    @field_validator("network_phases", mode="before")
    @classmethod
    def validated_phases(cls, value: object, info: ValidationInfo) -> object:
        if info.mode == "json":
            # Preserve strict JSON enum/time decoding after this before-validator.
            return NetworkPhaseCollection.model_validate_json(json.dumps(value), strict=True)
        if isinstance(value, NetworkPhaseCollection):
            return NetworkPhaseCollection.model_validate(value.model_dump(warnings=False), strict=True)
        return value

    @model_validator(mode="after")
    def consistent_query(self) -> Self:
        if self.limitations != list(COHORT_QUERY_LIMITATIONS):
            raise ValueError("Query-only cohort measurements require fixed limitations.")
        completed = self.status == "completed"
        if completed != (self.error_class is None) or completed != (self.returned_count == 0):
            raise ValueError("The query outcome, count and error classification must agree.")
        if completed and (
            self.arcgis_code is not None or self.http_status is not None and not 200 <= self.http_status < 300
        ):
            raise ValueError("A successful query cannot carry a native error outcome.")
        return self


class CohortCapture(CohortModel):
    """Private staging envelope: digests never belong in the public report."""

    started_at: CohortTime
    completed_at: CohortTime
    before_digest: CohortDigest | None = Field(repr=False)
    after_digest: CohortDigest | None = Field(repr=False)
    query: CohortQueryResult | None
    refusal: CohortRefusal | None = None

    @model_validator(mode="after")
    def consistent_refusal(self) -> Self:
        if self.refusal == "observations_changed" and (
            self.before_digest is None or self.after_digest is None or self.before_digest == self.after_digest
        ):
            raise ValueError("A changed-observation refusal requires two different complete projections.")
        if self.refusal == "query_failed" and (self.query is None or self.query.status != "failed"):
            raise ValueError("A failed-query refusal requires a recorded failed query.")
        return self


class CohortSample(CohortModel):
    trace_id: CohortId
    completed_at: CohortTime
    duration_ms: Annotated[int, Field(strict=True, ge=0, le=MAX_QUERY_DURATION_MS)]
    status: Literal["completed"] = "completed"


class CohortBaseline(CohortModel):
    status: Literal["available", "unavailable"]
    reason: CohortBaselineReason
    sample_count: Annotated[int, Field(strict=True, ge=0, le=MAXIMUM_COHORT_SAMPLES)] = 0
    minimum_samples: Literal[5] = MINIMUM_COHORT_SAMPLES
    maximum_samples: Literal[50] = MAXIMUM_COHORT_SAMPLES
    median_duration_ms: HalfMilliseconds | None = None
    difference_ms: SignedHalfMilliseconds | None = None
    oldest_sample_at: CohortTime | None = None
    newest_sample_at: CohortTime | None = None

    @model_validator(mode="after")
    def consistent_baseline(self) -> Self:
        available = self.status == "available"
        if available != (self.reason == "available"):
            raise ValueError("Baseline status and reason must agree.")
        if available:
            if (
                self.sample_count < MINIMUM_COHORT_SAMPLES
                or self.median_duration_ms is None
                or self.difference_ms is None
            ):
                raise ValueError("An available baseline requires five samples and exact comparison values.")
        elif self.median_duration_ms is not None or self.difference_ms is not None:
            raise ValueError("Unavailable baselines cannot report comparison values.")
        if self.reason == "insufficient_history" and self.sample_count >= MINIMUM_COHORT_SAMPLES:
            raise ValueError("Insufficient history requires fewer than five samples.")
        if self.reason not in ("available", "insufficient_history") and self.sample_count != 0:
            raise ValueError("An unselected baseline cannot retain sample claims.")
        if (self.sample_count == 0) != (self.oldest_sample_at is None and self.newest_sample_at is None):
            raise ValueError("Baseline sample counts require matching observation bounds.")
        if self.sample_count and (
            self.oldest_sample_at is None
            or self.newest_sample_at is None
            or self.oldest_sample_at > self.newest_sample_at
        ):
            raise ValueError("Baseline sample observation bounds must be coherent.")
        return self


class CohortReport(CohortModel):
    trace_id: CohortId
    probe: CohortAlias
    source: CohortAlias
    version: CohortVersion = COHORT_VERSION
    query: CohortQueryResult | None
    started_at: CohortTime
    completed_at: CohortTime | None
    eligibility: Literal["eligible", "ineligible", "pending"]
    reason: CohortReason
    baseline: CohortBaseline
    basis: Literal["sampled_registration_lifecycle_layer_agreement"] = (
        "sampled_registration_lifecycle_layer_agreement"
    )
    physical_continuity: Literal["not_established"] = "not_established"

    @model_validator(mode="after")
    def consistent_report(self) -> Self:
        if self.query is not None and (
            self.query.probe != self.probe
            or self.query.source != self.source
            or self.query.version != self.version
        ):
            raise ValueError("A cohort report must match its query selection and version.")
        if (self.eligibility == "pending") != (self.reason == "pending"):
            raise ValueError("A pending cohort must remain explicitly provisional.")
        if self.eligibility == "pending":
            if self.completed_at is not None or self.baseline.reason != "pending":
                raise ValueError("Pending cohorts cannot have sealed completion or baseline evidence.")
        elif self.completed_at is None:
            raise ValueError("A sealed cohort requires its completion time.")
        if (self.eligibility == "eligible") != (self.reason == "admitted"):
            raise ValueError("Only admitted cohorts are eligible.")
        if self.eligibility != "eligible":
            if self.baseline.status == "available":
                raise ValueError("An ineligible cohort cannot report an available baseline.")
            return self
        if (
            self.query is None
            or self.query.status != "completed"
            or self.query.duration_ms is None
            or not self.started_at <= self.query.checked_at <= self.completed_at
        ):
            raise ValueError(
                "Eligible cohorts require a successful bounded query within coherent capture times."
            )
        if self.baseline.reason not in ("available", "insufficient_history"):
            raise ValueError("Eligible cohorts require an admitted baseline selection.")
        if self.baseline.newest_sample_at is not None and self.baseline.newest_sample_at >= self.started_at:
            raise ValueError("Baseline samples must finish strictly before the selected capture.")
        if self.baseline.status == "available" and half_milliseconds(
            self.baseline.difference_ms, signed=True
        ) != 2 * int(self.query.duration_ms) - half_milliseconds(self.baseline.median_duration_ms):
            raise ValueError("The exact baseline difference must match the selected query duration.")
        return self


class CohortRunResponse(CohortModel):
    query: CohortQueryResult
    recording: Literal["provisional"] = "provisional"
