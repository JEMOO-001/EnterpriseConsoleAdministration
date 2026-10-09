"""The fixed, storage-safe projection of one explicit Portal performance probe."""

from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from app.operations.catalog import ErrorClass, Operation
from app.performance.network_phases import NetworkPhaseCollection
from app.performance.types import ArcgisCode, DurationMs, HttpStatus, PerformanceModel

PortalProbeKind = Literal["portal-information", "portal-search"]
ProbeKind = Literal["portal-information", "portal-search", "server-information"]
ProbeLabel = Literal[
    "Portal Sharing information", "Authenticated Portal search", "Configured Server information"
]
ServerSourceKey = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
PROBE_LABELS: dict[ProbeKind, ProbeLabel] = {
    "portal-information": "Portal Sharing information",
    "portal-search": "Authenticated Portal search",
    "server-information": "Configured Server information",
}
PROBE_OPERATIONS: dict[ProbeKind, Operation] = {
    "portal-information": Operation.PERFORMANCE_INFORMATION,
    "portal-search": Operation.PERFORMANCE_SEARCH,
    "server-information": Operation.PERFORMANCE_SERVER_INFORMATION,
}
ProbeLimitation = Literal[
    "This is one fixed Console read against the configured Portal; completion does not establish component health or access for another identity.",
    "The Console duration includes request admission, response reading and validation; network intervals are separate native transport observations.",
    "Connection observations combine name lookup and TCP; separate DNS and TCP durations are unknown, and reused connections may omit connection and TLS events.",
    "Response-header waiting does not establish pure time to first byte or service or database execution; body streaming does not measure browser rendering.",
    "No overhead is attributed by subtracting separate probe round trips; native Portal compatibility remains unverified.",
    "This is one anonymous information read against a configured public Server base after current registration verification; completion does not establish service health or access for another identity.",
    "The Console duration includes registration admission and the final information read; native transport intervals describe only the final Server exchange.",
    "The configured public base may route through a Web Adaptor or load balancer; no direct Server hop, pure TTFB, browser rendering, service execution or database duration is established.",
    "No overhead is attributed by subtracting independent reads, and a physical-target-scoped historical operation baseline is unavailable.",
]
PROBE_LIMITATIONS: tuple[ProbeLimitation, ...] = (
    "This is one fixed Console read against the configured Portal; completion does not establish component health or access for another identity.",
    "The Console duration includes request admission, response reading and validation; network intervals are separate native transport observations.",
    "Connection observations combine name lookup and TCP; separate DNS and TCP durations are unknown, and reused connections may omit connection and TLS events.",
    "Response-header waiting does not establish pure time to first byte or service or database execution; body streaming does not measure browser rendering.",
    "No overhead is attributed by subtracting separate probe round trips; native Portal compatibility remains unverified.",
)

SERVER_PROBE_LIMITATIONS: tuple[ProbeLimitation, ...] = (
    "This is one anonymous information read against a configured public Server base after current registration verification; completion does not establish service health or access for another identity.",
    "The Console duration includes registration admission and the final information read; native transport intervals describe only the final Server exchange.",
    "Connection observations combine name lookup and TCP; separate DNS and TCP durations are unknown, and reused connections may omit connection and TLS events.",
    "The configured public base may route through a Web Adaptor or load balancer; no direct Server hop, pure TTFB, browser rendering, service execution or database duration is established.",
    "No overhead is attributed by subtracting independent reads, and a physical-target-scoped historical operation baseline is unavailable.",
)


class ServerProbeRequest(PerformanceModel):
    source: ServerSourceKey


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
    source_key: ServerSourceKey | None = None

    @model_validator(mode="after")
    def fixed_projection(self) -> Self:
        expected = SERVER_PROBE_LIMITATIONS if self.kind == "server-information" else PROBE_LIMITATIONS
        if self.label != PROBE_LABELS[self.kind] or self.limitations != list(expected):
            raise ValueError("A fixed probe label and limitations are required.")
        if (self.kind == "server-information") != (self.source_key is not None):
            raise ValueError("Only a configured Server probe requires a source key.")
        if (self.status == "completed") != (self.error_class is None):
            raise ValueError("Probe outcome and error classification must agree.")
        return self
