"""The fixed, storage-safe projection of one explicit Portal performance probe."""

from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from app.operations.catalog import ErrorClass, Operation
from app.performance.network_phases import NetworkPhaseCollection
from app.performance.types import ArcgisCode, DurationMs, HttpStatus, PerformanceModel

ProbeKind = Literal["portal-information", "portal-search"]
ProbeLabel = Literal["Portal Sharing information", "Authenticated Portal search"]
PROBE_LABELS: dict[ProbeKind, ProbeLabel] = {
    "portal-information": "Portal Sharing information",
    "portal-search": "Authenticated Portal search",
}
PROBE_OPERATIONS: dict[ProbeKind, Operation] = {
    "portal-information": Operation.PERFORMANCE_INFORMATION,
    "portal-search": Operation.PERFORMANCE_SEARCH,
}
ProbeLimitation = Literal[
    "This is one fixed Console read against the configured Portal; completion does not establish component health or access for another identity.",
    "The Console duration includes request admission, response reading and validation; network intervals are separate native transport observations.",
    "Connection observations combine name lookup and TCP; separate DNS and TCP durations are unknown, and reused connections may omit connection and TLS events.",
    "Response-header waiting does not establish pure time to first byte or service or database execution; body streaming does not measure browser rendering.",
    "No overhead is attributed by subtracting separate probe round trips; native Portal compatibility remains unverified.",
]
PROBE_LIMITATIONS: tuple[ProbeLimitation, ...] = (
    "This is one fixed Console read against the configured Portal; completion does not establish component health or access for another identity.",
    "The Console duration includes request admission, response reading and validation; network intervals are separate native transport observations.",
    "Connection observations combine name lookup and TCP; separate DNS and TCP durations are unknown, and reused connections may omit connection and TLS events.",
    "Response-header waiting does not establish pure time to first byte or service or database execution; body streaming does not measure browser rendering.",
    "No overhead is attributed by subtracting separate probe round trips; native Portal compatibility remains unverified.",
)


class PerformanceProbeResult(PerformanceModel):
    kind: ProbeKind
    label: ProbeLabel
    status: Literal["completed", "failed"]
    checked_at: AwareDatetime
    duration_ms: DurationMs | None
    http_status: HttpStatus | None
    arcgis_code: ArcgisCode | None
    error_class: ErrorClass | None
    network_phases: NetworkPhaseCollection
    limitations: Annotated[list[ProbeLimitation], Field(min_length=5, max_length=5)]

    @model_validator(mode="after")
    def fixed_projection(self) -> Self:
        if self.label != PROBE_LABELS[self.kind] or self.limitations != list(PROBE_LIMITATIONS):
            raise ValueError("A fixed probe label and limitations are required.")
        if (self.status == "completed") != (self.error_class is None):
            raise ValueError("Probe outcome and error classification must agree.")
        return self
