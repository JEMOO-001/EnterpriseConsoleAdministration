"""Operation-record schema. Alembic revisions in backend/migrations create exactly these tables;
a test compares a migrated database with this metadata so the two cannot drift.

Records hold allowlisted codes, safe classified text, and validated 32-hex identifiers only:
never tokens, passwords, cookies, CSRF values, request parameters, search text, or Portal bodies.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

metadata = MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    }
)

ID_LENGTH = 32  # uuid4().hex
ACTOR_LENGTH = 128
PORTAL_LENGTH = 512
CODE_LENGTH = 64
TEXT_LENGTH = 400


class UTCDateTime(TypeDecorator):
    """Aware UTC in and out on every engine. SQLite has no time zones, so it stores naive UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Operation records require timezone-aware timestamps.")
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _owner_columns() -> list[Column]:
    """The verified operator who owns a record: the Portal plus the exact canonical username."""
    return [
        Column("portal", String(PORTAL_LENGTH), nullable=False),
        Column("actor_key", String(ACTOR_LENGTH), nullable=False),
        Column("actor", String(ACTOR_LENGTH), nullable=False),
    ]


traces = Table(
    "traces",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("operation", String(CODE_LENGTH), nullable=False),
    Column("status", String(16), nullable=False),
    Column("started_at", UTCDateTime(), nullable=False),
    Column("finished_at", UTCDateTime()),
    Column("duration_ms", Integer),
    Column("step_count", Integer, nullable=False),
    Column("failed_steps", Integer, nullable=False),
    Column("omitted_steps", Integer, nullable=False),
    Column("summary", String(TEXT_LENGTH), nullable=False),
    Column("error_class", String(32)),
    Column("job_id", String(ID_LENGTH)),
    # Request traces only: a trace still running after this time belongs to a stopped process.
    Column("lease_expires_at", UTCDateTime()),
    Index("ix_traces_owner_started", "portal", "actor_key", "started_at"),
    Index("ix_traces_status_lease", "status", "lease_expires_at"),
    Index("ix_traces_job_id", "job_id"),
)

trace_steps = Table(
    "trace_steps",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column("trace_id", String(ID_LENGTH), ForeignKey("traces.id", ondelete="CASCADE"), nullable=False),
    Column("number", Integer, nullable=False),
    Column("name", String(80), nullable=False),
    Column("status", String(16), nullable=False),
    Column("started_at", UTCDateTime()),
    Column("finished_at", UTCDateTime()),
    Column("duration_ms", Integer),
    Column("method", String(8)),
    Column("endpoint", String(96)),
    Column("target", String(ID_LENGTH)),
    Column("http_status", Integer),
    Column("arcgis_code", Integer),
    Column("error_class", String(32)),
    Column("retries", Integer, nullable=False),
    Column("message", String(TEXT_LENGTH), nullable=False),
    Column("recovery", String(TEXT_LENGTH)),
    UniqueConstraint("trace_id", "number"),
)

performance_probe_results = Table(
    "performance_probe_results",
    metadata,
    Column("trace_id", String(ID_LENGTH), ForeignKey("traces.id", ondelete="CASCADE"), primary_key=True),
    Column("payload", Text, nullable=False),
)

schedules = Table(
    "schedules",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column("kind", String(32), nullable=False),
    *_owner_columns(),
    Column("interval_seconds", Integer, nullable=False),
    Column("enabled", Boolean, nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
    Column("next_run_at", UTCDateTime()),
    Column("last_job_id", String(ID_LENGTH)),
    Column("last_run_at", UTCDateTime()),
    # Compare-and-swap counter: each change or dispatch must name the version it read.
    Column("version", Integer, nullable=False),
    Index("ix_schedules_due", "enabled", "next_run_at"),
    Index("ix_schedules_owner", "portal", "actor_key", "created_at"),
)

jobs = Table(
    "jobs",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column("kind", String(32), nullable=False),
    *_owner_columns(),
    Column("status", String(16), nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("started_at", UTCDateTime()),
    Column("finished_at", UTCDateTime()),
    Column("updated_at", UTCDateTime(), nullable=False),
    Column("trace_id", String(ID_LENGTH)),
    Column("schedule_id", String(ID_LENGTH), ForeignKey("schedules.id", ondelete="SET NULL")),
    # The schedule occurrence this job runs; unique per schedule so a due run is dispatched once.
    Column("scheduled_for", UTCDateTime()),
    Column("attempt", Integer, nullable=False),
    Column("retry_of", String(ID_LENGTH)),
    Column("cancel_requested", Boolean, nullable=False),
    Column("message", String(TEXT_LENGTH), nullable=False),
    Column("error_class", String(32)),
    # Allowlisted, size-bounded JSON produced by the job's handler; never a raw Portal body.
    Column("result", Text),
    Column("lease_owner", String(ID_LENGTH)),
    Column("lease_expires_at", UTCDateTime()),
    Column("heartbeat_at", UTCDateTime()),
    UniqueConstraint("schedule_id", "scheduled_for"),
    Index("ix_jobs_status_created", "status", "created_at"),
    Index("ix_jobs_owner_created", "portal", "actor_key", "created_at"),
    Index("ix_jobs_status_lease", "status", "lease_expires_at"),
)

# One row per gate, created by the migration. Every path that queues a job or creates a schedule
# locks its gate row first (FOR UPDATE on PostgreSQL; SQLite's BEGIN IMMEDIATE already serializes),
# so count-then-insert limits hold across requests, workers, and processes.
ADMISSION_GATE = "work"
admission_gates = Table(
    "admission_gates",
    metadata,
    Column("name", String(32), primary_key=True),
)

retention_runs = Table(
    "retention_runs",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column("ran_at", UTCDateTime(), nullable=False),
    Column("policy", String(TEXT_LENGTH), nullable=False),
    Column("traces_deleted", Integer, nullable=False),
    Column("jobs_deleted", Integer, nullable=False),
    Index("ix_retention_runs_ran_at", "ran_at"),
)

# Projected inventory DTOs only, isolated by the verified actor and configured Portal.
inventory_snapshots = Table(
    "inventory_snapshots",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("checked_at", UTCDateTime(), nullable=False),
    Column("report", Text, nullable=False),
    Index("ix_inventory_snapshots_owner_checked", "portal", "actor_key", "checked_at"),
)

monitoring_collections = Table(
    "monitoring_collections",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("kind", String(16), nullable=False),
    Column("source", String(48), nullable=False),
    Column("checked_at", UTCDateTime(), nullable=False),
    Column("oldest_at", UTCDateTime()),
    Column("report", Text, nullable=False),
    Index(
        "ix_monitoring_collections_owner_source_checked",
        "portal",
        "actor_key",
        "kind",
        "source",
        "checked_at",
    ),
)

# Native metric snapshots use the same migrated metadata and owner boundary.
metric_collections = Table(
    "metric_collections",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("kind", String(16), nullable=False),
    Column("source", String(48), nullable=False),
    Column("source_fingerprint", String(64), nullable=False),
    Column("collected_at", UTCDateTime(), nullable=False),
    Column("oldest_at", UTCDateTime()),
    Column("report", Text, nullable=False),
    Index(
        "ix_metric_collections_owner_source_collected",
        "portal",
        "actor_key",
        "kind",
        "source",
        "source_fingerprint",
        "collected_at",
    ),
)

# Canonical unfiltered native usage evidence and independently retained rollups.
usage_history_series = Table(
    "usage_history_series",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("source", String(48), nullable=False),
    Column("source_ref", String(64), nullable=False),
    Column("report_ref", String(23), nullable=False),
    Column("resource_ref", String(25), nullable=False),
    Column("metric", String(32), nullable=False),
    Column("unit", String(16), nullable=False),
    Column("observed_at", UTCDateTime(), nullable=False),
    UniqueConstraint("portal", "actor_key", "source", "source_ref", "report_ref", "resource_ref", "metric"),
    Index("ix_usage_history_series_owner_observed", "portal", "actor_key", "observed_at"),
)

usage_native_slices = Table(
    "usage_native_slices",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column(
        "series_id",
        String(ID_LENGTH),
        ForeignKey("usage_history_series.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("end_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("series_id", "end_at"),
    Index("ix_usage_native_slices_end", "end_at"),
)

usage_history_buckets = Table(
    "usage_history_buckets",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column(
        "series_id",
        String(ID_LENGTH),
        ForeignKey("usage_history_series.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("resolution", String(16), nullable=False),
    Column("end_at", UTCDateTime(), nullable=False),
    Column("observed_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("series_id", "resolution", "end_at"),
    Index("ix_usage_history_buckets_end", "end_at"),
)
