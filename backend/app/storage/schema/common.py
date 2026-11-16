"""Shared schema base: the metadata, column helpers and length constants.

Domain table modules import from here; ``schema/__init__.py`` re-exports
everything so ``from app.storage.schema import <table>`` keeps working.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    String,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

metadata = MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    }
)

ID_LENGTH = 32  # uuid4().hex
ACTOR_LENGTH = 128
PORTAL_LENGTH = 512
CODE_LENGTH = 64
TEXT_LENGTH = 400


class UTCDateTime(TypeDecorator):
    """Aware UTC in and out on every engine. SQLite has no time zones, so it stores naive UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Operation records require timezone-aware timestamps.")
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _owner_columns() -> list[Column]:
    """The verified operator who owns a record: the Portal plus the exact canonical username."""
    return [
        Column("portal", String(PORTAL_LENGTH), nullable=False),
        Column("actor_key", String(ACTOR_LENGTH), nullable=False),
        Column("actor", String(ACTOR_LENGTH), nullable=False),
    ]
