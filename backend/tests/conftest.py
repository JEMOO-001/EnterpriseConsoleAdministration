"""Every test runs against its own migrated temporary SQLite file, never the Console development
database or the UI fixture's file, and with automatic worker ticks disabled (tests pump explicitly).
"""

import asyncio
import shutil
from pathlib import Path

import pytest

from app.core.config import RUNTIME_DIRECTORY
from app.storage.database import Database
from app.storage.location import DatabaseLocation


def pytest_configure(config) -> None:
    # Temporary test files live in the ignored .runtime directory, which is writable even where
    # the user temp directory is restricted. pytest clears this directory at the start of a run.
    if not config.option.basetemp:
        config.option.basetemp = str(RUNTIME_DIRECTORY / "pytest")


def sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path.as_posix()}"


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory) -> Path:
    """One real Alembic migration per run; tests copy the migrated file."""
    path = tmp_path_factory.mktemp("storage-template") / "console.sqlite3"

    async def migrate():
        database = Database(DatabaseLocation.sqlite_file(path))
        assert await database.open()
        await database.close()

    asyncio.run(migrate())
    return path


@pytest.fixture(autouse=True)
def isolated_console_roles(tmp_path, monkeypatch) -> None:
    """A developer's own .runtime/console-roles.json must never change what a test sees."""
    from app.auth import roles

    monkeypatch.setattr(roles, "ROLES_FILE", tmp_path / "console-roles.json")


@pytest.fixture(autouse=True)
def isolated_operation_storage(tmp_path, monkeypatch, migrated_template) -> Path:
    target = tmp_path / "console.sqlite3"
    for suffix in ("", "-wal", "-shm"):
        source = Path(f"{migrated_template}{suffix}")
        if source.exists():
            shutil.copyfile(source, Path(f"{target}{suffix}"))
    monkeypatch.setenv("CONSOLE_DATABASE_URL", sqlite_url(target))
    monkeypatch.setenv("CONSOLE_FIXTURE_DATABASE_URL", sqlite_url(target))
    monkeypatch.setenv("CONSOLE_WORKER_ENABLED", "false")
    monkeypatch.setenv("CONSOLE_DATABASE_MIGRATE_ON_START", "true")
    return target
