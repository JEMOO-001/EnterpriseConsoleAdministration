"""Operation-record tables for usage."""

from sqlalchemy import (
    Column,
    ForeignKey,
    Index,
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
