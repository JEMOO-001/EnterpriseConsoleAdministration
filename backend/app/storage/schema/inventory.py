"""Operation-record tables for inventory."""

from sqlalchemy import (
    Column,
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
