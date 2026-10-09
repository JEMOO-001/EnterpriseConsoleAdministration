"""Fixed Portal reads and shared admitted-probe observation helpers."""

import asyncio
import math
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from time import perf_counter_ns

import httpx

from app.clients.observer import RequestObserver, RequestSpan, unobserved
from app.clients.sharing import SharingClient, SharingError
from app.operations.catalog import ErrorClass, classify_span
from app.performance.network_phases import MAX_DURATION_MS, NetworkPhaseCollection, NetworkPhaseObserver
from app.performance.probe_models import (
    PROBE_LABELS as PROBE_LABELS,
)
from app.performance.probe_models import (
    PROBE_LIMITATIONS as PROBE_LIMITATIONS,
)
from app.performance.probe_models import (
    PerformanceProbeResult as PerformanceProbeResult,
)
from app.performance.probe_models import PortalProbeKind
from app.performance.probe_models import (
    ProbeKind as ProbeKind,
)
from app.performance.probe_models import (
    ProbeLabel as ProbeLabel,
)
from app.performance.probe_models import (
    ProbeLimitation as ProbeLimitation,
)


def _timeout_error(*, exchange_started: bool = True) -> SharingError:
    return SharingError(
        "TIMEOUT" if exchange_started else "PROBE_ADMISSION_TIMEOUT",
        "The fixed Portal probe exceeded its time budget.",
        504,
    )


class ObservedProbeRequest:
    """Keeps the actual delegated span; it never reconstructs or copies exchange facts."""

    def __init__(
        self,
        observer: RequestObserver | None,
        confirm: Callable[[], None],
        deadline_expired: Callable[[], bool],
        timeout_error: Callable[[bool], SharingError] | None = None,
    ) -> None:
        self.span: RequestSpan | None = None
        self.error: BaseException | None = None
        self._observer = observer
        self._confirm = confirm
        self._deadline_expired = deadline_expired
        self._timeout_error = timeout_error or (lambda started: _timeout_error(exchange_started=started))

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
                    self.error = self._timeout_error(span.exchange_started)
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


def validate_information(body: object) -> None:
    if not isinstance(body, dict) or not _valid_information(body):
        raise SharingError("INVALID_RESPONSE", "The fixed probe response was unexpected.")


def _validate_search(body: object) -> None:
    if not isinstance(body, dict) or not _valid_search(body):
        raise SharingError("INVALID_RESPONSE", "The fixed probe response was unexpected.")


def probe_duration(began: int) -> str | None:
    finished = perf_counter_ns()
    if type(began) is not int or type(finished) is not int or began < 0 or finished < began:
        return None
    milliseconds = (finished - began) // 1_000_000
    return str(milliseconds) if milliseconds <= MAX_DURATION_MS else None


def finish_probe_observation(
    network: NetworkPhaseObserver,
    observed: ObservedProbeRequest,
    error: BaseException | None,
    deadline_outside_exchange: bool,
    template: str,
) -> tuple[RequestSpan, ErrorClass | None, NetworkPhaseCollection]:
    """Separate logical admission/completion deadlines from actual transport failure."""
    span = observed.span or RequestSpan("GET", template)
    error_class = classify_span(span, observed.error or error)
    if deadline_outside_exchange and observed.error is None:
        error_class = ErrorClass.TIMEOUT
    transport_error = observed.error or (None if deadline_outside_exchange else error)
    transport_failed = isinstance(transport_error, httpx.RequestError) or (
        isinstance(transport_error, SharingError) and transport_error.code in ("TIMEOUT", "CONNECTION")
    )
    phases = network.finish(
        outcome="failed" if transport_failed else "completed",
        error_class=error_class if transport_failed else None,
    )
    return span, error_class, phases


class PerformanceProbeService:
    """One admitted request per run, using the configured client's existing trust boundary."""

    PROBE_TIMEOUT_SECONDS = 10

    def __init__(
        self,
        client_factory: Callable[[NetworkPhaseObserver, RequestObserver], SharingClient],
        confirm: Callable[[], None],
        observer: RequestObserver | None = None,
        on_result: Callable[[PerformanceProbeResult], Awaitable[None]] | None = None,
    ) -> None:
        self._client_factory = client_factory
        self._confirm = confirm
        self._observer = observer
        self._on_result = on_result

    async def run(self, kind: PortalProbeKind) -> PerformanceProbeResult:
        self._confirm()
        if type(kind) is not str or kind not in ("portal-information", "portal-search"):
            raise ValueError("A fixed Portal probe kind is required.")
        began = perf_counter_ns()
        network = NetworkPhaseObserver()
        deadline = asyncio.timeout(self.PROBE_TIMEOUT_SECONDS)
        observed = ObservedProbeRequest(self._observer, self._confirm, deadline.expired)
        error: BaseException | None = None
        deadline_outside_exchange = False
        try:
            async with deadline:
                self._confirm()
                client = self._client_factory(network, observed)
                if kind == "portal-information":
                    await client.read("", response_validator=validate_information)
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
        span, error_class, phases = finish_probe_observation(
            network,
            observed,
            error,
            deadline_outside_exchange,
            "sharing/rest" if kind == "portal-information" else "sharing/rest/search",
        )
        result = PerformanceProbeResult(
            kind=kind,
            label=PROBE_LABELS[kind],
            status="completed" if error_class is None else "failed",
            checked_at=datetime.now(UTC),
            duration_ms=probe_duration(began),
            http_status=span.http_status,
            arcgis_code=span.arcgis_code,
            error_class=error_class,
            network_phases=phases,
            limitations=list(PROBE_LIMITATIONS),
        )
        self._confirm()
        if self._on_result is not None:
            await self._on_result(result)
            self._confirm()
        return result
