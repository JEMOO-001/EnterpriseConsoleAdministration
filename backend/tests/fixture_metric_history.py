"""Opt-in synthetic retained captures; no native sampling or real environment is involved."""

from datetime import UTC, datetime, timedelta

from app.agent.models import (
    AgentTelemetry,
    CpuMeasurement,
    IssueCode,
    MemoryMeasurement,
    WindowsTelemetry,
    issues,
)
from app.core.clock import Clock
from app.monitoring.hosts.database_models import MAX_COUNTER, DatabaseMetric, DatabaseMetricResult
from app.monitoring.hosts.host_models import HostMetricResult
from app.monitoring.metrics.metric_collector_models import MetricCollectionPlan
from app.monitoring.metrics.metric_history_models import MetricCaptureHistoryRequest
from app.monitoring.metrics.metric_history_storage import MetricCaptureHistoryStorage
from app.monitoring.metrics.metric_storage import MetricCollectionStorage
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.operations.runtime import Operations
from tests.fixture_database_metrics import COMPLETE
from tests.fixture_host_metrics import COMPLETE_SOURCE

METRIC_HISTORY_FIXTURE_LABEL = "Synthetic metric capture history — private retained fixture evidence"
PORTAL = "https://fixture.test/portal"
OWNER = "fixture-owner"


def completed_capture_start(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(
        hours=1
    )


class _CaptureClock(Clock):
    def __init__(self, at: datetime):
        self._at = at

    def now(self) -> datetime:
        return self._at


def _database_capture(start: datetime, *, later: bool) -> tuple[datetime, DatabaseMetricResult]:
    captured_at = start + timedelta(minutes=40 if later else 10)
    sampled_at = captured_at - timedelta(seconds=2) if later else start - timedelta(minutes=5)
    return captured_at, DatabaseMetricResult(
        source_ref=COMPLETE,
        engine="postgresql",
        checked_at=captured_at - timedelta(seconds=1),
        sampled_at=sampled_at,
        stats_reset_at=start - timedelta(days=2),
        availability="partial",
        complete=False,
        message="Synthetic retained database observations; no database was sampled.",
        metrics=[
            DatabaseMetric(name="sessions_total", value=0, unit="sessions", kind="gauge"),
            DatabaseMetric(
                name="transactions_committed", value=MAX_COUNTER, unit="transactions", kind="counter"
            ),
            DatabaseMetric(
                name="transactions_rolled_back", unit="transactions", kind="counter", missing="not_reported"
            ),
        ],
    )


def _host_capture(start: datetime, *, later: bool) -> tuple[datetime, HostMetricResult]:
    captured_at = start + timedelta(minutes=45 if later else 15)
    sampled_at = captured_at - timedelta(seconds=3)
    windows_at = sampled_at - timedelta(seconds=1) if later else start - timedelta(minutes=10)
    cpu = (
        CpuMeasurement(completeness="partial", issues=issues(IssueCode.FIRST_CPU_SAMPLE))
        if later
        else CpuMeasurement(completeness="complete", utilization_percent=0, window_seconds=2)
    )
    return captured_at, HostMetricResult(
        source_ref=COMPLETE_SOURCE,
        checked_at=captured_at - timedelta(seconds=1),
        sampled_at=sampled_at,
        availability="partial" if later else "available",
        complete=not later,
        message="Synthetic retained Windows observations; no host was sampled.",
        telemetry=AgentTelemetry(
            checked_at=sampled_at,
            windows=WindowsTelemetry(
                checked_at=windows_at,
                cpu=cpu,
                memory=MemoryMeasurement(
                    completeness="complete",
                    total_bytes=8 * 1024**3,
                    available_bytes=4 * 1024**3,
                    used_bytes=4 * 1024**3,
                ),
            ),
        ),
    )


async def seed_metric_history(operations: Operations, now: datetime | None = None) -> None:
    """Populate an absent synthetic owner/source hour; never overwrite retained captures."""
    moment = now or datetime.now(UTC)
    start = completed_capture_start(moment)
    actor = Actor.of(PORTAL, OWNER)

    def confirm_fixture() -> None:
        if operations.portal_url != PORTAL:
            raise OperationsError(
                403, "FIXTURE_NAMESPACE_REQUIRED", "Synthetic captures require the fixed fixture Portal."
            )

    confirm_fixture()
    for kind, source, factory in (
        ("database", COMPLETE, _database_capture),
        ("host", COMPLETE_SOURCE, _host_capture),
    ):
        plan = MetricCollectionPlan(kind=kind, source=source)
        fingerprint = operations.metric_sources.fingerprint(actor, plan, confirm=confirm_fixture)

        def confirm(plan=plan, fingerprint=fingerprint) -> None:
            current = operations.metric_sources.fingerprint(actor, plan, confirm=confirm_fixture)
            if current != fingerprint:
                raise OperationsError(
                    403, "METRIC_SOURCE_CHANGED", "The synthetic configured metric source changed."
                )

        query = MetricCaptureHistoryRequest(kind=kind, source=source, hour_start=start)
        retained = await MetricCaptureHistoryStorage(operations.database, clock=_CaptureClock(moment)).read(
            actor, query, source_fingerprint=fingerprint, confirm=confirm
        )
        confirm()
        if retained.snapshots:
            continue
        for later in (False, True):
            captured_at, report = factory(start, later=later)
            await MetricCollectionStorage(operations.database, clock=_CaptureClock(captured_at)).save(
                actor, report, source_fingerprint=fingerprint, confirm=confirm
            )
            confirm()
