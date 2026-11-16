"""Operation-record tables for references."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
)

from app.storage.schema.common import (
    ID_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
)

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
