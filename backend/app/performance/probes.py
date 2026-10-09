"""Two explicit, fixed Portal reads with private native timing evidence."""

import asyncio
import math
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from time import perf_counter_ns
from typing import Annotated, Literal

import httpx
from pydantic import AwareDatetime, Field

from app.clients.observer import RequestObserver, RequestSpan, unobserved
from app.clients.sharing import SharingClient, SharingError
from app.operations.catalog import ErrorClass, classify_span
from app.performance.models import ArcgisCode, DurationMs, HttpStatus, PerformanceModel
from app.performance.network_phases import MAX_DURATION_MS, NetworkPhaseCollection, NetworkPhaseObserver

ProbeKind = Literal["portal-information", "portal-search"]
ProbeLabel = Literal["Portal Sharing information", "Authenticated Portal search"]
PROBE_LABELS: dict[ProbeKind, ProbeLabel] = {
    "portal-information": "Portal Sharing information",
    "portal-search": "Authenticated Portal search",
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


def _timeout_error(*, exchange_started: bool = True) -> SharingError:
    return SharingError(
        "TIMEOUT" if exchange_started else "PROBE_ADMISSION_TIMEOUT",
        "The fixed Portal probe exceeded its time budget.",
        504,
    )


class _ObservedRequest:
    """Keeps the actual delegated span; it never reconstructs or copies exchange facts."""

    def __init__(
        self,
        observer: RequestObserver | None,
        confirm: Callable[[], None],
        deadline_expired: Callable[[], bool],
    ) -> None:
        self.span: RequestSpan | None = None
        self.error: BaseException | None = None
        self._observer = observer
        self._confirm = confirm
        self._deadline_expired = deadline_expired

    @asynccontextmanager
    async def request(
        self, method: str, endpoint: str, target: str | None = None
    ) -> AsyncIterator[RequestSpan]:
        observe = self._observer.request if self._observer is not None else unobserved
        async with observe(method, endpoint, target) as span:
            self.span = span
            try:
                self._confirm()
                yield span
            except BaseException as error:
                # Translate only our own budget cancellation while still inside the real
                # recorder context. Caller cancellation retains its original semantics.
                if isinstance(error, asyncio.CancelledError) and self._deadline_expired():
                    self.error = _timeout_error(exchange_started=span.exchange_started)
                    raise self.error from None
                self.error = error
                raise


def _valid_information(body: dict) -> bool:
    value = body.get("currentVersion")
    if type(value) is int:
        return 0 < value <= 2**63 - 1
    if type(value) is float:
        return math.isfinite(value) and 0 < value <= 2**63 - 1
    # Portal versions can be native decimal strings. Do not coerce booleans,
    # collections, unbounded numbers, nonfinite values or arbitrary text.
    if type(value) is str and re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,8})?", value):
        return float(value) > 0
    return False


def _valid_search(body: dict) -> bool:
    total, start, num, next_start = (body.get(key) for key in ("total", "start", "num", "nextStart"))
    results = body.get("results")
    return (
        type(total) is int
        and 0 <= total <= 10_000
        and type(start) is int
        and start == 1
        and type(num) is int
        and num in (0, 1)
        and type(next_start) is int
        and next_start in (-1, 2)
        and type(results) is list
        and len(results) <= 1
        and all(type(item) is dict for item in results)
        and num == len(results)
        and total >= num
        and (total != 0 or next_start == -1)
    )


def _validate_information(body: object) -> None:
    if not isinstance(body, dict) or not _valid_information(body):
        raise SharingError("INVALID_RESPONSE", "The fixed probe response was unexpected.")


def _validate_search(body: object) -> None:
    if not isinstance(body, dict) or not _valid_search(body):
        raise SharingError("INVALID_RESPONSE", "The fixed probe response was unexpected.")


def _duration(began: int) -> str | None:
    finished = perf_counter_ns()
    if type(began) is not int or type(finished) is not int or began < 0 or finished < began:
        return None
    milliseconds = (finished - began) // 1_000_000
    return str(milliseconds) if milliseconds <= MAX_DURATION_MS else None


class PerformanceProbeService:
    """One admitted request per run, using the configured client's existing trust boundary."""

    PROBE_TIMEOUT_SECONDS = 10

    def __init__(
        self,
        client_factory: Callable[[NetworkPhaseObserver, RequestObserver], SharingClient],
        confirm: Callable[[], None],
        observer: RequestObserver | None = None,
    ) -> None:
        self._client_factory = client_factory
        self._confirm = confirm
        self._observer = observer

    async def run(self, kind: ProbeKind) -> PerformanceProbeResult:
        self._confirm()
        if type(kind) is not str or kind not in PROBE_LABELS:
            raise ValueError("A fixed Portal probe kind is required.")
        began = perf_counter_ns()
        network = NetworkPhaseObserver()
        deadline = asyncio.timeout(self.PROBE_TIMEOUT_SECONDS)
        observed = _ObservedRequest(self._observer, self._confirm, deadline.expired)
        error: BaseException | None = None
        deadline_outside_exchange = False
        try:
            async with deadline:
                self._confirm()
                client = self._client_factory(network, observed)
                if kind == "portal-information":
                    await client.read("", response_validator=_validate_information)
                else:
                    await client.read(
                        "search",
                        {"q": "*", "num": 1, "start": 1},
                        response_validator=_validate_search,
                    )
                self._confirm()
        except (SharingError, httpx.RequestError) as caught:
            error = caught
        except TimeoutError:
            error = _timeout_error()
            deadline_outside_exchange = True
        except asyncio.CancelledError:
            network.finish(outcome="cancelled", error_class=ErrorClass.CANCELLED)
            raise

        self._confirm()
        span = observed.span or RequestSpan(
            "GET", "sharing/rest" if kind == "portal-information" else "sharing/rest/search"
        )
        actual_error = observed.error or error
        error_class = classify_span(span, actual_error)
        if deadline_outside_exchange and observed.error is None:
            error_class = ErrorClass.TIMEOUT
        # An observer's admission or completion writes can exhaust the Console
        # budget without any failed transport. Preserve that distinction.
        transport_error = observed.error or (None if deadline_outside_exchange else error)
        transport_failed = isinstance(transport_error, httpx.RequestError) or (
            isinstance(transport_error, SharingError) and transport_error.code in ("TIMEOUT", "CONNECTION")
        )
        phases = network.finish(
            outcome="failed" if transport_failed else "completed",
            error_class=error_class if transport_failed else None,
        )
        result = PerformanceProbeResult(
            kind=kind,
            label=PROBE_LABELS[kind],
            status="completed" if error_class is None else "failed",
            checked_at=datetime.now(UTC),
            duration_ms=_duration(began),
            http_status=span.http_status,
            arcgis_code=span.arcgis_code,
            error_class=error_class,
            network_phases=phases,
            limitations=list(PROBE_LIMITATIONS),
        )
        self._confirm()
        return result
