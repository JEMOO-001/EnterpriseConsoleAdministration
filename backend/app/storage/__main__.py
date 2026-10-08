"""Operation-storage commands. Output names the engine and schema revision, never the URL.

upgrade         apply versioned migrations to the configured database
status          report whether the configured database is at the required revision
postgresql-sql  print the PostgreSQL upgrade DDL without connecting (for review or a DBA run)
"""

import argparse
import asyncio
import sys

from app.core.config import Settings
from app.storage.database import Database
from app.storage.migrations import SchemaMigrator


async def report(migrate: bool) -> int:
    database = Database(Settings().database_location(), migrate_on_start=migrate)
    try:
        status = await database.status()
    finally:
        await database.close()
    state = "available" if status.available else "unavailable"
    print(f"Operation storage ({status.engine}): {state}; schema revision {status.schema_version or 'none'}.")
    if not status.available:
        print(status.message)
    return 0 if status.available else 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.storage")
    parser.add_argument("command", choices=["upgrade", "status", "postgresql-sql"])
    command = parser.parse_args().command
    if command == "postgresql-sql":
        print(SchemaMigrator().offline_sql("postgresql+asyncpg://"))
        return
    sys.exit(asyncio.run(report(migrate=command == "upgrade")))


main()
