import asyncio
import random
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx

from app.clients.observer import LastSpan, RequestSpan
from app.clients.portal import PORTAL_PROBES, PortalClient, ProbeDefinition
from app.core.config import Settings
from app.health.models import HealthOverview, HealthStatus, ProbeResult, overall_status
from app.operations.catalog import GUIDANCE, ErrorClass, classify_reported, failure_message
from app.operations.records import JobRecord
from app.operations.traces import JobTrace
from app.operations.worker import Checkpoint, JobOutcome

# Only failures that a later attempt can plausibly change are retried.
TRANSIENT = frozenset({"TIMEOUT", "CONNECTION", "HTTP_SERVER"})


class HealthCollector:
    """The public Portal health collector, run as a durable job.

    It uses the existing independent probes: the fixed configured HTTPS Portal, verified TLS, no
    redirects, bounded response bodies, and the request gate shared with signed-in reads. No
    browser session or Portal credential is used, so a queued job never depends on a sign-in.
    """

    kind = "portal_health"
    # Read-only GET probes: running them again after an interruption cannot change Portal.
    replay_safe = True
    timeout_seconds = 90
    # Three attempts: the probes stay sequential on purpose. Running them
    # concurrently would start both trace steps at once, so a failure of the
    # first would no longer leave the second honestly "skipped" -- and a
    # shutdown or time budget would interrupt a step that never started.
    # Cutting retries would only save ~1 s on failure paths while weakening
    # transient-failure handling the trace evidence pins. The sequential cost
    # is one extra round trip per refresh at most (two probes).
    ATTEMPTS = 3
    BACKOFF_SECONDS = 0.5
    MAX_RESULT_BYTES = 16 * 1024

    def __init__(
        self,
        http: httpx.AsyncClient,
        settings: Settings,
        gate: asyncio.Semaphore,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        jitter: Callable[[], float] = random.random,
    ):
        self._http = http
        self._settings = settings
        self._gate = gate
        self._sleep = sleep
        self._jitter = jitter

    async def run(self, job: JobRecord, trace: JobTrace, checkpoint: Checkpoint) -> JobOutcome:
        capture = LastSpan()
        portal = PortalClient(
            self._http,
            self._settings.portal_url,
            self._settings.slow_threshold_ms,
            gate=self._gate,
            observer=capture,
        )
        steps = await trace.plan([(probe.name, "GET", probe.path) for probe in PORTAL_PROBES])
        checks: list[ProbeResult] = []
        for definition, step in zip(PORTAL_PROBES, steps, strict=True):
            await checkpoint()
            step = await trace.start(step)
            result, span, retries = await self._probe(portal, capture, definition, checkpoint)
            failed = result.status in (HealthStatus.UNKNOWN, HealthStatus.DOWN)
            error_class = classify_reported(span.failure) if failed else None
            await trace.complete(
                step,
                error_class=error_class,
                http_status=result.http_status,
                arcgis_code=span.arcgis_code,
                retries=retries,
                message=failure_message(error_class, result.http_status, span.arcgis_code)
                if error_class
                else result.message,
                recovery=(result.next_step or GUIDANCE[error_class][1]) if error_class else None,
            )
            checks.append(result)
        return self._outcome(trace.trace_id, checks)

    async def _probe(
        self, portal: PortalClient, capture: LastSpan, definition: ProbeDefinition, checkpoint: Checkpoint
    ) -> tuple[ProbeResult, RequestSpan, int]:
        for attempt in range(self.ATTEMPTS):
            result = await portal.probe(definition)
            if result.error_class not in TRANSIENT or attempt == self.ATTEMPTS - 1:
                return result, capture.span, attempt
            await checkpoint()
            await self._sleep(self.BACKOFF_SECONDS * 2**attempt * (1 + self._jitter()))
        raise AssertionError("unreachable")

    def _outcome(self, trace_id: str, checks: list[ProbeResult]) -> JobOutcome:
        checked_at = datetime.now(UTC)
        overview = HealthOverview(
            trace_id=trace_id,
            checked_at=checked_at,
            refresh_available_at=checked_at,
            status=overall_status(checks),
            portal_url=self._settings.portal_url,
            expected_arcgis_version=self._settings.expected_arcgis_version,
            target_os=self._settings.target_os,
            cache_seconds=0,
            checks=checks,
            scope="Public Portal endpoint reachability from the Console host, collected by a Console job",
        )
        result = overview.model_dump_json()
        if len(result.encode()) > self.MAX_RESULT_BYTES:
            return JobOutcome("failed", GUIDANCE[ErrorClass.RESPONSE_LIMIT][0], ErrorClass.RESPONSE_LIMIT)
        unknown = [check for check in checks if check.status == HealthStatus.UNKNOWN]
        if unknown:
            # Unknown means the collector could not establish health; it is not reported as Down.
            return JobOutcome(
                "failed",
                f"The collector could not establish {len(unknown)} of {len(checks)} checks; they remain "
                f"Unknown. Observed overall status: {overview.status}.",
                classify_reported(unknown[0].error_class),
                result,
            )
        return JobOutcome(
            "succeeded",
            f"Collected {len(checks)} checks. Observed overall status: {overview.status}.",
            None,
            result,
        )
