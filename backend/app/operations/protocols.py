"""Narrow per-feature views of the Operations assembly (findings #7, #37).

Routers depend on one of these protocols instead of the concrete
:class:`app.operations.runtime.Operations` class, so a handler can only
reach the feature area it serves (plus :meth:`actor`, which every signed-in
handler needs for the verified operator). The runtime still builds one
:class:`Operations` value in :func:`app.operations.runtime.operations_runtime`;
it satisfies every protocol structurally, so the FastAPI dependency resolver
(``get_operations``) is unchanged and no behaviour changes.

Do not add fields to :class:`Operations` for a new router: add a protocol
here and an ``*Ops`` alias in :mod:`app.api.operations` instead.
"""

from typing import Protocol

from app.alerts.service import AlertService
from app.auth.store import SessionLease
from app.dependencies.reverse_store import ReverseReferenceStore
from app.inventory.data_validation_service import DataValidationServiceFactory
from app.monitoring.logs.log_center import LogCenterRuntime
from app.monitoring.logs.log_debug_service_factory import LogDebugServiceFactory
from app.monitoring.metrics.metric_collector import MetricSourceAccess
from app.operations.config_drift import ConfigDriftService
from app.operations.jobs import JobService, ScheduleService
from app.operations.readiness import ReadinessService
from app.operations.records import Actor
from app.operations.self_health import SelfHealthService
from app.operations.traces import TraceService
from app.operations.worker import Worker
from app.performance.cohort_storage import CohortStore
from app.performance.service import PerformanceService
from app.storage.database import Database


class ActorOperations(Protocol):
    """The verified operator of a live session lease; every signed-in handler needs this."""

    def actor(self, lease: SessionLease) -> Actor: ...


class AlertsOperations(ActorOperations, Protocol):
    """Saved-health alerts and their durable notices."""

    alerts: AlertService


class CohortOperations(ActorOperations, Protocol):
    """Service-query cohort probes."""

    cohorts: CohortStore


class DataValidationOperations(ActorOperations, Protocol):
    """Governed data-validation actions, recorded as traces."""

    data_validation: DataValidationServiceFactory
    traces: TraceService


class SharingOperations(ActorOperations, Protocol):
    """Governed share/unshare, recorded as traces."""

    traces: TraceService


class LogDebugOperations(ActorOperations, Protocol):
    """Temporary logging authority and recovery, recorded as traces."""

    log_debug: LogDebugServiceFactory
    traces: TraceService


class MetricOperations(ActorOperations, Protocol):
    """Native metric collections and their storage."""

    database: Database
    metric_sources: MetricSourceAccess


class MonitoringOperations(ActorOperations, Protocol):
    """Log centre, metric collections and host telemetry."""

    database: Database
    logs: LogCenterRuntime
    metric_sources: MetricSourceAccess
    worker: Worker


class PerformanceOperations(ActorOperations, Protocol):
    """Performance probes and diagnosis."""

    performance: PerformanceService


class ReferencesOperations(ActorOperations, Protocol):
    """Private reverse-reference index."""

    references: ReverseReferenceStore


class UsageOperations(ActorOperations, Protocol):
    """Usage associations read from the metric sources."""

    metric_sources: MetricSourceAccess


class DatabaseOperations(ActorOperations, Protocol):
    """Handlers that read or write operation storage directly."""

    database: Database


class InventoryOperations(ActorOperations, Protocol):
    """Inventory reads that also run background collection work."""

    database: Database
    worker: Worker


class HealthOperations(ActorOperations, Protocol):
    """Process self-health for a signed-in operator."""

    self_health: SelfHealthService


class AdminOperations(ActorOperations, Protocol):
    """The operations router itself: jobs, schedules, traces, drift and readiness."""

    config_drift: ConfigDriftService
    jobs: JobService
    schedules: ScheduleService
    traces: TraceService
    readiness: ReadinessService
    portal_url: str


class ReadOperations(ActorOperations, Protocol):
    """The signed-in read path: trace recording plus cohort, probe and reference writers."""

    traces: TraceService
    cohorts: CohortStore
    performance: PerformanceService
    references: ReverseReferenceStore


__all__ = [
    "ActorOperations",
    "AdminOperations",
    "AlertsOperations",
    "CohortOperations",
    "DatabaseOperations",
    "DataValidationOperations",
    "HealthOperations",
    "InventoryOperations",
    "LogDebugOperations",
    "MetricOperations",
    "MonitoringOperations",
    "PerformanceOperations",
    "ReadOperations",
    "ReferencesOperations",
    "SharingOperations",
    "UsageOperations",
]
