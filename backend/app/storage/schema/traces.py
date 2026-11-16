"""Operation-record tables for traces."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)

from app.storage.schema.common import (
    ACTOR_LENGTH,
    CODE_LENGTH,
    ID_LENGTH,
    PORTAL_LENGTH,
    TEXT_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
)

ADMISSION_GATE = "work"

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

service_query_cohort_attempts = Table(
    "service_query_cohort_attempts",
    metadata,
    Column("trace_id", String(ID_LENGTH), ForeignKey("traces.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("probe", String(48), nullable=False),
    Column("source", String(48), nullable=False),
    Column("version", String(48), nullable=False),
    # This is an immutable reference: eviction must not silently remove a gap.
    Column("predecessor_ref", String(ID_LENGTH)),
    Column("revision", Integer, nullable=False),
    Column("started_at", UTCDateTime(), nullable=False),
    Column("completed_at", UTCDateTime()),
    Column("finished_at", UTCDateTime()),
    Column("sealed", Boolean, nullable=False),
    Column("overlap", Boolean, nullable=False),
    Column("state", String(16), nullable=False),
    Column("reason", String(32), nullable=False),
    Column("before_digest", String(64)),
    Column("after_digest", String(64)),
    Column("segment", String(ID_LENGTH)),
    Column("query_duration_ms", BigInteger),
    Column("payload", Text),
    Index("ix_service_query_cohorts_owner_probe", "portal", "actor_key", "probe", "version", "started_at"),
)

service_query_cohort_heads = Table(
    "service_query_cohort_heads",
    metadata,
    Column("portal", String(PORTAL_LENGTH), primary_key=True),
    Column("actor_key", String(ACTOR_LENGTH), primary_key=True),
    Column("probe", String(48), primary_key=True),
    Column("version", String(48), primary_key=True),
    Column("revision", Integer, nullable=False),
    Column(
        "latest_attempt",
        String(ID_LENGTH),
        ForeignKey("service_query_cohort_attempts.trace_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("segment", String(ID_LENGTH)),
    Column("highwater", UTCDateTime(), nullable=False),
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
