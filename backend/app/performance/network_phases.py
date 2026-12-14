"""Bounded, private observations of the pinned httpcore 1.0.9 trace vocabulary.

The callback information is deliberately opaque: it may contain credentials,
requests, streams or exceptions. Storage happens only after the transport ends.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from time import perf_counter_ns
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from app.operations.catalog import ErrorClass
from app.performance.types import DurationMs, PerformanceModel

log = logging.getLogger("enterprise_console.performance")

MAX_EVENTS = 64
MAX_CYCLES = 16
MAX_DURATION_MS = 2**63 - 1


class NetworkPhaseCode(StrEnum):
    CONNECT = "connection_name_lookup_tcp"
    TLS = "tls_negotiation"
    SEND_HEADERS = "http11_request_headers"
    SEND_BODY = "http11_request_body"
    RECEIVE_HEADERS = "http11_response_headers"
    RECEIVE_BODY = "http11_response_body"
    RESPONSE_CLOSE = "http11_response_close"


PhaseLabel = Literal[
    "Connection (combined name lookup and TCP)",
    "TLS negotiation",
    "HTTP/1.1 request headers",
    "HTTP/1.1 request body",
    "HTTP/1.1 response headers wait",
    "HTTP/1.1 response body stream",
    "HTTP/1.1 response close",
]
PHASE_LABELS: dict[NetworkPhaseCode, PhaseLabel] = {
    NetworkPhaseCode.CONNECT: "Connection (combined name lookup and TCP)",
    NetworkPhaseCode.TLS: "TLS negotiation",
    NetworkPhaseCode.SEND_HEADERS: "HTTP/1.1 request headers",
    NetworkPhaseCode.SEND_BODY: "HTTP/1.1 request body",
    NetworkPhaseCode.RECEIVE_HEADERS: "HTTP/1.1 response headers wait",
    NetworkPhaseCode.RECEIVE_BODY: "HTTP/1.1 response body stream",
    NetworkPhaseCode.RESPONSE_CLOSE: "HTTP/1.1 response close",
}
NativeEventName = Literal[
    "connection.connect_tcp.started",
    "connection.connect_tcp.complete",
    "connection.connect_tcp.failed",
    "connection.start_tls.started",
    "connection.start_tls.complete",
    "connection.start_tls.failed",
    "http11.send_request_headers.started",
    "http11.send_request_headers.complete",
    "http11.send_request_headers.failed",
    "http11.send_request_body.started",
    "http11.send_request_body.complete",
    "http11.send_request_body.failed",
    "http11.receive_response_headers.started",
    "http11.receive_response_headers.complete",
    "http11.receive_response_headers.failed",
    "http11.receive_response_body.started",
    "http11.receive_response_body.complete",
    "http11.receive_response_body.failed",
    "http11.response_closed.started",
    "http11.response_closed.complete",
    "http11.response_closed.failed",
]
EventState = Literal["started", "complete", "failed"]
PhaseStatus = Literal["complete", "failed", "cancelled", "incomplete"]
TraceIssue = Literal[
    "unsupported_event",
    "event_limit",
    "cycle_limit",
    "duplicate_start",
    "unmatched_terminal",
    "repeated_phase",
    "overlapping_events",
    "missing_terminal",
    "unobserved_phases",
    "transport_failed",
    "transport_cancelled",
    "monotonic_clock_error",
    "invalid_monotonic_interval",
    "wall_clock_error",
    "reversed_wall_clock",
]
_PREFIXES = {
    "connection.connect_tcp": NetworkPhaseCode.CONNECT,
    "connection.start_tls": NetworkPhaseCode.TLS,
    "http11.send_request_headers": NetworkPhaseCode.SEND_HEADERS,
    "http11.send_request_body": NetworkPhaseCode.SEND_BODY,
    "http11.receive_response_headers": NetworkPhaseCode.RECEIVE_HEADERS,
    "http11.receive_response_body": NetworkPhaseCode.RECEIVE_BODY,
    "http11.response_closed": NetworkPhaseCode.RESPONSE_CLOSE,
}
_EVENTS: dict[str, tuple[NetworkPhaseCode, EventState]] = {
    f"{prefix}.{state}": (code, state)
    for prefix, code in _PREFIXES.items()
    for state in ("started", "complete", "failed")
}
_AMBIGUOUS = frozenset(
    ("duplicate_start", "unmatched_terminal", "repeated_phase", "overlapping_events", "event_limit")
)


class NetworkPhase(PerformanceModel):
    cycle: Annotated[int, Field(strict=True, ge=1, le=MAX_CYCLES)]
    code: NetworkPhaseCode
    label: PhaseLabel
    status: PhaseStatus
    started_at: AwareDatetime | None
    finished_at: AwareDatetime | None
    duration_ms: DurationMs | None
    error_class: ErrorClass | None
    issues: Annotated[list[TraceIssue], Field(max_length=15)]

    @model_validator(mode="after")
    def fixed_label(self) -> Self:
        if self.label != PHASE_LABELS[self.code]:
            raise ValueError("A fixed native phase label is required.")
        return self


class NetworkPhaseCollection(PerformanceModel):
    status: Literal["complete", "partial"]
    phases: Annotated[list[NetworkPhase], Field(max_length=MAX_CYCLES)]
    native_event_names: Annotated[list[NativeEventName], Field(max_length=MAX_EVENTS)]
    unobserved_phase_codes: Annotated[list[NetworkPhaseCode], Field(max_length=7)]
    issues: Annotated[list[TraceIssue], Field(max_length=15)]
    error_class: ErrorClass | None


@dataclass(frozen=True)
class _Capture:
    monotonic_ns: int | None
    at: datetime | None


@dataclass
class _Cycle:
    code: NetworkPhaseCode
    start: _Capture | None = None
    finish: _Capture | None = None
    terminal: Literal["complete", "failed"] | None = None
    issues: set[TraceIssue] = field(default_factory=set)


def _now() -> datetime:
    return datetime.now(UTC)


class NetworkPhaseObserver:
    """One request's async trace callback; no I/O, body access or storage writes."""

    def __init__(
        self,
        *,
        monotonic_ns: Callable[[], int] = perf_counter_ns,
        wall_clock: Callable[[], datetime] = _now,
    ) -> None:
        self._monotonic_ns = monotonic_ns
        self._wall_clock = wall_clock
        self._events: list[str] = []
        self._cycles: list[_Cycle] = []
        self._active: dict[NetworkPhaseCode, _Cycle] = {}
        self._seen: set[NetworkPhaseCode] = set()
        self._issues: set[TraceIssue] = set()
        self._result: NetworkPhaseCollection | None = None

    def _capture(self) -> tuple[_Capture, set[TraceIssue]]:
        issues: set[TraceIssue] = set()
        try:
            native = self._monotonic_ns()
            if type(native) is not int or native < 0:
                native = None
                issues.add("monotonic_clock_error")
        except Exception as error:
            log.debug("Monotonic clock capture failed: %s", type(error).__name__)
            native = None
            issues.add("monotonic_clock_error")
        try:
            at = self._wall_clock()
            if not isinstance(at, datetime) or at.tzinfo is None or at.utcoffset() is None:
                at = None
                issues.add("wall_clock_error")
            else:
                at = at.astimezone(UTC)
        except Exception as error:
            log.debug("Wall clock capture failed: %s", type(error).__name__)
            at = None
            issues.add("wall_clock_error")
        return _Capture(native, at), issues

    async def trace(self, name: str, info: object) -> None:
        # Never inspect, stringify, copy or retain info, even on a failed event.
        if self._result is not None:
            return
        if type(name) is not str or name not in _EVENTS:
            self._issues.add("unsupported_event")
            return
        if len(self._events) >= MAX_EVENTS:
            self._issues.add("event_limit")
            for cycle in self._active.values():
                cycle.issues.add("event_limit")
            return
        self._events.append(name)
        capture, issues = self._capture()
        code, state = _EVENTS[name]
        self._issues.update(issues)
        if state == "started":
            self._start(code, capture, issues)
        else:
            self._terminal(code, state, capture, issues)

    def _start(self, code: NetworkPhaseCode, capture: _Capture, issues: set[TraceIssue]) -> None:
        if code in self._seen:
            issues.add("repeated_phase")
            for cycle in self._cycles:
                if cycle.code == code:
                    cycle.issues.add("repeated_phase")
        if code in self._active:
            self._active.pop(code).issues.add("duplicate_start")
            issues.add("duplicate_start")
        if self._active:
            issues.add("overlapping_events")
            for cycle in self._active.values():
                cycle.issues.add("overlapping_events")
        self._seen.add(code)
        self._issues.update(issues)
        if len(self._cycles) >= MAX_CYCLES:
            self._issues.add("cycle_limit")
            return
        cycle = _Cycle(code=code, start=capture, issues=issues)
        self._cycles.append(cycle)
        self._active[code] = cycle

    def _terminal(
        self,
        code: NetworkPhaseCode,
        state: Literal["complete", "failed"],
        capture: _Capture,
        issues: set[TraceIssue],
    ) -> None:
        cycle = self._active.pop(code, None)
        if cycle is None:
            issues.add("unmatched_terminal")
            if code in self._seen:
                issues.add("repeated_phase")
                for previous in self._cycles:
                    if previous.code == code:
                        previous.issues.add("repeated_phase")
            self._seen.add(code)
            if len(self._cycles) >= MAX_CYCLES:
                self._issues.update(issues)
                self._issues.add("cycle_limit")
                return
            cycle = _Cycle(code=code, issues=issues)
            self._cycles.append(cycle)
        cycle.finish, cycle.terminal = capture, state
        cycle.issues.update(issues)
        self._issues.update(issues)

    def finish(
        self,
        *,
        outcome: Literal["completed", "failed", "cancelled"] = "completed",
        error_class: ErrorClass | None = None,
    ) -> NetworkPhaseCollection:
        if self._result is not None:
            return self._result
        if outcome not in ("completed", "failed", "cancelled"):
            raise ValueError("A fixed transport outcome is required.")
        safe_error = error_class if isinstance(error_class, ErrorClass) else None
        if outcome != "completed":
            self._issues.add("transport_cancelled" if outcome == "cancelled" else "transport_failed")
        phases = [
            self._project(cycle, index + 1, outcome, safe_error) for index, cycle in enumerate(self._cycles)
        ]
        unobserved = [code for code in NetworkPhaseCode if code not in self._seen]
        if unobserved:
            self._issues.add("unobserved_phases")
        for phase in phases:
            self._issues.update(phase.issues)
            if phase.status == "failed":
                self._issues.add("transport_failed")
        self._result = NetworkPhaseCollection(
            status="partial" if self._issues else "complete",
            phases=phases,
            native_event_names=self._events,
            unobserved_phase_codes=unobserved,
            issues=sorted(self._issues),
            error_class=safe_error if outcome != "completed" else None,
        )
        return self._result

    def _project(
        self,
        cycle: _Cycle,
        number: int,
        outcome: str,
        error_class: ErrorClass | None,
    ) -> NetworkPhase:
        issues = set(cycle.issues)
        start, finish = cycle.start, cycle.finish
        duration = None
        if cycle.terminal is None:
            issues.add("missing_terminal")
        if start is not None and finish is not None:
            if start.at is not None and finish.at is not None and finish.at < start.at:
                issues.add("reversed_wall_clock")
            if start.monotonic_ns is not None and finish.monotonic_ns is not None:
                elapsed_ns = finish.monotonic_ns - start.monotonic_ns
                if elapsed_ns < 0 or elapsed_ns // 1_000_000 > MAX_DURATION_MS:
                    issues.add("invalid_monotonic_interval")
                elif not issues.intersection(_AMBIGUOUS):
                    duration = str(elapsed_ns // 1_000_000)
        status: PhaseStatus = "complete"
        if cycle.terminal == "failed":
            status = "cancelled" if outcome == "cancelled" else "failed"
        elif cycle.terminal is None and outcome == "cancelled":
            status = "cancelled"
        elif cycle.terminal is None or issues.intersection(_AMBIGUOUS) or duration is None:
            status = "incomplete"
        return NetworkPhase(
            cycle=number,
            code=cycle.code,
            label=PHASE_LABELS[cycle.code],
            status=status,
            started_at=None if start is None else start.at,
            finished_at=None if finish is None else finish.at,
            duration_ms=duration,
            error_class=error_class if status in ("failed", "cancelled") else None,
            issues=sorted(issues),
        )
