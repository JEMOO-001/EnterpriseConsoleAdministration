"""One query-only measurement between bounded current sampled observations."""

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from time import perf_counter_ns
from typing import TYPE_CHECKING, Protocol

import httpx
from pydantic import SecretStr, ValidationError

from app.auth.errors import invalid_input
from app.clients.observer import RequestObserver, RequestSpan, unobserved
from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.sources import MonitoringSourceResolver, ServerAdmissionWitness
from app.operations.catalog import ErrorClass
from app.operations.policy import OperationsError
from app.performance.cohort_evidence import observation_digest, project_layer, project_lifecycle
from app.performance.cohort_models import (
    MAX_QUERY_DURATION_MS,
    CohortCapture,
    CohortQueryResult,
    CohortRefusal,
    CohortRunResponse,
)
from app.performance.network_phases import NetworkPhaseObserver
from app.performance.probes import ObservedProbeRequest, finish_probe_observation
from app.performance.service_lifecycle_admission import (
    configured_probe,
    configured_target,
    confirm_configuration,
    source_refusal,
    validate_service,
)
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry
from app.performance.service_query_probes import _validate_empty_count

if TYPE_CHECKING:
    from app.performance.cohort_storage import CohortReceipt

_KEY = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_SERVICE = "serveradmin/services/{service}"
_LIFECYCLE = _SERVICE + "/lifecycleinfos"
_LAYER = "service/rest/services/{service}/{type}/{layer}"
_QUERY = _LAYER + "/query"


class CohortWriter(Protocol):
    async def begin(self, probe: str, source: str) -> "CohortReceipt": ...

    async def stage(self, receipt: "CohortReceipt", capture: CohortCapture) -> None: ...


def _unavailable() -> OperationsError:
    return OperationsError(
        503,
        "SERVICE_COHORT_OBSERVATION_UNAVAILABLE",
        "Current service observations could not be verified; no comparable query measurement was admitted.",
    )


def _timeout() -> OperationsError:
    return OperationsError(
        504,
        "SERVICE_COHORT_TIMEOUT",
        "The observed service query exceeded its fixed overall budget; the result was withheld.",
    )


def _query_timeout(started: bool = True) -> SharingError:
    return SharingError(
        "TIMEOUT" if started else "PROBE_ADMISSION_TIMEOUT",
        "The fixed service query exceeded its query-only budget.",
        504,
    )


class _QueryTimer:
    """Exclude recorder entry/exit persistence from the actual query interval."""

    def __init__(self, observer: RequestObserver | None, clock: Callable[[], int]):
        self._observer, self._clock = observer, clock
        self.duration_ms: str | None = None

    @asynccontextmanager
    async def request(
        self, method: str, endpoint: str, target: str | None = None
    ) -> AsyncIterator[RequestSpan]:
        observe = self._observer.request if self._observer is not None else unobserved
        async with observe(method, endpoint, target) as span:
            began = self._clock()
            try:
                yield span
            finally:
                ended = self._clock()
                if type(began) is int and type(ended) is int and 0 <= began <= ended:
                    duration = (ended - began) // 1_000_000
                    if duration <= MAX_QUERY_DURATION_MS:
                        self.duration_ms = str(duration)


class CohortQueryProbeService:
    DEADLINE_SECONDS = 90.0
    QUERY_TIMEOUT_SECONDS = 10.0

    def __init__(
        self,
        client: InventoryClient,
        registry: TargetRegistry,
        probes: ServiceProbeRegistry,
        current_configuration: Callable[[], tuple[TargetRegistry, ServiceProbeRegistry]],
        confirm: Callable[[], None],
        writer: CohortWriter,
        final_client_factory: Callable[[NetworkPhaseObserver, RequestObserver], InventoryClient],
        observer: RequestObserver | None = None,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        monotonic_ns: Callable[[], int] = perf_counter_ns,
    ):
        self._client, self._registry, self._probes = client, registry, probes
        self._current_configuration, self._confirm, self._writer = current_configuration, confirm, writer
        self._final_client_factory, self._observer = final_client_factory, observer
        self._clock, self._monotonic_ns = clock, monotonic_ns

    def _now(self, previous: datetime | None = None) -> datetime:
        now = self._clock()
        if (
            type(now) is not datetime
            or now.tzinfo is None
            or now.utcoffset() != timedelta(0)
            or previous is not None
            and now < previous
        ):
            raise OperationsError(
                409,
                "SERVICE_COHORT_CLOCK_CHANGED",
                "The UTC capture clock could not be confirmed; the result was withheld.",
            )
        return now

    async def run(self, probe_key: str) -> CohortRunResponse:
        self._confirm()
        if type(probe_key) is not str or _KEY.fullmatch(probe_key) is None:
            raise invalid_input("Choose one configured service probe.")
        try:
            probe = configured_probe(self._probes, probe_key)
            if probe is None:
                raise invalid_input("Choose one configured service probe.")
            target = configured_target(self._registry, probe.source)
        except (ValidationError, ValueError, TypeError, AttributeError):
            raise _unavailable() from None
        if probe.service_kind == "FeatureServer" and probe.lifecycle_admin_kind != "MapServer":
            raise OperationsError(
                503,
                "SERVICE_LIFECYCLE_UNSUPPORTED_KIND",
                "Observed queries require a configured MapServer or an explicit MapServer administrative mapping for a FeatureServer probe; no native source was contacted.",
            )

        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.DEADLINE_SECONDS
        witness: ServerAdmissionWitness | None = None
        now = self._now()

        def fence() -> None:
            nonlocal now
            confirm_configuration(probe, target, witness, self._current_configuration, self._confirm)
            if loop.time() >= deadline:
                raise _timeout()
            now = self._now(now)

        client = self._client.with_confirmation(fence)
        resolver = MonitoringSourceResolver(client, TargetRegistry([target]))
        path = ("services", *probe.service_path[:-1], f"{probe.service_path[-1]}.MapServer")
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                fence()
                receipt = await self._writer.begin(probe.key, probe.source)
                fence()
                started_at = now
                registered = await resolver.resolve_registration(probe.source, [])
                fence()
                if registered is None:
                    raise source_refusal()
                witness = registered.witness
                fence()
                token = await client.exchange(target.public)
                fence()
                await client.read(
                    target.admin,
                    path,
                    _SERVICE,
                    token=token,
                    validate=lambda body: validate_service(probe, body),
                )
                fence()
                layer = await client.read(
                    target.public,
                    probe.layer_segments,
                    _LAYER,
                    token=token,
                    validate=lambda body: project_layer(probe, body),
                )
                fence()
                lifecycle = await client.read(
                    target.admin,
                    (*path, "lifecycleinfos"),
                    _LIFECYCLE,
                    token=token,
                    validate=project_lifecycle,
                )
                fence()
                before = observation_digest(
                    probe,
                    target,
                    witness,
                    project_layer(probe, layer.body),
                    project_lifecycle(lifecycle.body),
                )
                query = await self._query(probe, target, token, fence, lambda: now)
                fence()

                # A failed supporting read cannot rewrite the actual query outcome.
                # Current registration/configuration/session admission still must finish.
                after_lifecycle = after_layer = None
                for operation in ("lifecycle", "layer"):
                    try:
                        if operation == "lifecycle":
                            response = await client.read(
                                target.admin,
                                (*path, "lifecycleinfos"),
                                _LIFECYCLE,
                                token=token,
                                validate=project_lifecycle,
                            )
                            after_lifecycle = project_lifecycle(response.body)
                        else:
                            response = await client.read(
                                target.public,
                                probe.layer_segments,
                                _LAYER,
                                token=token,
                                validate=lambda body: project_layer(probe, body),
                            )
                            after_layer = project_layer(probe, response.body)
                    except SharingError:
                        fence()
                    fence()
                await client.read(
                    target.admin,
                    path,
                    _SERVICE,
                    token=token,
                    validate=lambda body: validate_service(probe, body),
                )
                fence()
                final = await resolver.resolve_registration(probe.source, [])
                fence()
                if final is None or final.witness != witness:
                    raise source_refusal()
                after = (
                    observation_digest(probe, target, witness, after_layer, after_lifecycle)
                    if after_layer is not None and after_lifecycle is not None
                    else None
                )
                refusal: CohortRefusal | None = None
                if query.status == "failed":
                    refusal = "query_failed"
                elif query.duration_ms is None:
                    refusal = "clock_changed"
                elif after is None:
                    refusal = "observation_unavailable"
                elif before != after:
                    refusal = "observations_changed"
                capture = CohortCapture(
                    started_at=started_at,
                    completed_at=now,
                    before_digest=before,
                    after_digest=after,
                    query=query,
                    refusal=refusal,
                )
                fence()
                await self._writer.stage(receipt, capture)
                fence()
                result = CohortRunResponse(query=query)
                fence()
        except TimeoutError:
            self._confirm()
            raise _timeout() from None
        except SharingError as error:
            fence()
            if error.code == "SERVICE_LIFECYCLE_SERVICE_NOT_VERIFIED":
                raise source_refusal() from None
            raise _unavailable() from None
        fence()
        return result

    async def _query(
        self,
        probe: ConfiguredServiceProbe,
        target: InventoryTarget,
        token: SecretStr,
        fence: Callable[[], None],
        current_time: Callable[[], datetime],
    ) -> CohortQueryResult:
        network = NetworkPhaseObserver()
        budget = asyncio.timeout(self.QUERY_TIMEOUT_SECONDS)
        query_deadline = asyncio.get_running_loop().time() + self.QUERY_TIMEOUT_SECONDS
        timer = _QueryTimer(self._observer, self._monotonic_ns)

        def query_fence() -> None:
            fence()
            if asyncio.get_running_loop().time() >= query_deadline:
                raise _query_timeout(observed.span is not None and observed.span.exchange_started)

        observed = ObservedProbeRequest(timer, query_fence, budget.expired, _query_timeout)
        error: BaseException | None = None
        outside = False
        try:
            async with budget:
                final = self._final_client_factory(network, observed)
                if not isinstance(final, InventoryClient) or not self._client.shares_credential(final):
                    raise source_refusal()
                final = final.with_confirmation(query_fence)
                await final.read(
                    target.public,
                    (*probe.layer_segments, "query"),
                    _QUERY,
                    token=token,
                    params={"where": "1=0", "returnCountOnly": "true", "returnGeometry": "false"},
                    validate=_validate_empty_count,
                )
        except (SharingError, httpx.RequestError) as caught:
            error = caught
        except TimeoutError:
            error, outside = _query_timeout(), True
        except asyncio.CancelledError:
            network.finish(outcome="cancelled", error_class=ErrorClass.CANCELLED)
            raise
        fence()
        span, error_class, phases = finish_probe_observation(network, observed, error, outside, _QUERY)
        result = CohortQueryResult(
            probe=probe.key,
            source=probe.source,
            status="completed" if error_class is None else "failed",
            checked_at=current_time(),
            duration_ms=timer.duration_ms,
            http_status=span.http_status,
            arcgis_code=span.arcgis_code,
            error_class=error_class,
            returned_count=0 if error_class is None else None,
            network_phases=phases,
        )
        fence()
        return result
