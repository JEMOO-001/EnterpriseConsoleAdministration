"""Operation-record tables for data validation."""

from sqlalchemy import (
    Column,
    Index,
    Integer,
    String,
    Table,
    Text,
)

from app.storage.schema.common import (
    ID_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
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
