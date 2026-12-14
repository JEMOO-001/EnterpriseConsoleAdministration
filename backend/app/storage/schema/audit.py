"""Operation-record table for the Console activity log."""

from sqlalchemy import Column, Index, String, Table

from app.storage.schema.common import ID_LENGTH, UTCDateTime, metadata

# Append-only: rows are never updated, and are not removed with traces or jobs.
console_audit_events = Table(
    "console_audit_events",
    metadata,
    Column("id", String(ID_LENGTH), primary_key=True),
    Column("occurred_at", UTCDateTime(), nullable=False),
    Column("portal", String(512), nullable=False),
    Column("actor", String(128), nullable=False),
    Column("area", String(16), nullable=False),
    Column("action", String(48), nullable=False),
    Column("target", String(256), nullable=False),
    Column("outcome", String(8), nullable=False),
    Column("detail", String(400), nullable=False),
    Index("ix_console_audit_events_time", "occurred_at"),
    Index("ix_console_audit_events_area", "area", "occurred_at"),
)
