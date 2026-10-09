"""One fixed public Server information read after current registration admission."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter_ns

import httpx

from app.auth.errors import invalid_input
from app.clients.observer import RequestObserver, RequestSpan
from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.monitoring.sources import MonitoringSourceResolver
from app.operations.catalog import ErrorClass, classify_span
from app.operations.policy import OperationsError
from app.performance.network_phases import NetworkPhaseObserver
from app.performance.probe_models import PROBE_LABELS, SERVER_PROBE_LIMITATIONS, PerformanceProbeResult
from app.performance.probes import ObservedProbeRequest, probe_duration, validate_information

_SOURCE_KEY = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_TEMPLATE = "server/rest/info"


def _server_timeout(exchange_started: bool = True) -> SharingError:
    return SharingError(
        "TIMEOUT" if exchange_started else "PROBE_ADMISSION_TIMEOUT",
        "The fixed Server information read exceeded its time budget.",
        504,
    )


class ServerInformationProbeService:
    """Registration exchanges remain trace steps, outside final Server native phases."""

    PROBE_TIMEOUT_SECONDS = 10

    def __init__(
        self,
        resolver_factory: Callable[[RequestObserver], MonitoringSourceResolver],
        client_factory: Callable[[NetworkPhaseObserver, RequestObserver], InventoryClient],
        confirm: Callable[[], None],
        observer: RequestObserver | None = None,
        on_result: Callable[[PerformanceProbeResult], Awaitable[None]] | None = None,
    ) -> None:
        self._resolver_factory, self._client_factory = resolver_factory, client_factory
        self._confirm, self._observer, self._on_result = confirm, observer, on_result

    @staticmethod
    def _admission_timeout() -> OperationsError:
        return OperationsError(
            503,
            "SERVER_PROBE_ADMISSION_TIMEOUT",
            "Current Server registration verification exceeded the fixed probe budget. No Server information read was sent.",
        )

    async def run(self, source_key: str) -> PerformanceProbeResult:
        self._confirm()
        if type(source_key) is not str or _SOURCE_KEY.fullmatch(source_key) is None:
            raise invalid_input("Choose one configured Server source.")
        began = perf_counter_ns()
        network = NetworkPhaseObserver()
        deadline = asyncio.timeout(self.PROBE_TIMEOUT_SECONDS)
        admission = ObservedProbeRequest(self._observer, self._confirm, deadline.expired, _server_timeout)
        observed = ObservedProbeRequest(self._observer, self._confirm, deadline.expired, _server_timeout)
        target_admitted = False
        error: BaseException | None = None
        deadline_outside_exchange = False
        try:
            async with deadline:
                self._confirm()
                observations = []
                target = await self._resolver_factory(admission).resolve_target(source_key, observations)
                self._confirm()
                if deadline.expired():
                    raise self._admission_timeout()
                if target is None:
                    if any(item.failure == "TARGET_UNCONFIGURED" for item in observations):
                        raise invalid_input(
                            "The selected Server has no backend configuration. No Server was contacted."
                        )
                    raise OperationsError(
                        503,
                        "SERVER_SOURCE_NOT_VERIFIED",
                        "The configured public and admin bases could not establish exactly one current Server registration. No Server information read was sent.",
                    )
                target_admitted = True
                client = self._client_factory(network, observed)
                # Public information requires no Portal or Server credential. No returned
                # token-services/owning-system address can expand the configured destination.
                await client.read(target.public, ("rest", "info"), _TEMPLATE, validate=validate_information)
                self._confirm()
        except (SharingError, httpx.RequestError) as caught:
            if not target_admitted:
                # Production admission catches ordinary safe registration failures; this
                # fallback refuses injected/alternative resolvers without fabricating facts.
                self._confirm()
                raise OperationsError(
                    503,
                    "SERVER_SOURCE_NOT_VERIFIED",
                    "Current Server registration could not be verified. No Server information read was sent.",
                ) from None
            error = caught
        except TimeoutError:
            if not target_admitted:
                self._confirm()
                raise self._admission_timeout() from None
            error = _server_timeout()
            deadline_outside_exchange = True
        except asyncio.CancelledError:
            network.finish(outcome="cancelled", error_class=ErrorClass.CANCELLED)
            raise

        self._confirm()
        span = observed.span or RequestSpan("GET", _TEMPLATE)
        actual_error = observed.error or error
        error_class = classify_span(span, actual_error)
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
        result = PerformanceProbeResult(
            kind="server-information",
            label=PROBE_LABELS["server-information"],
            source_key=source_key,
            status="completed" if error_class is None else "failed",
            checked_at=datetime.now(UTC),
            duration_ms=probe_duration(began),
            http_status=span.http_status,
            arcgis_code=span.arcgis_code,
            error_class=error_class,
            network_phases=phases,
            limitations=list(SERVER_PROBE_LIMITATIONS),
        )
        self._confirm()
        if self._on_result is not None:
            await self._on_result(result)
            self._confirm()
        return result
