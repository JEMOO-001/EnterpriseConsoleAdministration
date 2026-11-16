"""Internal operation records and the verified actor who owns them."""

from dataclasses import dataclass, replace
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from pydantic import ValidationError

from app.health.models import HealthOverview
from app.inventory.models import InventoryJobResult
from app.monitoring.collector_models import MonitoringJobResult
from app.monitoring.metrics.metric_collector_models import MetricJobResult
from app.operations.models import Job, Schedule, StepStatus, TraceStatus


def new_id() -> str:
    return uuid4().hex


@dataclass(frozen=True)
class Actor:
    """A verified operator: the signed-in identity on one configured Portal.

    Built only from the current session lease, never from submitted input. Records are isolated
    by the Portal and the exact canonical username that Portal verified. Identity stores can be
    case-sensitive, so names that differ only in case are different operators; any
    canonicalization belongs to the identity provider at sign-in, not to this record key.
    """

    portal: str
    username: str

    @classmethod
    def of(cls, portal_url: str, username: str) -> "Actor":
        parts = urlsplit(portal_url)
        portal = urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))
        return cls(portal, username)

    @property
    def key(self) -> str:
        return self.username


class RecordScope:
    """States whose records a response contains and where they are stored; never a DSN."""

    def __init__(self, storage: str, label: str | None = None):
        self._storage = storage
        self._label = label

    def describe(self, actor: Actor) -> str:
        text = (
            f"Operation records of signed-in Portal user {actor.username} on {actor.portal}, "
            f"visible only to that user. {self._storage}"
        )
        return f"{self._label} · {text}" if self._label else text


@dataclass(frozen=True)
class StepRecord:
    id: str
    number: int
    name: str
    status: StepStatus
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    method: str | None = None
    endpoint: str | None = None
    target: str | None = None
    http_status: int | None = None
    arcgis_code: int | None = None
    error_class: str | None = None
    retries: int = 0
    message: str = ""
    recovery: str | None = None

    def update(self, **changes) -> "StepRecord":
        return replace(self, **changes)


@dataclass(frozen=True)
class TraceOutcome:
    status: TraceStatus
    summary: str
    error_class: str | None = None
    duration_ms: int | None = None


@dataclass(frozen=True)
class JobRecord:
    id: str
    kind: str
    actor: Actor
    status: str
    created_at: datetime
    updated_at: datetime
    attempt: int = 1
    message: str = "Queued."
    started_at: datetime | None = None
    finished_at: datetime | None = None
    trace_id: str | None = None
    schedule_id: str | None = None
    scheduled_for: datetime | None = None
    retry_of: str | None = None
    cancel_requested: bool = False
    error_class: str | None = None
    result: str | None = None
    lease_owner: str | None = None
    lease_expires_at: datetime | None = None

    def public(self) -> Job:
        return Job(
            id=self.id,
            kind=self.kind,
            actor=self.actor.username,
            status=self.status,
            created_at=self.created_at,
            started_at=self.started_at,
            finished_at=self.finished_at,
            trace_id=self.trace_id,
            schedule_id=self.schedule_id,
            attempt=self.attempt,
            cancel_requested=self.cancel_requested,
            message=self.message,
            result=self._result(),
        )

    def _result(self) -> HealthOverview | InventoryJobResult | MonitoringJobResult | MetricJobResult | None:
        if self.result is None:
            return None
        try:
            model = {
                "enterprise_inventory": InventoryJobResult,
                "monitoring_collection": MonitoringJobResult,
                "metric_collection": MetricJobResult,
            }.get(self.kind, HealthOverview)
            return model.model_validate_json(self.result)
        except ValidationError:
            # A stored result that no longer validates is withheld rather than passed through raw.
            return None


@dataclass(frozen=True)
class ScheduleRecord:
    id: str
    kind: str
    actor: Actor
    interval_seconds: int
    enabled: bool
    created_at: datetime
    updated_at: datetime
    version: int = 0
    next_run_at: datetime | None = None
    last_job_id: str | None = None
    last_run_at: datetime | None = None

    def public(self) -> Schedule:
        return Schedule(
            id=self.id,
            kind=self.kind,
            actor=self.actor.username,
            interval_seconds=self.interval_seconds,
            enabled=self.enabled,
            created_at=self.created_at,
            updated_at=self.updated_at,
            next_run_at=self.next_run_at,
            last_job_id=self.last_job_id,
            last_run_at=self.last_run_at,
        )
