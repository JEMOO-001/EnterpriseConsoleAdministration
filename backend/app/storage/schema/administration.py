"""Operation-record tables for administration."""

from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Index,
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
