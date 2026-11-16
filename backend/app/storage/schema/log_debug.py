"""Operation-record tables for log debug."""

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
    ACTOR_LENGTH,
    ID_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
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
