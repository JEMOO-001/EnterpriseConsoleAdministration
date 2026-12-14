"""Per-read owned process supervision for fixed SQL Server aggregate plans."""

import asyncio
import logging
import math
import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import AsyncContextManager

from app.monitoring.hosts.database_driver import DatabaseSetupRequired, NativeMetricConnection
from app.monitoring.hosts.database_models import DatabaseConnectionSettings
from app.monitoring.hosts.database_projection import InvalidDatabaseResponse
from app.monitoring.hosts.database_queries import DatabaseQuery
from app.monitoring.hosts.sqlserver_options import valid_sqlserver_settings
from app.monitoring.hosts.sqlserver_protocol import (
    FETCH_ROWS,
    HEADER,
    MAX_REPLY_BYTES,
    MAX_REQUEST_BYTES,
    QUERY_COLUMNS,
    decode_message,
    decoded_rows,
    encode_frame,
)
from app.monitoring.native_worker_spawn import NativeWorkerStarter

BACKEND_ROOT = Path(__file__).resolve().parents[3]
WORKER_ENTRY = "app.monitoring.hosts.sqlserver_worker:main"
WORKER_ENTRIES = re.compile(
    r"(app\.monitoring\.hosts\.sqlserver_worker|tests\.test_database_metric_sqlserver_[a-z0-9_]+):[a-z_][a-z0-9_]*"
)
WORKER_BOOTSTRAP = (
    "import importlib, sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "module, _, function = sys.argv[2].partition(':')\n"
    "getattr(importlib.import_module(module), function)()\n"
)
WORKER_ENVIRONMENT = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL")
WORKER_FLAGS = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
REPORTED = frozenset({"driver", "timeout", "invalid", "failed", "refused"})
UNCONFIRMED_EXIT = "The SQL Server metric worker exit could not be confirmed."
cleanup_log = logging.getLogger("enterprise_console.database")


class SqlServerReadFailed(Exception):
    def __init__(self):
        super().__init__("The SQL Server metric worker could not complete the read.")


class SqlServerCleanupUnconfirmed(Exception):
    def __init__(self):
        super().__init__(UNCONFIRMED_EXIT)


class SqlServerMetricTransport:
    """NativeConnectionFactory: a fresh worker, fixed TLS/SQL auth and two aggregate query IDs.

    Blocking ODBC calls never execute in the service process. Its ten-second read deadline
    includes asynchronous startup/readiness, connect, fixed fetches and graceful close.
    Pending startup stays owned and quarantined until its late child can be killed/reaped;
    unresolved creation is explicit, not a confirmed exit or an OS launch/lifetime guarantee.
    Once a process is delivered, exceptional cleanup holds cancellation only for bounded reap.
    """

    DEADLINE_SECONDS = 10.0
    START_SECONDS = 3.0
    CONNECT_SECONDS = 3.0
    READ_SECONDS = 3.0
    CLEANUP_SECONDS = 1.0
    EXIT_SECONDS = 0.25
    REAP_SECONDS = 1.0

    def __init__(self, *, worker: str = WORKER_ENTRY):
        if not WORKER_ENTRIES.fullmatch(worker):
            raise ValueError("A fixed SQL Server worker entry is required.")
        self._worker = worker
        self._starter = NativeWorkerStarter(self._spawn, reap_seconds=self.REAP_SECONDS)

    def __call__(self, settings: DatabaseConnectionSettings) -> AsyncContextManager[NativeMetricConnection]:
        return self._session(settings)

    @asynccontextmanager
    async def _session(self, settings: DatabaseConnectionSettings) -> AsyncIterator[NativeMetricConnection]:
        if settings.engine != "sqlserver":
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        if not valid_sqlserver_settings(settings):
            raise DatabaseSetupRequired("NOT_CONFIGURED")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.DEADLINE_SECONDS
        startup_deadline = loop.time() + min(self.START_SECONDS, self.DEADLINE_SECONDS)
        process = await self._starter.start(seconds=startup_deadline - loop.time())
        session = _SqlServerWorkerSession(process, self, deadline)
        try:
            await session.open(settings, ready_deadline=startup_deadline)
            yield session
        except BaseException as error:
            await session.release(graceful=isinstance(error, Exception), original=error)
            raise
        else:
            await session.release(graceful=True)

    async def _spawn(self) -> asyncio.subprocess.Process:
        environment = {name: os.environ[name] for name in WORKER_ENVIRONMENT if name in os.environ}
        try:
            return await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                "-c",
                WORKER_BOOTSTRAP,
                str(BACKEND_ROOT),
                self._worker,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                env=environment,
                **WORKER_FLAGS,
            )
        except NotImplementedError:
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED") from None


class _SqlServerWorkerSession:
    def __init__(
        self, process: asyncio.subprocess.Process, limits: SqlServerMetricTransport, deadline: float
    ):
        self._process, self._limits, self._deadline = process, limits, deadline
        self._open, self._broken = True, False
        self._used_queries: set[DatabaseQuery] = set()

    def _phase_deadline(self, seconds: float) -> float:
        return min(self._deadline, asyncio.get_running_loop().time() + seconds)

    async def open(self, settings: DatabaseConnectionSettings, *, ready_deadline: float) -> None:
        try:
            async with asyncio.timeout_at(min(self._deadline, ready_deadline)):
                ready = await _read_reply(self._process.stdout)
            if set(ready) != {"ready"} or ready["ready"] is not True:
                raise SqlServerReadFailed()
        except BaseException:
            self._broken = True
            raise
        # No credentials before the fixed worker's readiness announcement.
        reply = await self._exchange(
            {
                "op": "open",
                "host": settings.host,
                "port": settings.port,
                "database": settings.database,
                "user": settings.username,
                "password": settings.password.get_secret_value(),
                "connect_ms": math.ceil(self._limits.CONNECT_SECONDS * 1000),
            },
            self._limits.CONNECT_SECONDS,
        )
        if reply != {"ok": True}:
            self._broken = True
            raise SqlServerReadFailed()

    async def fetch(self, query: DatabaseQuery, *, max_rows: int, timeout: float) -> list[dict[str, object]]:
        if type(query) is not DatabaseQuery or query not in QUERY_COLUMNS:
            raise ValueError("Only fixed SQL Server metric query plans are permitted.")
        if type(max_rows) is not int or not 1 <= max_rows <= FETCH_ROWS:
            raise ValueError("SQL Server metric reads are limited to two rows.")
        if (
            type(timeout) not in (int, float)
            or not math.isfinite(timeout)
            or not 0 < timeout <= self._limits.READ_SECONDS
        ):
            raise ValueError("SQL Server metric reads require a bounded timeout.")
        if not self._open or self._broken:
            raise RuntimeError("The SQL Server metric worker is closed.")
        if query in self._used_queries:
            raise ValueError("Each fixed SQL Server metric plan is limited to one fetch per read.")
        self._used_queries.add(query)
        reply = await self._exchange(
            {"op": "fetch", "query": query.value, "timeout_ms": math.ceil(timeout * 1000)},
            timeout,
        )
        try:
            if set(reply) != {"ok", "columns", "rows"}:
                raise InvalidDatabaseResponse()
            return decoded_rows(query, reply["columns"], reply["rows"], max_rows)
        except InvalidDatabaseResponse:
            self._broken = True
            raise

    async def _exchange(self, message: dict[str, object], seconds: float) -> dict[str, object]:
        try:
            async with asyncio.timeout_at(self._phase_deadline(seconds)):
                self._process.stdin.write(encode_frame(message, MAX_REQUEST_BYTES))
                await self._process.stdin.drain()
                reply = await _read_reply(self._process.stdout)
            if reply.get("ok") is True:
                return reply
            if (
                set(reply) != {"ok", "error"}
                or reply["ok"] is not False
                or type(reply["error"]) is not str
                or reply["error"] not in REPORTED
            ):
                raise SqlServerReadFailed()
        except BaseException:
            self._broken = True
            raise
        code = reply["error"]
        if code == "driver":
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        if code == "timeout":
            raise TimeoutError()
        if code == "invalid":
            raise InvalidDatabaseResponse()
        raise SqlServerReadFailed()

    async def release(self, *, graceful: bool, original: BaseException | None = None) -> None:
        self._open = False
        failure: BaseException | None = None
        if graceful and not self._broken:
            try:
                reply = await self._exchange({"op": "close"}, self._limits.CLEANUP_SECONDS)
                if reply != {"ok": True}:
                    self._broken = True
                    raise SqlServerReadFailed()
            except BaseException as error:
                failure = error
                self._broken = True
        exited, cancelled = await self._reap(exit_wait=graceful and not self._broken)
        if not exited:
            if original is None and failure is None:
                failure = SqlServerCleanupUnconfirmed()
            else:
                cleanup_log.warning("%s Worker process %s.", UNCONFIRMED_EXIT, self._process.pid)
        if cancelled or isinstance(failure, asyncio.CancelledError):
            raise asyncio.CancelledError()
        if original is None and failure is not None:
            raise failure

    async def _reap(self, *, exit_wait: bool) -> tuple[bool, bool]:
        process = self._process
        with suppress(Exception):
            process.stdin.close()
        cancelled = False
        if exit_wait:
            remaining = max(0.0, self._deadline - asyncio.get_running_loop().time())
            cancelled = await _exit_within(
                process, min(remaining, self._limits.EXIT_SECONDS), hold_cancellation=False
            )
        if process.returncode is None:
            # Kill this owned child synchronously before any cancellation-sensitive await.
            with suppress(OSError):
                process.kill()
        cancelled = (
            await _exit_within(process, self._limits.REAP_SECONDS, hold_cancellation=True) or cancelled
        )
        return process.returncode is not None, cancelled


async def _exit_within(
    process: asyncio.subprocess.Process, seconds: float, *, hold_cancellation: bool
) -> bool:
    deadline = asyncio.get_running_loop().time() + seconds
    cancelled = False
    while process.returncode is None and asyncio.get_running_loop().time() < deadline:
        try:
            async with asyncio.timeout_at(deadline):
                await process.wait()
        except TimeoutError:
            break
        except asyncio.CancelledError:
            cancelled = True
            if not hold_cancellation:
                break
    return cancelled


async def _read_reply(stream: asyncio.StreamReader) -> dict[str, object]:
    try:
        (size,) = HEADER.unpack(await stream.readexactly(HEADER.size))
        if not 0 < size <= MAX_REPLY_BYTES:
            raise SqlServerReadFailed()
        return decode_message(await stream.readexactly(size))
    except (asyncio.IncompleteReadError, ValueError):
        raise SqlServerReadFailed() from None
