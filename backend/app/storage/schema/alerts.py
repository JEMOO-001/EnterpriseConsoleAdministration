"""Operation-record tables for alerts."""

from sqlalchemy import (
    Column,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)

from app.storage.schema.common import (
    ACTOR_LENGTH,
    ID_LENGTH,
    PORTAL_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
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
