"""Validated operation-storage locations.

A database URL can carry a password, so it is held as a secret: it is never logged, returned,
or included in error messages. Only the engine name and a fixed description are shown.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

EngineName = Literal["sqlite", "postgresql"]
POSTGRESQL_DRIVER = "postgresql+asyncpg"
SQLITE_DRIVER = "sqlite+aiosqlite"
# asyncpg's TLS modes are the only connection option accepted in the URL.
POSTGRESQL_SSL_MODES = frozenset({"disable", "allow", "prefer", "require", "verify-ca", "verify-full"})


@dataclass(frozen=True)
class DatabaseLocation:
    url: URL = field(repr=False)
    engine: EngineName

    @classmethod
    def parse(cls, value: str) -> "DatabaseLocation":
        """Accept PostgreSQL through asyncpg or a durable SQLite file; messages never echo the URL."""
        unsupported = ValueError(
            "Use a postgresql+asyncpg:// URL or sqlite+aiosqlite:/// with an absolute file path."
        )
        try:
            url = make_url(value)
        except (ArgumentError, ValueError):
            raise unsupported from None
        if url.drivername == POSTGRESQL_DRIVER:
            if not url.host or not url.database or not url.username:
                raise ValueError("A PostgreSQL URL needs a host, a database, and a user.")
            for key, option in url.query.items():
                if key != "ssl" or not isinstance(option, str) or option not in POSTGRESQL_SSL_MODES:
                    raise ValueError("A PostgreSQL URL may only set the ssl mode as a query option.")
            return cls(url, "postgresql")
        if url.drivername == SQLITE_DRIVER:
            database = url.database or ""
            if (
                url.host
                or url.port
                or url.username
                or url.password
                or url.query
                or database in ("", ":memory:")
                or database.startswith("file:")
                or not Path(database).is_absolute()
            ):
                raise ValueError(
                    "A SQLite URL needs an absolute file path; in-memory storage is not durable."
                )
            return cls(url, "sqlite")
        raise unsupported

    @classmethod
    def sqlite_file(cls, path: Path) -> "DatabaseLocation":
        return cls(URL.create(SQLITE_DRIVER, database=str(path.resolve())), "sqlite")

    @property
    def sqlite_path(self) -> Path | None:
        return Path(self.url.database) if self.engine == "sqlite" and self.url.database else None

    def describe(self) -> str:
        if self.engine == "postgresql":
            return "PostgreSQL operation storage (asyncpg)."
        return (
            "Local SQLite development storage; it does not establish PostgreSQL compatibility "
            "or shared deployment readiness."
        )
