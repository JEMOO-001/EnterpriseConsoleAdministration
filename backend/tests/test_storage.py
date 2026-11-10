"""Operation storage: versioned migrations on real temporary SQLite files, URL secrecy, and the
PostgreSQL dialect/driver path. No live PostgreSQL exists here: the PostgreSQL tests render its
DDL and locking SQL and prove the asyncpg driver path fails visibly, nothing more."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from pydantic import ValidationError
from sqlalchemy import insert, select, text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import StatementError

from app.core.config import LOCAL_DATABASE, ROOT, Settings
from app.operations.job_store import ADMISSION_LOCK
from app.storage.database import Database, StorageUnavailable
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import admission_gates, metadata, schedules
from tests.conftest import sqlite_url


def database(path: Path, **options) -> Database:
    return Database(DatabaseLocation.sqlite_file(path), **options)


def test_fresh_file_migrates_to_head_and_matches_the_application_schema(tmp_path):
    async def run():
        store = database(tmp_path / "fresh.sqlite3")
        assert await store.open()
        status = await store.status()
        assert (status.available, status.engine, status.schema_version) == (
            True,
            "sqlite",
            SchemaMigrator().head,
        )
        async with store._engine.connect() as connection:
            drift = await connection.run_sync(
                lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
            )
        async with store.transaction() as session:
            gates = (await session.execute(select(admission_gates.c.name))).scalars().all()
        await store.close()
        return drift, gates

    drift, gates = asyncio.run(run())
    # The revision creates exactly the tables, columns, indexes, and constraints the code uses.
    assert drift == []
    assert sorted(gates) == ["inventory", "metrics", "monitoring", "references", "work"]


def test_records_survive_close_and_reopen_without_remigrating(tmp_path):
    path = tmp_path / "durable.sqlite3"
    created = datetime(2026, 10, 8, 12, 30, 15, 123456, tzinfo=UTC)

    async def write():
        store = database(path)
        assert await store.open()
        async with store.transaction() as session:
            await session.execute(
                insert(schedules).values(
                    id="c" * 32,
                    kind="portal_health",
                    portal=PORTAL_URL,
                    actor_key="alice",
                    actor="alice",
                    interval_seconds=60,
                    enabled=True,
                    created_at=created,
                    updated_at=created,
                    next_run_at=created + timedelta(minutes=1),
                    version=0,
                )
            )
        await store.close()

    async def read():
        store = database(path, migrate_on_start=False)
        assert await store.open()
        async with store.transaction() as session:
            row = (await session.execute(select(schedules))).one()
        await store.close()
        return row

    asyncio.run(write())
    row = asyncio.run(read())
    # Timestamps come back aware and equal, including microseconds, on SQLite.
    assert row.created_at == created and row.created_at.tzinfo is not None
    assert row.next_run_at == created + timedelta(minutes=1)


PORTAL_URL = "https://example.test/portal"


def test_naive_timestamps_are_rejected_and_offsets_are_normalized_to_utc(tmp_path):
    async def run():
        store = database(tmp_path / "time.sqlite3")
        await store.open()
        local = datetime(2026, 10, 8, 15, 0, tzinfo=timezone(timedelta(hours=3)))
        values = dict(
            kind="portal_health",
            portal=PORTAL_URL,
            actor_key="a",
            actor="a",
            interval_seconds=60,
            enabled=False,
            version=0,
        )
        async with store.transaction() as session:
            await session.execute(
                insert(schedules).values(id="d" * 32, created_at=local, updated_at=local, **values)
            )
        # A Console bug, not an outage: storage stays available for the next unit of work.
        with pytest.raises(StatementError):
            async with store.transaction() as session:
                naive = datetime(2026, 10, 8, 12, 0)
                await session.execute(
                    insert(schedules).values(id="e" * 32, created_at=naive, updated_at=naive, **values)
                )
        async with store.transaction() as session:
            stored = (await session.execute(select(schedules.c.created_at))).scalars().all()
        await store.close()
        return stored

    assert asyncio.run(run()) == [datetime(2026, 10, 8, 12, 0, tzinfo=UTC)]


def test_unknown_revision_and_unmigrated_schema_are_visible_storage_failures(tmp_path):
    future = tmp_path / "future.sqlite3"
    empty = tmp_path / "empty.sqlite3"

    async def run():
        store = database(future)
        assert await store.open()
        async with store.transaction() as session:
            await session.execute(
                text("UPDATE alembic_version SET version_num = '9999_from_a_newer_console'")
            )
        await store.close()
        reopened = database(future)
        assert not await reopened.open()
        status = await reopened.status()
        with pytest.raises(StorageUnavailable):
            async with reopened.transaction():
                pass
        await reopened.close()

        # A least-privilege runtime does not migrate; the operator runs the migration command.
        strict = database(empty, migrate_on_start=False)
        assert not await strict.open()
        strict_status = await strict.status()
        await strict.close()
        migrated = database(empty)
        assert await migrated.open()
        await migrated.close()
        return status, strict_status

    status, strict_status = asyncio.run(run())
    assert not status.available and "not recognized" in status.message
    assert status.schema_version is None
    assert not strict_status.available and "migration command" in strict_status.message


def test_migration_downgrades_and_upgrades_again(tmp_path):
    async def run():
        store = database(tmp_path / "cycle.sqlite3")
        assert await store.open()
        migrator = SchemaMigrator()
        async with store._engine.begin() as connection:
            await connection.run_sync(lambda sync: migrator.downgrade(sync, "base"))
            tables = await connection.run_sync(lambda sync: sync.dialect.get_table_names(sync))
            await connection.run_sync(lambda sync: migrator.upgrade(sync))
            current = await connection.run_sync(migrator.current)
        await store.close()
        return tables, current

    tables, current = asyncio.run(run())
    assert tables == ["alembic_version"]
    assert current == SchemaMigrator().head


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://console:secret-sentinel@db.example/console",
        "postgresql+psycopg2://console:secret-sentinel@db.example/console",
        "mysql+aiomysql://console:secret-sentinel@db.example/console",
        "postgresql+asyncpg://console:secret-sentinel@db.example/console?options=-csearch_path%3Dx",
        "postgresql+asyncpg://console:secret-sentinel@/console",
        "sqlite:///C:/console.sqlite3",
        "sqlite+aiosqlite:///:memory:",
        "sqlite+aiosqlite://",
        "sqlite+aiosqlite:///relative/console.sqlite3",
        "not a url secret-sentinel",
    ],
)
def test_unsupported_database_urls_are_rejected_without_echoing_them(monkeypatch, url):
    monkeypatch.setenv("CONSOLE_DATABASE_URL", url)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)
    assert "secret-sentinel" not in str(error.value) and "db.example" not in str(error.value)


def test_database_urls_are_secret_and_the_default_is_an_absolute_runtime_file(monkeypatch, tmp_path):
    url = "postgresql+asyncpg://console:secret-sentinel@db.example:5432/console?ssl=verify-full"
    monkeypatch.setenv("CONSOLE_DATABASE_URL", url)
    configured = Settings(_env_file=None)
    assert "secret-sentinel" not in repr(configured) and "secret-sentinel" not in str(configured.model_dump())
    location = configured.database_location()
    assert location.engine == "postgresql" and "secret-sentinel" not in repr(location) + location.describe()
    monkeypatch.delenv("CONSOLE_DATABASE_URL")
    monkeypatch.chdir(tmp_path)
    default = Settings(_env_file=None).database_location()
    assert (
        default.sqlite_path == LOCAL_DATABASE.resolve() == (ROOT / ".runtime" / "console.sqlite3").resolve()
    )
    assert default.sqlite_path.is_absolute()
    assert (
        Settings(_env_file=None, database_url=sqlite_url(tmp_path / "x.sqlite3")).database_location().engine
        == "sqlite"
    )


def test_postgresql_migration_renders_complete_ddl_and_the_admission_lock():
    ddl = SchemaMigrator().offline_sql("postgresql+asyncpg://")
    for statement in (
        "CREATE TABLE alembic_version",
        "CREATE TABLE traces",
        "CREATE TABLE trace_steps",
        "CREATE TABLE schedules",
        "CREATE TABLE jobs",
        "CREATE TABLE admission_gates",
        "CREATE TABLE retention_runs",
        "TIMESTAMP WITH TIME ZONE",
        "CONSTRAINT uq_jobs_schedule_id_scheduled_for UNIQUE (schedule_id, scheduled_for)",
        "ON DELETE CASCADE",
        "CREATE INDEX ix_jobs_status_lease ON jobs (status, lease_expires_at)",
        "INSERT INTO admission_gates (name) VALUES ('work')",
        "INSERT INTO alembic_version (version_num) VALUES ('0001_operation_records')",
    ):
        assert statement in ddl, statement
    # Admission locks the gate row on PostgreSQL; SQLite relies on BEGIN IMMEDIATE instead.
    assert str(ADMISSION_LOCK.compile(dialect=postgresql.dialect())).endswith("FOR UPDATE")
    assert "FOR UPDATE" not in str(ADMISSION_LOCK.compile(dialect=sqlite.dialect()))


def test_postgresql_driver_path_fails_visibly_without_revealing_the_url(caplog):
    """Not a live PostgreSQL integration: nothing listens on port 1, so the asyncpg connection
    attempt must fail and leave storage unavailable instead of pretending to succeed."""
    caplog.set_level(logging.DEBUG)
    location = DatabaseLocation.parse("postgresql+asyncpg://console:secret-sentinel@127.0.0.1:1/console")

    async def run():
        store = Database(location)
        opened = await store.open()
        driver = store._engine.dialect.driver
        status = await store.status()
        await store.close()
        return opened, driver, status

    opened, driver, status = asyncio.run(run())
    assert (opened, driver, status.available, status.engine) == (False, "asyncpg", False, "postgresql")
    assert "could not be opened" in status.message
    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert "secret-sentinel" not in logged + status.message and "127.0.0.1:1" not in logged
