"""Per-read Oracle process boundary for the fixed metric plans.

python-oracledb 26.0.0 Thin asyncio answers a cancelled round trip by sending a break and
awaiting an untimed protocol reset, so an in-process deadline cannot bound cleanup. Each read
therefore runs in its own ``python -I`` worker (app.monitoring.hosts.oracle_worker). This supervisor
sends credentials only over that worker's stdin pipe, bounds every frame and phase, asks the
worker to roll back and close after completion or a reported error, and kills and reaps only
the worker it started on a deadline, cancellation or malformed reply.

Composition supplies it as ``NativeMetricAdapter("oracle", OracleMetricTransport())``.
"""

import asyncio
import json
import logging
import math
import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import AsyncContextManager

from app.monitoring.hosts.database_driver import DatabaseSetupRequired, NativeMetricConnection
from app.monitoring.hosts.database_models import DatabaseConnectionSettings
from app.monitoring.hosts.database_projection import InvalidDatabaseResponse
from app.monitoring.hosts.database_queries import DatabaseQuery
from app.monitoring.hosts.oracle_tls import valid_server_dn
from app.monitoring.hosts.oracle_worker import (
    FETCH_ROWS,
    HEADER,
    MAX_COLUMNS,
    MAX_REPLY_BYTES,
    MAX_REQUEST_BYTES,
    encode_frame,
)
from app.monitoring.native_worker_spawn import NativeWorkerStarter

ORACLE_QUERIES = frozenset({DatabaseQuery.ORACLE_PREFLIGHT, DatabaseQuery.ORACLE_METRICS})
BACKEND_ROOT = Path(__file__).resolve().parents[3]
WORKER_ENTRY = "app.monitoring.hosts.oracle_worker:main"
# Production uses the fixed worker; tests may name a synthetic-driver entry in the tests package.
WORKER_ENTRIES = re.compile(r"(app\.monitoring\.hosts\.oracle_worker|tests\.[a-z0-9_]+):[a-z_][a-z0-9_]*")
# Fixed child code: no caller command, SQL, DSN or option reaches the interpreter.
WORKER_BOOTSTRAP = (
    "import importlib, sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "module, _, function = sys.argv[2].partition(':')\n"
    "getattr(importlib.import_module(module), function)()\n"
)
# Only what Python, sockets and TLS need; Console, cloud and assistant credentials stay behind.
WORKER_ENVIRONMENT = (
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "PATH",
    "TEMP",
    "TMP",
    "LANG",
    "LC_ALL",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
)
WORKER_FLAGS = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
REPORTED = frozenset({"driver", "tls", "timeout", "invalid", "failed", "refused"})
# The fixed plan selects SYSTIMESTAMP AT TIME ZONE 'UTC'; Thin returns it without tzinfo.
UTC_COLUMNS = frozenset({(DatabaseQuery.ORACLE_METRICS, "sampled_at")})
COLUMN_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,127}")
INTEGER_TEXT = re.compile(r"-?[0-9]{1,130}")
DECIMAL_TEXT = re.compile(r"-?[0-9]{1,130}(\.[0-9]{1,130})?(E[+-]?[0-9]{1,4})?")
# Unquoted users and plain service names; proxy-user brackets and descriptor syntax are excluded.
ORACLE_USER = re.compile(r"[A-Za-z][A-Za-z0-9_$#]{0,127}")
SERVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.$#-]{0,127}")
UNCONFIRMED_EXIT = "The Oracle metric worker exit could not be confirmed."
cleanup_log = logging.getLogger("enterprise_console.database")


def valid_oracle_identifiers(username: str, service_name: str) -> bool:
    """Only unquoted users and plain service names are supported by the fixed worker."""
    return bool(ORACLE_USER.fullmatch(username) and SERVICE_NAME.fullmatch(service_name))


class OracleReadFailed(Exception):
    """The worker reported a native failure or broke its bounded reply contract."""

    def __init__(self):
        super().__init__("The Oracle metric worker could not complete the read.")


class OracleCleanupUnconfirmed(Exception):
    """The supervisor could not confirm that the worker it started has exited."""

    def __init__(self):
        super().__init__(UNCONFIRMED_EXIT)


class OracleMetricTransport:
    """NativeConnectionFactory that confines each Oracle read to one killable worker process.

    The worker connects with verified TCPS, starts SET TRANSACTION READ ONLY and runs only the
    fixed ORACLE_PREFLIGHT/ORACLE_METRICS plans. Killing the worker closes its socket; the
    database reclaims the session and rolls back on its own schedule, not instantly.
    """

    START_SECONDS = 5.0
    CONNECT_SECONDS = 3.0
    READ_SECONDS = 3.0
    CLEANUP_SECONDS = 1.0
    GRACE_SECONDS = 1.0
    REAP_SECONDS = 2.0

    def __init__(self, *, worker: str = WORKER_ENTRY):
        if not WORKER_ENTRIES.fullmatch(worker):
            raise ValueError("A fixed Oracle worker entry is required.")
        self._worker = worker
        self._starter = NativeWorkerStarter(self._spawn, reap_seconds=self.REAP_SECONDS)

    def __call__(self, settings: DatabaseConnectionSettings) -> AsyncContextManager[NativeMetricConnection]:
        return self._session(settings)

    @asynccontextmanager
    async def _session(self, settings: DatabaseConnectionSettings) -> AsyncIterator[NativeMetricConnection]:
        if settings.engine != "oracle":
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        if not valid_oracle_identifiers(settings.username, settings.database):
            raise DatabaseSetupRequired("NOT_CONFIGURED")
        # Without an expected subject DN the native host check is weaker than stdlib verification.
        if not valid_server_dn(settings.oracle_server_cert_dn):
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        # Caller cancellation must not await asyncio's untimed Windows creation cleanup.
        loop = asyncio.get_running_loop()
        startup_deadline = loop.time() + self.START_SECONDS
        process = await self._starter.start(seconds=startup_deadline - loop.time())
        session = _OracleWorkerSession(process, self)
        try:
            await session.open(settings, ready_timeout=max(0.0, startup_deadline - loop.time()))
            yield session
        except BaseException as error:
            # Reported errors leave the worker able to roll back and close; anything else is killed.
            # Release keeps this error unless a new cancellation arrives during cleanup.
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
            # For example, a Windows selector event loop cannot supervise child processes.
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED") from None


class _OracleWorkerSession:
    """The NativeMetricConnection for one worker: fixed query IDs, two-row reads, bounded IPC."""

    def __init__(self, process: asyncio.subprocess.Process, limits: OracleMetricTransport):
        self._process, self._limits = process, limits
        self._open = True
        self._broken = False

    async def open(self, settings: DatabaseConnectionSettings, *, ready_timeout: float | None = None) -> None:
        limits = self._limits
        # No credential is written before the isolated interpreter proves it is serving.
        ready = await self._receive(limits.START_SECONDS if ready_timeout is None else ready_timeout)
        if set(ready) != {"ready"} or ready["ready"] is not True:
            self._broken = True
            raise OracleReadFailed()
        await self._exchange(
            {
                "op": "open",
                "host": settings.host,
                "port": settings.port,
                "service_name": settings.database,
                "user": settings.username,
                "password": settings.password.get_secret_value(),
                "server_cert_dn": settings.oracle_server_cert_dn,
                "connect_ms": math.ceil(limits.CONNECT_SECONDS * 1000),
                "read_ms": math.ceil(limits.READ_SECONDS * 1000),
            },
            limits.CONNECT_SECONDS + limits.READ_SECONDS + limits.GRACE_SECONDS,
        )

    async def fetch(self, query: DatabaseQuery, *, max_rows: int, timeout: float) -> list[dict[str, object]]:
        if type(query) is not DatabaseQuery or query not in ORACLE_QUERIES:
            raise ValueError("Only fixed Oracle metric query plans are permitted.")
        if type(max_rows) is not int or not 1 <= max_rows <= FETCH_ROWS:
            raise ValueError("Oracle metric reads are limited to two rows.")
        if type(timeout) not in (int, float) or not 0 < timeout <= self._limits.READ_SECONDS:
            raise ValueError("Oracle metric reads require a bounded timeout.")
        if not self._open or self._broken:
            raise RuntimeError("The Oracle metric worker is closed.")
        reply = await self._exchange(
            {"op": "fetch", "query": query.value, "timeout_ms": math.ceil(timeout * 1000)},
            timeout + self._limits.GRACE_SECONDS,
        )
        if set(reply) != {"ok", "columns", "rows"}:
            self._broken = True
            raise OracleReadFailed()
        return decoded_rows(query, reply["columns"], reply["rows"], max_rows)

    async def release(self, *, graceful: bool, original: BaseException | None = None) -> None:
        """End the worker. Without an original error, a failed close or unconfirmed exit raises.

        A cancellation arriving here is re-raised after the worker is killed and reaped; with an
        original error, cleanup failures are logged as a fixed message and never replace it.
        """
        self._open = False
        limits = self._limits
        failure: BaseException | None = None
        if graceful and not self._broken:
            try:
                await self._exchange(
                    {"op": "close", "cleanup_ms": math.ceil(limits.CLEANUP_SECONDS * 1000)},
                    2 * limits.CLEANUP_SECONDS + limits.GRACE_SECONDS,
                )
            except BaseException as error:
                # Every close failure, including cancellation, marks the session broken: kill below.
                failure = error
        exited, cancelled = await self._reap(exit_wait=graceful and not self._broken)
        if not exited:
            if original is None and failure is None:
                failure = OracleCleanupUnconfirmed()
            else:
                cleanup_log.warning("%s Worker process %s.", UNCONFIRMED_EXIT, self._process.pid)
        if cancelled or isinstance(failure, asyncio.CancelledError):
            raise asyncio.CancelledError()
        if original is None and failure is not None:
            raise failure

    async def _exchange(self, message: dict[str, object], seconds: float) -> dict[str, object]:
        try:
            async with asyncio.timeout(seconds):
                self._process.stdin.write(encode_frame(message, MAX_REQUEST_BYTES))
                await self._process.stdin.drain()
                reply = await _read_reply(self._process.stdout)
            code = _reported_code(reply)
        except BaseException:
            # Deadlines, cancellation, pipe failures and malformed frames leave no trusted state.
            self._broken = True
            raise
        if code in ("driver", "tls"):
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        if code == "timeout":
            raise TimeoutError()
        if code == "invalid":
            raise InvalidDatabaseResponse()
        if code is not None:
            raise OracleReadFailed()
        return reply

    async def _receive(self, seconds: float) -> dict[str, object]:
        try:
            async with asyncio.timeout(seconds):
                return await _read_reply(self._process.stdout)
        except BaseException:
            self._broken = True
            raise

    async def _reap(self, *, exit_wait: bool) -> tuple[bool, bool]:
        """Return whether the worker exit was confirmed and whether cancellation arrived.

        Killing is synchronous and precedes any wait that cancellation could interrupt. A
        cancellation during the graceful exit wait ends that wait at once; cancellations after
        the kill are held only until the bounded reap finishes, then reported to the caller.
        """
        process, seconds = self._process, self._limits.REAP_SECONDS
        with suppress(Exception):
            process.stdin.close()
        cancelled = False
        if exit_wait:
            cancelled = await _exit_within(process, seconds, hold_cancellation=False)
        if process.returncode is None:
            # Only the process this session started; a native reset cannot outlive it. A failed
            # kill is not hidden: an unconfirmed exit is reported by the caller.
            with suppress(OSError):
                process.kill()
        cancelled = await _exit_within(process, seconds, hold_cancellation=True) or cancelled
        return process.returncode is not None, cancelled


async def _exit_within(
    process: asyncio.subprocess.Process, seconds: float, *, hold_cancellation: bool
) -> bool:
    """Wait at most `seconds` for exit in this task, with no helper task; report cancellation."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    cancelled = False
    while process.returncode is None and loop.time() < deadline:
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
            raise OracleReadFailed()
        message = json.loads(await stream.readexactly(size), parse_float=_rejected, parse_constant=_rejected)
    except (asyncio.IncompleteReadError, ValueError, RecursionError):
        raise OracleReadFailed() from None
    if not isinstance(message, dict):
        raise OracleReadFailed()
    return message


def _rejected(_: str) -> object:
    raise ValueError("Worker replies carry no JSON floats.")


def _reported_code(reply: dict[str, object]) -> str | None:
    if reply.get("ok") is True:
        return None
    if set(reply) == {"ok", "error"} and reply["ok"] is False and reply["error"] in REPORTED:
        return reply["error"]
    raise OracleReadFailed()


def decoded_rows(
    query: DatabaseQuery, columns: object, rows: object, max_rows: int
) -> list[dict[str, object]]:
    """Validate a worker fetch and map it to lower-case safe scalar rows."""
    names = _column_names(columns)
    # Excess rows are malformed, never truncated into an apparently valid scalar result.
    if not isinstance(rows, list) or len(rows) > max_rows:
        raise InvalidDatabaseResponse()
    mapped = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(names):
            raise InvalidDatabaseResponse()
        mapped.append({name: _value(query, name, value) for name, value in zip(names, row, strict=True)})
    return mapped


def _column_names(columns: object) -> list[str]:
    if not isinstance(columns, list) or not 1 <= len(columns) <= MAX_COLUMNS:
        raise InvalidDatabaseResponse()
    names = []
    for name in columns:
        if type(name) is not str or not COLUMN_NAME.fullmatch(name):
            raise InvalidDatabaseResponse()
        names.append(name.lower())
    if len(set(names)) != len(names):
        raise InvalidDatabaseResponse()
    return names


def _value(query: DatabaseQuery, name: str, encoded: object) -> object:
    if encoded is None:
        return None
    if not isinstance(encoded, dict) or len(encoded) != 1:
        raise InvalidDatabaseResponse()
    ((kind, text),) = encoded.items()
    if type(text) is not str or len(text) > 300:
        raise InvalidDatabaseResponse()
    if kind == "int" and INTEGER_TEXT.fullmatch(text):
        return int(text)
    if kind == "decimal" and DECIMAL_TEXT.fullmatch(text):
        return Decimal(text)
    if kind == "datetime":
        try:
            value = datetime.fromisoformat(text)
        except ValueError:
            raise InvalidDatabaseResponse() from None
        if value.tzinfo is None and (query, name) in UTC_COLUMNS:
            return value.replace(tzinfo=UTC)
        return value
    raise InvalidDatabaseResponse()
