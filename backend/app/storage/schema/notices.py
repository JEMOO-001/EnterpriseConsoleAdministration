"""Operation-record tables for notices."""

from sqlalchemy import (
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
    ID_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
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
