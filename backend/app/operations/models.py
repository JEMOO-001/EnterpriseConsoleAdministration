"""API contracts for operation records, jobs, schedules, and Console self-health."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.health.models import HealthOverview
from app.inventory.models import InventoryJobResult
from app.monitoring.collector_models import MonitoringJobResult
from app.monitoring.metrics.metric_collector_models import MetricJobResult

TraceStatus = Literal["running", "succeeded", "failed", "cancelled", "interrupted"]
StepStatus = Literal["pending", "running", "ok", "failed", "skipped", "cancelled", "interrupted"]
JobStatus = Literal["pending", "running", "succeeded", "failed", "cancelled", "interrupted"]
JobKind = Literal["portal_health", "enterprise_inventory", "monitoring_collection", "metric_collection"]

MIN_INTERVAL_SECONDS = 60
MAX_INTERVAL_SECONDS = 3600
Interval = Annotated[int, Field(strict=True, ge=MIN_INTERVAL_SECONDS, le=MAX_INTERVAL_SECONDS)]


class TraceSummary(BaseModel):
    id: str
    operation: str
    actor: str
    status: TraceStatus
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    step_count: int
    summary: str
    job_id: str | None


class TraceStep(BaseModel):
    id: str
    number: int
    name: str
    status: StepStatus
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    method: str | None
    # An allowlisted endpoint template such as sharing/rest/content/items/{itemId}; never a URL.
    endpoint: str | None
    # A validated 32-hex item or group identifier; usernames and search text are never recorded.
    target: str | None
    http_status: int | None
    arcgis_code: int | None
    error_class: str | None
    retries: int
    message: str
    recovery: str | None


class TracesPage(BaseModel):
    traces: list[TraceSummary]
    total: int
    next_start: int
    checked_at: datetime
    scope: str


class TraceDetail(BaseModel):
    trace: TraceSummary
    steps: list[TraceStep]
    notes: list[str]
    scope: str


class Job(BaseModel):
    id: str
    kind: JobKind
    actor: str
    status: JobStatus
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    trace_id: str | None
    schedule_id: str | None
    attempt: int
    cancel_requested: bool
    message: str
    result: HealthOverview | InventoryJobResult | MonitoringJobResult | MetricJobResult | None


class JobsPage(BaseModel):
    jobs: list[Job]
    total: int
    next_start: int
    checked_at: datetime
    scope: str


class Schedule(BaseModel):
    id: str
    kind: JobKind
    actor: str
    interval_seconds: int
    enabled: bool
    created_at: datetime
    updated_at: datetime
    next_run_at: datetime | None
    last_job_id: str | None
    last_run_at: datetime | None


class SchedulesPage(BaseModel):
    schedules: list[Schedule]
    checked_at: datetime
    scope: str


class StorageHealth(BaseModel):
    status: Literal["available", "unavailable"]
    engine: Literal["sqlite", "postgresql"]
    schema_version: str | None
    message: str


class WorkerHealth(BaseModel):
    status: Literal["running", "stopped", "unavailable"]
    pending: int | None
    running: int | None
    last_success_at: datetime | None
    last_failure_at: datetime | None
    last_interrupted_at: datetime | None
    message: str


class SelfHealth(BaseModel):
    checked_at: datetime
    storage: StorageHealth
    worker: WorkerHealth
    limitations: list[str]
    scope: str


class _Request(BaseModel):
    # Unknown fields are rejected; no free text is accepted or stored.
    model_config = ConfigDict(extra="forbid", strict=True)


class CatalogEntry(BaseModel):
    """One registered operation: its route, kind, and who may call it.

    `methods` is empty and `path` is null when the operation has no HTTP route of its own
    (background job kinds run through POST /api/jobs instead).
    """

    operation: str
    title: str
    kind: Literal["read", "mutation", "job"]
    methods: list[str]
    path: str | None
    auth: str


class OperationsCatalog(BaseModel):
    operations: list[CatalogEntry]
    checked_at: datetime
    scope: str


ReadinessStatus = Literal["pass", "warn", "fail", "unknown"]


class ReadinessCheck(BaseModel):
    id: str
    title: str
    status: ReadinessStatus
    detail: str


class ReadinessReport(BaseModel):
    checked_at: datetime
    overall: Literal["ready", "attention", "not_ready", "unknown"]
    checks: list[ReadinessCheck]
    scope: str


class ConfigSnapshot(BaseModel):
    id: str
    actor: str
    created_at: datetime
    key_count: int


class ConfigDriftReport(BaseModel):
    """Changed configuration keys only; values and secrets are never reported."""

    checked_at: datetime
    status: Literal["unchanged", "changed", "no_snapshot"]
    snapshot_id: str | None
    snapshot_at: datetime | None
    changed_keys: list[str]
    added_keys: list[str]
    removed_keys: list[str]
    key_count: int
    scope: str


class JobRequest(_Request):
    kind: JobKind


class ScheduleRequest(_Request):
    kind: JobKind
    interval_seconds: Interval
    enabled: bool


class ScheduleChange(_Request):
    interval_seconds: Interval | None = None
    enabled: bool | None = None

    @model_validator(mode="after")
    def names_a_change(self) -> "ScheduleChange":
        # An explicit null is not a change; an empty patch is rejected.
        if not self.model_fields_set or any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Provide interval_seconds and/or enabled.")
        return self
