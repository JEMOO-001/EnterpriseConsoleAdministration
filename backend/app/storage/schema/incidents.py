"""Operation-record tables for incidents."""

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
    ID_LENGTH,
    UTCDateTime,
    _owner_columns,
    metadata,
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
