import asyncio
import ssl
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx

from app.alerts.service import AlertService
from app.auth.store import SessionLease
from app.core.clock import Clock
from app.core.config import Settings
from app.dependencies.reverse_store import ReverseReferenceStore
from app.health.collector import HealthCollector
from app.health.models import HealthOverview
from app.inventory.collector import InventoryCollector
from app.inventory.data_validation_service import DataValidationServiceFactory
from app.inventory.data_validation_store import DataValidationStore
from app.inventory.registry import TargetRegistry
from app.inventory.snapshots import SnapshotRepository
from app.monitoring.collector import MonitoringCollector
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.logs.log_center import LogCenterRuntime
from app.monitoring.logs.log_debug_recovery_worker import LogDebugRecoveryWorker
from app.monitoring.logs.log_debug_service_factory import LogDebugServiceFactory
from app.monitoring.metrics.metric_collector import MetricCollector, MetricSourceAccess
from app.monitoring.metrics.metric_storage import MetricCollectionRepository
from app.monitoring.service import configured_sources
from app.monitoring.storage import CollectionRepository
from app.operations.config_drift import ConfigDriftService
from app.operations.config_drift_store import ConfigSnapshotRepository
from app.operations.job_store import JobRepository, RetentionLog, ScheduleRepository
from app.operations.jobs import JobService, ScheduleService
from app.operations.readiness import ReadinessService
from app.operations.records import Actor, RecordScope
from app.operations.self_health import SelfHealthService
from app.operations.trace_store import TraceRepository
from app.operations.traces import TraceService
from app.operations.worker import RetentionPolicy, Worker, WorkerTiming
from app.performance.cohort_storage import CohortStore
from app.performance.diagnosis import PerformanceDiagnoser
from app.performance.service import PerformanceService
from app.storage.database import Database
from app.storage.location import DatabaseLocation


@dataclass(frozen=True)
class Operations:
    """Operation storage, the trace engine, jobs, schedules, and the worker of one process.

    This is the assembly root, not a per-router dependency: routers depend on a
    narrow protocol in app/operations/protocols.py (e.g. AlertsOperations) via
    an ``*Ops`` alias in app/api/operations.py. Do not add a field here for a
    new router; add a protocol instead.
    """

    portal_url: str
    database: Database
    traces: TraceService
    jobs: JobService
    schedules: ScheduleService
    worker: Worker
    self_health: SelfHealthService
    config_drift: ConfigDriftService
    readiness: ReadinessService
    metric_sources: MetricSourceAccess
    logs: LogCenterRuntime
    performance: PerformanceService
    log_debug_recovery: LogDebugRecoveryWorker
    log_debug: LogDebugServiceFactory
    cohorts: CohortStore
    data_validation: DataValidationServiceFactory
    references: ReverseReferenceStore
    alerts: AlertService

    def actor(self, lease: SessionLease) -> Actor:
        """The verified operator of a live session lease; never derived from request input."""
        return Actor.of(self.portal_url, lease.username)


@asynccontextmanager
async def operations_runtime(
    settings: Settings,
    http: httpx.AsyncClient,
    gate: asyncio.Semaphore,
    *,
    location: DatabaseLocation | None = None,
    clock: Clock | None = None,
    label: str | None = None,
    timing: WorkerTiming = WorkerTiming(),  # noqa: B008  # frozen dataclass; the shared default is immutable
    collector_http: httpx.AsyncClient | None = None,
    inventory_http: httpx.AsyncClient | None = None,
    database_metrics: DatabaseMetricRuntime | None = None,
    host_metrics: HostMetricRuntime | None = None,
    latest_health: Callable[[], HealthOverview | None] | None = None,
) -> AsyncIterator[Operations]:
    """Open storage, start the worker, and stop both on exit. A storage failure leaves the
    Console running with operation features visibly unavailable; it is retried on demand.

    `collector_http` defaults to the shared client; the synthetic UI fixture supplies its own."""
    clock = clock or Clock()
    database = Database(
        location or settings.database_location(),
        migrate_on_start=settings.database_migrate_on_start,
        clock=clock,
    )
    await database.open()
    scope = RecordScope(database.describe(), label)
    retention = RetentionPolicy(days=settings.trace_retention_days)
    traces, jobs, schedules = TraceRepository(), JobRepository(), ScheduleRepository()
    cohorts = CohortStore(
        database,
        clock,
        retention_days=retention.days,
        max_attempts_per_actor=retention.traces_per_actor,
    )
    logs = LogCenterRuntime(
        database,
        traces,
        configured_sources(TargetRegistry(settings.inventory_targets)),
        host_metrics,
        clock,
        retention_days=retention.days,
        traces_per_actor=retention.traces_per_actor,
    )
    references = ReverseReferenceStore(database, clock, retention_days=retention.days)
    collector = HealthCollector(collector_http or http, settings, gate)
    inventory = InventoryCollector(
        inventory_http or collector_http or http,
        settings,
        gate,
        database,
        traces,
        clock,
        ssl.create_default_context(cafile=settings.ca_bundle or None),
    )
    metric_sources = MetricSourceAccess(settings, database_metrics, host_metrics)
    worker = Worker(
        database,
        jobs,
        schedules,
        traces,
        RetentionLog(),
        {
            collector.kind: collector,
            inventory.kind: inventory,
            MonitoringCollector.kind: MonitoringCollector(
                inventory_http or collector_http or http, settings, gate, database, traces, clock, logs=logs
            ),
            MetricCollector.kind: MetricCollector(
                inventory_http or collector_http or http,
                settings,
                gate,
                database,
                traces,
                clock,
                metric_sources,
            ),
        },
        clock,
        portal=Actor.of(settings.portal_url, "").portal,
        enabled=settings.worker_enabled,
        timing=timing,
        retention=retention,
        retention_hooks=(
            SnapshotRepository(clock).prune,
            CollectionRepository(clock).prune,
            MetricCollectionRepository(clock).prune,
            DataValidationStore(database, clock, retention_days=retention.days).prune,
            references.prune,
        ),
    )
    log_debug_recovery = LogDebugRecoveryWorker(
        database, inventory_http or http, gate, lambda: settings, clock=clock
    )
    self_health = SelfHealthService(database, jobs, worker, clock, retention, label)
    config_drift = ConfigDriftService(database, ConfigSnapshotRepository(), settings, clock)
    readiness = ReadinessService(database, self_health, settings, clock, latest_health=latest_health)
    operations = Operations(
        portal_url=settings.portal_url,
        database=database,
        traces=TraceService(database, traces, clock, scope, participant=cohorts),
        jobs=JobService(database, jobs, worker, clock, scope),
        schedules=ScheduleService(database, schedules, worker, clock, scope),
        worker=worker,
        self_health=self_health,
        config_drift=config_drift,
        readiness=readiness,
        metric_sources=metric_sources,
        performance=PerformanceService(
            database, traces, PerformanceDiagnoser(clock), clock, retention_days=retention.days
        ),
        logs=logs,
        log_debug_recovery=log_debug_recovery,
        log_debug=LogDebugServiceFactory(
            database, inventory_http or http, gate, lambda: settings, log_debug_recovery, clock=clock
        ),
        cohorts=cohorts,
        data_validation=DataValidationServiceFactory(
            database,
            inventory_http or http,
            gate,
            lambda: settings,
            clock=clock,
            retention_days=retention.days,
        ),
        references=references,
        alerts=AlertService(database, clock),
    )
    await worker.start()
    try:
        await log_debug_recovery.start()
        yield operations
    finally:
        try:
            await log_debug_recovery.stop()
        finally:
            try:
                await worker.stop()
            finally:
                await database.close()
