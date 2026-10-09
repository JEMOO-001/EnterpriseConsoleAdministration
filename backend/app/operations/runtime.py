import asyncio
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx

from app.auth.store import SessionLease
from app.core.clock import Clock
from app.core.config import Settings
from app.health.collector import HealthCollector
from app.inventory.collector import InventoryCollector
from app.inventory.registry import TargetRegistry
from app.inventory.snapshots import SnapshotRepository
from app.monitoring.collector import MonitoringCollector
from app.monitoring.database_runtime import DatabaseMetricRuntime
from app.monitoring.host_runtime import HostMetricRuntime
from app.monitoring.log_center import LogCenterRuntime
from app.monitoring.metric_collector import MetricCollector, MetricSourceAccess
from app.monitoring.metric_storage import MetricCollectionRepository
from app.monitoring.service import configured_sources
from app.monitoring.storage import CollectionRepository
from app.operations.job_store import JobRepository, RetentionLog, ScheduleRepository
from app.operations.jobs import JobService, ScheduleService
from app.operations.records import Actor, RecordScope
from app.operations.self_health import SelfHealthService
from app.operations.trace_store import TraceRepository
from app.operations.traces import TraceService
from app.operations.worker import RetentionPolicy, Worker, WorkerTiming
from app.performance.diagnosis import PerformanceDiagnoser
from app.performance.service import PerformanceService
from app.storage.database import Database
from app.storage.location import DatabaseLocation


@dataclass(frozen=True)
class Operations:
    """Operation storage, the trace engine, jobs, schedules, and the worker of one process."""

    portal_url: str
    database: Database
    traces: TraceService
    jobs: JobService
    schedules: ScheduleService
    worker: Worker
    self_health: SelfHealthService
    metric_sources: MetricSourceAccess
    logs: LogCenterRuntime
    performance: PerformanceService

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
    timing: WorkerTiming = WorkerTiming(),
    collector_http: httpx.AsyncClient | None = None,
    inventory_http: httpx.AsyncClient | None = None,
    database_metrics: DatabaseMetricRuntime | None = None,
    host_metrics: HostMetricRuntime | None = None,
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
                inventory_http or collector_http or http, settings, gate, database, traces, clock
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
        ),
    )
    operations = Operations(
        portal_url=settings.portal_url,
        database=database,
        traces=TraceService(database, traces, clock, scope),
        jobs=JobService(database, jobs, worker, clock, scope),
        schedules=ScheduleService(database, schedules, worker, clock, scope),
        worker=worker,
        self_health=SelfHealthService(database, jobs, worker, clock, retention, label),
        metric_sources=metric_sources,
        performance=PerformanceService(
            database, traces, PerformanceDiagnoser(clock), clock, retention_days=retention.days
        ),
        logs=LogCenterRuntime(
            database,
            traces,
            configured_sources(TargetRegistry(settings.inventory_targets)),
            host_metrics,
            clock,
            retention_days=retention.days,
            traces_per_actor=retention.traces_per_actor,
        ),
    )
    await worker.start()
    try:
        yield operations
    finally:
        await worker.stop()
        await database.close()
