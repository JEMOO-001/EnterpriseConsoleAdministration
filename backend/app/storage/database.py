import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from traceback import clear_frames
from typing import TypeVar, cast

import anyio
from sqlalchemy import event, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.clock import Clock
from app.storage.location import DatabaseLocation, EngineName
from app.storage.migrations import SchemaMigrator

# Database, driver, pool, and connection failures. A statement the Console built incorrectly is a
# Console error, not an outage. SQLAlchemy messages can contain statements and bound values, so
# only the exception class is ever logged.
STORAGE_ERRORS = (DBAPIError, PoolTimeout, OSError, TimeoutError)
log = logging.getLogger("enterprise_console.storage")
T = TypeVar("T")


class StorageUnavailable(Exception):
    """Operation storage cannot complete a required read or write; never replaced by memory."""

    code = "STORAGE_UNAVAILABLE"
    message = "Operation storage is unavailable. Check the Console database and its self-health."


class SchemaProblem(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


async def shielded(operation: Awaitable[T], seconds: float = 5) -> T:
    """Drain one owned, short storage unit before propagating caller cancellation.

    Parent AnyIO and native asyncio cancellation must not repeatedly interrupt
    the same database connection cleanup. The operation has its own deadline;
    caller cancellation is remembered and re-raised after its task is drained.
    This helper is for record writes, never outbound requests or ordinary work.
    """

    async def bounded() -> tuple[T | None, BaseException | None]:
        deadline = asyncio.timeout(seconds)
        try:
            async with deadline:
                return await operation, None
        except BaseException as error:
            if isinstance(error, TimeoutError) and deadline.expired():
                # The owned operation and session have fully unwound. Discarded
                # cancellation tracebacks can still retain a driver cursor and
                # its transaction lock after connection invalidation.
                _discard_exception_frames(error)
                error = StorageUnavailable()
            # A cancelled asyncio.shield can log a later child failure even when
            # another await drains it. Carry the outcome privately as data instead.
            return None, error

    cancelled: asyncio.CancelledError | None = None
    with anyio.CancelScope(shield=True):
        task = asyncio.create_task(bounded())
        while True:
            try:
                result, error = await asyncio.shield(task)
            except asyncio.CancelledError as cancellation:
                if task.done():
                    if not task.cancelled():
                        task.result()
                    raise cancelled or cancellation from cancellation
                cancelled = cancellation
            else:
                break
    if cancelled is not None:
        raise cancelled
    if error is not None:
        raise error
    return cast(T, result)


def _discard_exception_frames(error: BaseException) -> None:
    """Release locals only from the deadline exception we deliberately discard."""
    pending, seen = [error], set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if current.__traceback__ is not None:
            clear_frames(current.__traceback__)
        for linked in (current.__cause__, current.__context__):
            if linked is not None:
                pending.append(linked)


@dataclass(frozen=True)
class StorageStatus:
    available: bool
    engine: EngineName
    schema_version: str | None
    message: str


def _sqlite_connect(dbapi_connection, connection_record) -> None:
    # SQLAlchemy emits BEGIN itself (see _sqlite_begin); the driver must not begin implicitly.
    dbapi_connection.isolation_level = None
    cursor = dbapi_connection.cursor()
    for pragma in ("journal_mode=WAL", "foreign_keys=ON", "busy_timeout=5000", "synchronous=NORMAL"):
        cursor.execute(f"PRAGMA {pragma}")
    cursor.close()


def _sqlite_begin(connection: Connection) -> None:
    # IMMEDIATE takes the write lock up front, so read-then-write units of work in competing
    # processes wait for each other instead of failing to upgrade a read lock.
    connection.exec_driver_sql("BEGIN IMMEDIATE")


class Database:
    """Operation storage lifecycle: engine, versioned schema, and one transaction per unit of work.

    Sessions are never shared between concurrent tasks. A failed open or query makes storage
    visibly unavailable; it is re-examined at most every REOPEN_SECONDS.
    """

    REOPEN_SECONDS = 15
    CONNECT_SECONDS = 5

    def __init__(
        self,
        location: DatabaseLocation,
        migrator: SchemaMigrator | None = None,
        *,
        migrate_on_start: bool = True,
        clock: Clock | None = None,
    ):
        self._location = location
        self._migrator = migrator or SchemaMigrator()
        self._migrate_on_start = migrate_on_start
        self._clock = clock or Clock()
        self._engine: AsyncEngine | None = None
        self._sessions: async_sessionmaker[AsyncSession] | None = None
        self._ready = False
        self._problem = "Operation storage has not been opened."
        self._retry_at = 0.0
        self._lock = asyncio.Lock()

    @property
    def engine(self) -> EngineName:
        return self._location.engine

    def describe(self) -> str:
        return self._location.describe()

    async def open(self) -> bool:
        async with self._lock:
            return await self._open()

    async def close(self) -> None:
        async with self._lock:
            self._ready = False
            self._problem = "Operation storage is closed."
            if self._engine is not None:
                await self._engine.dispose()
                self._engine = self._sessions = None

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """One session and transaction; committed on success, rolled back on any exception."""
        await self._ensure_ready()
        try:
            async with self._sessions() as session, session.begin():
                yield session
        except STORAGE_ERRORS as error:
            self._fail(error, "An operation-storage read or write failed.")
            # A query failure on an open database is re-examined promptly, not after the full delay.
            self._retry_at = self._clock.monotonic() + 1
            raise StorageUnavailable() from None

    async def status(self) -> StorageStatus:
        try:
            async with self.transaction() as session:
                revision = (await session.execute(text("SELECT version_num FROM alembic_version"))).scalar()
        except StorageUnavailable:
            return StorageStatus(False, self.engine, None, self._problem)
        if revision != self._migrator.head:
            self._ready = False
            self._problem = "The operation-storage schema changed while the Console was running."
            return StorageStatus(False, self.engine, revision, self._problem)
        return StorageStatus(True, self.engine, revision, self.describe())

    async def _ensure_ready(self) -> None:
        if self._ready:
            return
        async with self._lock:
            if not self._ready and self._clock.monotonic() >= self._retry_at:
                await self._open()
        if not self._ready:
            raise StorageUnavailable()

    async def _open(self) -> bool:
        self._retry_at = self._clock.monotonic() + self.REOPEN_SECONDS
        try:
            if self._engine is None:
                self._engine = self._create_engine()
            async with self._engine.begin() as connection:
                revision = await connection.run_sync(self._prepare_schema)
        except SchemaProblem as problem:
            self._ready, self._problem = False, problem.message
            log.warning("Operation storage schema rejected")
            return False
        except Exception as error:
            # Any failure to connect or migrate leaves the Console running with storage unavailable.
            self._fail(error, "The configured operation database could not be opened or migrated.")
            return False
        self._ready, self._problem = True, ""
        log.info("Operation storage ready at schema revision %s", revision)
        return True

    def _prepare_schema(self, connection: Connection) -> str:
        current, head = self._migrator.current(connection), self._migrator.head
        if current == head:
            return head
        if current is not None and not self._migrator.is_known(current):
            raise SchemaProblem("The database schema revision is not recognized by this Console version.")
        if not self._migrate_on_start:
            raise SchemaProblem(
                "The database schema is not at the required revision. Run the storage migration command."
            )
        self._migrator.upgrade(connection)
        return self._migrator.current(connection)

    def _fail(self, error: BaseException, problem: str) -> None:
        self._ready, self._problem = False, problem
        log.warning("Operation storage unavailable: %s", type(error).__name__)

    def _create_engine(self) -> AsyncEngine:
        # Bound values (actors, identifiers) never appear in SQLAlchemy logs or exception text.
        options = {"hide_parameters": True, "pool_pre_ping": True}
        if self._location.engine == "sqlite":
            self._location.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            engine = create_async_engine(
                self._location.url, connect_args={"timeout": self.CONNECT_SECONDS}, **options
            )
            event.listen(engine.sync_engine, "connect", _sqlite_connect)
            event.listen(engine.sync_engine, "begin", _sqlite_begin)
        else:
            engine = create_async_engine(
                self._location.url,
                connect_args={"timeout": self.CONNECT_SECONDS, "command_timeout": 30},
                pool_size=5,
                max_overflow=5,
                pool_timeout=self.CONNECT_SECONDS * 2,
                **options,
            )
        self._sessions = async_sessionmaker(engine, expire_on_commit=False)
        return engine
