"""Operation-record schema. Alembic revisions in backend/migrations create exactly these tables;
a test compares a migrated database with this metadata so the two cannot drift.

Records hold allowlisted codes, safe classified text, and validated 32-hex identifiers only:
never tokens, passwords, cookies, CSRF values, request parameters, search text, or Portal bodies.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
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


# Temporary logging previews and durable pre-dispatch recovery obligations.
# Only typed path-free snapshots and an opaque backend session digest are retained.
log_debug_actions = Table(
    "log_debug_actions",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("session_ref", String(64), nullable=False),
    Column("source", String(48), nullable=False),
    Column("physical_key", String(64), nullable=False),
    Column("baseline", Text, nullable=False),
    Column("identity", Text, nullable=False),
    Column("captured_at", UTCDateTime(), nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime(), nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
    Column("state", String(24), nullable=False),
    Column("version", Integer, nullable=False),
    Column("restore_due_at", UTCDateTime()),
    Index("ix_log_debug_actions_owner_created", "portal", "actor_key", "created_at"),
    Index("ix_log_debug_actions_state_expiry", "state", "expires_at"),
    Index("ix_log_debug_actions_state_restore_due", "state", "restore_due_at"),
)

log_debug_locks = Table(
    "log_debug_locks",
    metadata,
    Column("physical_key", String(64), primary_key=True),
    Column(
        "action_id",
        String(ID_LENGTH),
        ForeignKey("log_debug_actions.id", ondelete="RESTRICT"),
        nullable=False,
    ),
    UniqueConstraint("action_id"),
)

log_debug_events = Table(
    "log_debug_events",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column(
        "action_id", String(ID_LENGTH), ForeignKey("log_debug_actions.id", ondelete="CASCADE"), nullable=False
    ),
    Column("stage", String(24), nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("executor", String(ACTOR_LENGTH)),
    Index("ix_log_debug_events_action_created", "action_id", "created_at"),
)

log_debug_recovery = Table(
    "log_debug_recovery",
    metadata,
    Column(
        "action_id",
        String(ID_LENGTH),
        ForeignKey("log_debug_actions.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    Column("generation", Integer, nullable=False),
    Column("owner", String(ID_LENGTH), nullable=False),
    Column("executor", String(ACTOR_LENGTH), nullable=False),
    Column("action_version", Integer, nullable=False),
    Column("lease_until", UTCDateTime(), nullable=False),
    Column("state", String(24), nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
)

data_validation_actions = Table(
    # Explicit Data Store validation previews, claims, dispatch intents and settled outcomes.
    # Only aliases, closed codes and private digests are retained: never native item paths,
    # machine names, addresses, connection strings, messages or credentials.
    "data_validation_actions",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("session_ref", String(64), nullable=False),
    Column("operation", String(16), nullable=False),
    Column("source", String(48), nullable=False),
    Column("selector", String(48)),
    Column("kind", String(16)),
    Column("physical_ref", String(64), nullable=False),
    Column("admission_ref", String(64), nullable=False),
    Column("preview_trace", String(ID_LENGTH)),
    Column("apply_trace", String(ID_LENGTH)),
    Column("captured_at", UTCDateTime(), nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime(), nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
    Column("claimed_at", UTCDateTime()),
    Column("claim_until", UTCDateTime()),
    Column("intent_at", UTCDateTime()),
    Column("settled_at", UTCDateTime()),
    Column("observed_at", UTCDateTime()),
    Column("state", String(16), nullable=False),
    Column("version", Integer, nullable=False),
    Column("abandon_reason", String(24)),
    Column("send_fence", String(12)),
    Column("outcome", String(24)),
    Column("unknown_reason", String(24)),
    Column("native_code", Integer),
    Column("http_status", Integer),
    Column("duration_ms", Integer),
    Column("facts", Text),
    # Configured display labels captured at preview (revision 0012); NULL for earlier rows.
    Column("source_label", String(80)),
    Column("selector_label", String(80)),
    Index("ix_data_validation_actions_owner_created", "portal", "actor_key", "created_at"),
    Index("ix_data_validation_actions_physical_state", "physical_ref", "state"),
    Index("ix_data_validation_actions_state_expiry", "state", "expires_at"),
)

# Private item-ID reverse-reference index: one durable run per verified operator. Only item IDs,
# closed type/state codes, Portal created/modified integers, times and counts are retained: never
# titles, owners, JSON paths or keys, configuration bodies, URLs or digests, search text or tokens.
REFERENCES_GATE = "references"
reference_runs = Table(
    "reference_runs",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    # Compare-and-swap counter: each batch, rebuild or delete must name the revision it read.
    Column("revision", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("blocked_reason", String(16)),
    Column("cursor_created_ms", BigInteger, nullable=False),
    Column("cursor_offset", Integer, nullable=False),
    Column("tie_uncertain", Boolean, nullable=False),
    Column("pages_completed", Integer, nullable=False),
    Column("parsed_sources", Integer, nullable=False),
    Column("limited_sources", Integer, nullable=False),
    Column("unsupported_sources", Integer, nullable=False),
    Column("unreadable_sources", Integer, nullable=False),
    Column("edge_count", Integer, nullable=False),
    Column("started_at", UTCDateTime(), nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
    Column("finished_at", UTCDateTime()),
    UniqueConstraint("portal", "actor_key"),
    Index("ix_reference_runs_updated", "updated_at"),
)

reference_sources = Table(
    "reference_sources",
    metadata,
    Column(
        "run_id", String(ID_LENGTH), ForeignKey("reference_runs.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("source_id", String(ID_LENGTH), primary_key=True),
    Column("type_code", String(24), nullable=False),
    Column("state", String(16), nullable=False),
    Column("created_ms", BigInteger, nullable=False),
    Column("modified_ms", BigInteger),
    Column("observed_at", UTCDateTime(), nullable=False),
)

reference_edges = Table(
    "reference_edges",
    metadata,
    Column(
        "run_id", String(ID_LENGTH), ForeignKey("reference_runs.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("source_id", String(ID_LENGTH), primary_key=True),
    Column("target_id", String(ID_LENGTH), primary_key=True),
    Index("ix_reference_edges_target", "run_id", "target_id", "source_id"),
)

log_debug_recovery_checks = Table(
    "log_debug_recovery_checks",
    metadata,
    Column(
        "action_id",
        String(ID_LENGTH),
        ForeignKey("log_debug_actions.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    Column("failure_count", Integer, nullable=False, server_default="0"),
    Column("next_check_at", UTCDateTime()),
    Column("block_reason", String(24)),
    Column("action_version", Integer, nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
)

# Private fixed-policy alerts. Minimal evidence is independent of job/trace retention.
alert_heads = Table(
    "alert_heads",
    metadata,
    Column("portal", String(PORTAL_LENGTH), primary_key=True),
    Column("actor_key", String(ACTOR_LENGTH), primary_key=True),
    Column("actor", String(ACTOR_LENGTH), nullable=False),
    Column("probe", String(16), primary_key=True),
    Column("revision", Integer, nullable=False),
    Column("active_alert", String(ID_LENGTH)),
    Column("active_since", UTCDateTime()),
    Column("active_evidence", Text),
    Column("last_evaluation", Text, nullable=False),
)
alert_events = Table(
    "alert_events",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("probe", String(16), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("evaluated_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Column("archive_id", String(ID_LENGTH)),
    Column("preview_id", String(ID_LENGTH)),
    Column("preview_payload", Text),
    Index("uq_alert_events_preview_id", "preview_id", unique=True),
    UniqueConstraint("portal", "actor_key", "probe", "revision"),
    Index("ix_alert_events_archive", "portal", "actor_key", "probe", "archive_id", "revision"),
    Index("ix_alert_events_owner_time", "portal", "actor_key", "evaluated_at"),
)
alert_previews = Table(
    "alert_previews",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("session_ref", String(64), nullable=False),
    Column("kind", String(16), nullable=False, server_default="evaluation"),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
    Column("payload", Text, nullable=False),
    Column("result", Text),
    Index("ix_alert_previews_created", "created_at"),
)
alert_archives = Table(
    "alert_archives",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("probe", String(16), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("archived_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("portal", "actor_key", "probe", "revision"),
    Index("ix_alert_archives_owner", "portal", "actor_key", "archived_at"),
)
alert_maintenance_heads = Table(
    "alert_maintenance_heads",
    metadata,
    Column("portal", String(PORTAL_LENGTH), primary_key=True),
    Column("actor_key", String(ACTOR_LENGTH), primary_key=True),
    Column("actor", String(ACTOR_LENGTH), nullable=False),
    Column("probe", String(16), primary_key=True),
    Column("revision", Integer, nullable=False),
    Column("changed_at", UTCDateTime(), nullable=False),
    Column("window", Text, nullable=False),
)
alert_maintenance_events = Table(
    "alert_maintenance_events",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("probe", String(16), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("action", String(16), nullable=False),
    Column("changed_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("portal", "actor_key", "probe", "revision"),
    Index("ix_alert_maintenance_owner", "portal", "actor_key", "probe", "action"),
)
# Recurring UTC quiet-hours rules, one per alert probe. The payload is the whole
# QuietHoursRule JSON; revision is the compare-and-swap counter.
alert_quiet_hours = Table(
    "alert_quiet_hours",
    metadata,
    Column("portal", String(PORTAL_LENGTH), primary_key=True),
    Column("actor_key", String(ACTOR_LENGTH), primary_key=True),
    Column("actor", String(ACTOR_LENGTH), nullable=False),
    Column("probe", String(16), primary_key=True),
    Column("revision", Integer, nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_alert_quiet_hours_owner", "portal", "actor_key", "updated_at"),
)
# Recorded (dry-run only) notification deliveries for saved-health evaluations.
# Nothing here was ever sent anywhere; each row is the recorded intent for one
# inbox evaluation, kept to the latest 100 per owner and 10,000 globally.
alert_notification_deliveries = Table(
    "alert_notification_deliveries",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("evaluation_id", String(ID_LENGTH), nullable=False),
    Column("probe", String(16), nullable=False),
    Column("outcome", String(16), nullable=False),
    Column("alert_id", String(ID_LENGTH)),
    Column("dedupe_key", String(64)),
    Column("adapter", String(16), nullable=False),
    Column("status", String(16), nullable=False),
    Column("recorded_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("portal", "actor_key", "evaluation_id"),
    Index("ix_alert_notification_deliveries_owner", "portal", "actor_key", "recorded_at"),
)
incident_heads = Table(
    "incident_heads",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("revision", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("title", Text, nullable=False),
    Column("member_ids", Text, nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("updated_at", UTCDateTime(), nullable=False),
    Index("ix_incident_heads_owner", "portal", "actor_key", "updated_at"),
)
incident_events = Table(
    "incident_events",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("incident_id", String(ID_LENGTH), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("changed_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("incident_id", "revision"),
    Index("ix_incident_events_owner", "portal", "actor_key", "incident_id", "revision"),
)

# Immutable private notices; source jobs/traces may be pruned independently.
job_failure_notices = Table(
    "job_failure_notices",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("job_id", String(ID_LENGTH), nullable=False),
    Column("kind", String(32), nullable=False),
    Column("evaluated_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("portal", "actor_key", "job_id"),
    Index("ix_job_failure_notices_owner", "portal", "actor_key", "evaluated_at"),
)

# Permanent original apply requests; no FK to receipts or prunable jobs.
job_notice_attempts = Table(
    "job_notice_attempts",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_job_notice_attempts_owner", "portal", "actor_key", "requested_at"),
)

# One claim per retained job-notice receipt; old permanent originals also prevent replay.
job_notice_claims = Table(
    "job_notice_claims",
    metadata,
    Column("id", String(ID_LENGTH), ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
)

# One transient claim per retained evaluation ticket; cleanup cascades with its receipt.
evaluation_request_claims = Table(
    "evaluation_request_claims",
    metadata,
    Column("id", String(ID_LENGTH), ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
)
# Bounded immutable original requests have no FK to expiring receipts/source evidence.
evaluation_requests = Table(
    "evaluation_requests",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_evaluation_requests_owner", "portal", "actor_key", "requested_at"),
)

maintenance_request_claims = Table(
    "maintenance_request_claims",
    metadata,
    Column("id", String(ID_LENGTH), ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("family", String(16), nullable=False),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
)
maintenance_requests = Table(
    "maintenance_requests",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("family", String(16), nullable=False),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_maintenance_requests_owner", "portal", "actor_key", "family", "requested_at"),
)

# Archive claims expire only with their existing receipts; original requests do not.
archive_request_claims = Table(
    "archive_request_claims",
    metadata,
    Column("id", String(ID_LENGTH), ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
)
archive_requests = Table(
    "archive_requests",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_archive_requests_owner", "portal", "actor_key", "requested_at"),
)

# Private accepted operator requests are independent of prunable receipts/source rows.
incident_request_claims = Table(
    "incident_request_claims",
    metadata,
    Column("id", String(ID_LENGTH), ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
)
incident_requests = Table(
    "incident_requests",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_incident_requests_owner", "portal", "actor_key", "requested_at"),
)

# Immutable private certificate validity-window notices and bounded original requests.
certificate_notices = Table(
    "certificate_notices",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("dedupe_key", String(64), nullable=False),
    Column("evaluated_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("portal", "actor_key", "dedupe_key"),
    Index("ix_certificate_notices_owner", "portal", "actor_key", "evaluated_at"),
)
certificate_notice_claims = Table(
    "certificate_notice_claims",
    metadata,
    Column("id", String(ID_LENGTH), ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
)
certificate_notice_requests = Table(
    "certificate_notice_requests",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_certificate_notice_requests_owner", "portal", "actor_key", "requested_at"),
)

# Archive membership never edits immutable positive notice payloads or dedupe keys.
notice_archives = Table(
    "notice_archives",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("family", String(16), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("archived_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint("portal", "actor_key", "family", "revision"),
    Index("ix_notice_archives_owner", "portal", "actor_key", "family", "archived_at"),
)
job_notice_archive_members = Table(
    "job_notice_archive_members",
    metadata,
    Column("notice_id", String(ID_LENGTH), ForeignKey("job_failure_notices.id"), primary_key=True),
    Column("archive_id", String(ID_LENGTH), ForeignKey("notice_archives.id"), nullable=False),
)
certificate_notice_archive_members = Table(
    "certificate_notice_archive_members",
    metadata,
    Column("notice_id", String(ID_LENGTH), ForeignKey("certificate_notices.id"), primary_key=True),
    Column("archive_id", String(ID_LENGTH), ForeignKey("notice_archives.id"), nullable=False),
)
notice_archive_claims = Table(
    "notice_archive_claims",
    metadata,
    Column("id", String(ID_LENGTH), ForeignKey("alert_previews.id", ondelete="CASCADE"), primary_key=True),
    *_owner_columns(),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("witness", String(64), nullable=False),
)
notice_archive_requests = Table(
    "notice_archive_requests",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("family", String(16), nullable=False),
    Column("requested_at", UTCDateTime(), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_notice_archive_requests_owner", "portal", "actor_key", "family", "requested_at"),
)

# Independent of receipt cleanup: consumed sharing originals and item fences never expire.
group_sharing_previews = Table(
    "group_sharing_previews",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("session_ref", String(64), nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime(), nullable=False),
    Column("original_ref", String(64), nullable=False),
    Column("payload", Text, nullable=False),
    Index("ix_group_sharing_previews_owner", "portal", "actor_key"),
)
group_sharing_actions = Table(
    "group_sharing_actions",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("item_id", String(32), nullable=False),
    Column("group_id", String(32), nullable=False),
    Column("recovery_of", String(ID_LENGTH), ForeignKey("group_sharing_actions.id"), unique=True),
    Column("preview_id", String(ID_LENGTH), unique=True),
    Column("session_ref", String(64)),
    Column("created_at", UTCDateTime(), nullable=False),
    Column("expires_at", UTCDateTime()),
    Column("original_ref", String(64)),
    Column("payload", Text),
    Column("state", String(16), nullable=False),
    Column("claimed_at", UTCDateTime()),
    Column("intent_at", UTCDateTime()),
    Column("completed_at", UTCDateTime()),
    Column("receipt", String(16)),
    Index("ix_group_sharing_actions_owner", "portal", "actor_key", "created_at"),
)
group_sharing_item_fences = Table(
    "group_sharing_item_fences",
    metadata,
    Column("portal", String(PORTAL_LENGTH), primary_key=True),
    Column("item_id", String(32), primary_key=True),
    Column(
        "action_id", String(ID_LENGTH), ForeignKey("group_sharing_actions.id"), nullable=False, unique=True
    ),
)


config_snapshots = Table(
    "config_snapshots",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("created_at", UTCDateTime(), nullable=False),
    # One SHA-256 digest per configuration key as JSON text; never a value or a secret.
    Column("fingerprint", Text, nullable=False),
    Index("ix_config_snapshots_owner", "portal", "actor_key", "created_at"),
)


webhooks = Table(
    "webhooks",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    *_owner_columns(),
    Column("name", String(128), nullable=False),
    Column("url", String(2048), nullable=False),
    Column("events", Text, nullable=False),
    # Whether a signing secret was supplied at creation. The secret itself is
    # never stored, and no digest of it is kept either.
    Column("has_secret", Boolean, nullable=False),
    Column("active", Boolean, nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Index("ix_webhooks_owner", "portal", "actor_key"),
)

webhook_deliveries = Table(
    "webhook_deliveries",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column("webhook_id", String(ID_LENGTH), ForeignKey("webhooks.id", ondelete="CASCADE"), nullable=False),
    *_owner_columns(),
    Column("event", String(64), nullable=False),
    Column("status", String(16), nullable=False),
    Column("payload", Text, nullable=False),
    Column("created_at", UTCDateTime(), nullable=False),
    Index("ix_webhook_deliveries_owner", "portal", "actor_key", "created_at"),
    Index("ix_webhook_deliveries_webhook", "webhook_id", "created_at"),
)
