"""One fixed empty-count query after current registration and layer admission."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter_ns

import httpx

from app.auth.errors import invalid_input
from app.clients.observer import RequestObserver
from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.monitoring.sources import MonitoringSourceResolver
from app.operations.catalog import ErrorClass
from app.operations.policy import OperationsError
from app.performance.network_phases import NetworkPhaseObserver
from app.performance.probe_models import PROBE_LABELS, SERVICE_PROBE_LIMITATIONS, PerformanceProbeResult
from app.performance.probes import ObservedProbeRequest, finish_probe_observation, probe_duration
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry

_KEY = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_LAYER_TEMPLATE = "service/rest/services/{service}/{type}/{layer}"
_QUERY_TEMPLATE = _LAYER_TEMPLATE + "/query"


def _query_timeout(exchange_started: bool = True) -> SharingError:
    return SharingError(
        "TIMEOUT" if exchange_started else "PROBE_ADMISSION_TIMEOUT",
        "The fixed service empty-count query exceeded its time budget.",
        504,
    )


def _validate_layer(probe: ConfiguredServiceProbe, body: dict) -> None:
    capabilities = body.get("capabilities")
    if (
        type(body.get("id")) is not int
        or body["id"] != probe.layer_id
        or body.get("type") != "Feature Layer"
        or type(capabilities) is not str
        or len(capabilities) > 256
        or not capabilities.isascii()
        or not capabilities.isprintable()
    ):
        raise SharingError("INVALID_RESPONSE", "Current configured feature-layer metadata was not verified.")
    tokens = {token.strip() for token in capabilities.split(",")}
    required = {"Query", "Data"} if probe.service_kind == "MapServer" else {"Query"}
    if not required <= tokens:
        raise SharingError("NOT_VISIBLE", "The configured feature layer did not establish query capability.")


def _validate_empty_count(body: dict) -> None:
    if type(body.get("count")) is not int or body["count"] != 0:
        raise SharingError("INVALID_RESPONSE", "The fixed empty-count query did not return an integer zero.")


class ServiceQueryProbeService:
    PROBE_TIMEOUT_SECONDS = 10

    def __init__(
        self,
        registry: ServiceProbeRegistry,
        resolver_factory: Callable[[RequestObserver], MonitoringSourceResolver],
        admission_client_factory: Callable[[RequestObserver], InventoryClient],
        final_client_factory: Callable[[NetworkPhaseObserver, RequestObserver], InventoryClient],
        confirm: Callable[[], None],
        observer: RequestObserver | None = None,
        on_result: Callable[[PerformanceProbeResult], Awaitable[None]] | None = None,
    ) -> None:
        self._registry, self._resolver_factory = registry, resolver_factory
        self._admission_client_factory, self._final_client_factory = (
            admission_client_factory,
            final_client_factory,
        )
        self._confirm, self._observer, self._on_result = confirm, observer, on_result

    @staticmethod
    def _admission_timeout() -> OperationsError:
        return OperationsError(
            503,
            "SERVICE_PROBE_ADMISSION_TIMEOUT",
            "Current service admission exceeded the fixed probe budget. No service query was sent.",
        )

    @staticmethod
    def _not_verified() -> OperationsError:
        return OperationsError(
            503,
            "SERVICE_PROBE_NOT_VERIFIED",
            "Current registration, scoped credential or feature-layer query capability could not be verified. No service query was sent.",
        )

    async def run(self, probe_key: str) -> PerformanceProbeResult:
        self._confirm()
        if type(probe_key) is not str or _KEY.fullmatch(probe_key) is None:
            raise invalid_input("Choose one configured service probe.")
        probe = self._registry.get(probe_key)
        if probe is None:
            raise invalid_input(
                "The selected service probe has no backend configuration. No source was contacted."
            )
        began = perf_counter_ns()
        network = NetworkPhaseObserver()
        deadline = asyncio.timeout(self.PROBE_TIMEOUT_SECONDS)
        admission = ObservedProbeRequest(self._observer, self._confirm, deadline.expired, _query_timeout)
        observed = ObservedProbeRequest(self._observer, self._confirm, deadline.expired, _query_timeout)
        query_admitted = False
        error: BaseException | None = None
        deadline_outside_exchange = False
        try:
            async with deadline:
                observations = []
                target = await self._resolver_factory(admission).resolve_target(probe.source, observations)
                self._confirm()
                if deadline.expired():
                    raise self._admission_timeout()
                if target is None:
                    raise self._not_verified()
                client = self._admission_client_factory(admission)
                token = await client.exchange(target.public)
                self._confirm()
                await client.read(
                    target.public,
                    probe.layer_segments,
                    _LAYER_TEMPLATE,
                    token=token,
                    validate=lambda body: _validate_layer(probe, body),
                )
                self._confirm()
                if deadline.expired():
                    raise self._admission_timeout()
                query_admitted = True
                final = self._final_client_factory(network, observed)
                await final.read(
                    target.public,
                    (*probe.layer_segments, "query"),
                    _QUERY_TEMPLATE,
                    token=token,
                    params={"where": "1=0", "returnCountOnly": "true", "returnGeometry": "false"},
                    validate=_validate_empty_count,
                )
                self._confirm()
        except (SharingError, httpx.RequestError) as caught:
            if not query_admitted:
                self._confirm()
                if deadline.expired():
                    raise self._admission_timeout() from None
                raise self._not_verified() from None
            error = caught
        except TimeoutError:
            if not query_admitted:
                self._confirm()
                raise self._admission_timeout() from None
            error = _query_timeout()
            deadline_outside_exchange = True
        except asyncio.CancelledError:
            network.finish(outcome="cancelled", error_class=ErrorClass.CANCELLED)
            raise

        self._confirm()
        span, error_class, phases = finish_probe_observation(
            network, observed, error, deadline_outside_exchange, _QUERY_TEMPLATE
        )
        result = PerformanceProbeResult(
            kind="service-empty-count",
            label=PROBE_LABELS["service-empty-count"],
            source_key=probe.source,
            service_key=probe.key,
            returned_count=0 if error_class is None else None,
            status="completed" if error_class is None else "failed",
            checked_at=datetime.now(UTC),
            duration_ms=probe_duration(began),
            http_status=span.http_status,
            arcgis_code=span.arcgis_code,
            error_class=error_class,
            network_phases=phases,
            limitations=list(SERVICE_PROBE_LIMITATIONS),
        )
        self._confirm()
        if self._on_result is not None:
            await self._on_result(result)
            self._confirm()
        return result
