"""Per-read Oracle worker process for the fixed metric plans over python-oracledb Thin asyncio.

OracleMetricTransport starts one worker per read with ``python -I`` and exchanges
length-prefixed JSON frames over the worker's stdin/stdout pipes. Credentials arrive only in
the open request. Replies carry fixed status codes and tagged values, never native error text.

python-oracledb 26.0.0 answers a cancelled round trip by sending a break and awaiting an
untimed protocol reset. After connecting, this worker therefore never cancels a native call:
each round trip is bounded by the driver's call_timeout, and the parent kills the process when
its own deadline passes.
"""

import asyncio
import json
import math
import ssl
import struct
import sys
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import datetime
from decimal import Decimal
from typing import BinaryIO

from app.monitoring.hosts.database_queries import QUERY_SQL, DatabaseQuery
from app.monitoring.hosts.oracle_tls import valid_server_dn

HEADER = struct.Struct(">I")
MAX_REQUEST_BYTES = 65536
MAX_REPLY_BYTES = 16384
READ_ONLY_SQL = "SET TRANSACTION READ ONLY"
FETCH_ROWS = 2
MAX_COLUMNS = 24
MAX_CONNECT_MS = 10000
MAX_CALL_MS = 3000
QUERIES = {
    query.value: QUERY_SQL[query] for query in (DatabaseQuery.ORACLE_PREFLIGHT, DatabaseQuery.ORACLE_METRICS)
}

OracleConnector = Callable[..., Awaitable[object]]


class DriverUnavailable(Exception):
    """The optional python-oracledb package or its asyncio connect API is unavailable."""


class UnsupportedValue(Exception):
    """A native column or value is outside the exact integer, decimal and timestamp contract."""


def load_oracledb() -> OracleConnector:
    try:
        import oracledb
    except ImportError:
        raise DriverUnavailable() from None
    # connect_async is Thin-only; init_oracle_client()/thick mode is never used here.
    connect = getattr(oracledb, "connect_async", None)
    if connect is None:
        raise DriverUnavailable()
    return connect


def default_tls_context() -> ssl.SSLContext:
    """The platform trust store with TLS 1.2 as the floor, whatever the OpenSSL build defaults to."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def verified_tls(context: object) -> ssl.SSLContext:
    # Proves a fresh default trust context. 26.0.0 then sets check_hostname=False on it, so
    # server identity rests on the configured subject DN match (see oracle_tls); chain checks remain.
    if (
        not isinstance(context, ssl.SSLContext)
        or context.verify_mode != ssl.CERT_REQUIRED
        or not context.check_hostname
        or context.minimum_version not in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3)
    ):
        raise ValueError("Verified TLS is required.")
    return context


def read_frame(stream: BinaryIO, limit: int) -> dict | None:
    header = stream.read(HEADER.size)
    if not header:
        return None
    if len(header) != HEADER.size:
        raise ValueError("Truncated frame.")
    (size,) = HEADER.unpack(header)
    if not 0 < size <= limit:
        raise ValueError("Unbounded frame.")
    body = stream.read(size)
    if len(body) != size:
        raise ValueError("Truncated frame.")
    message = json.loads(body)
    if not isinstance(message, dict):
        raise ValueError("Malformed frame.")
    return message


def encode_frame(message: dict, limit: int) -> bytes:
    body = json.dumps(message, separators=(",", ":"), allow_nan=False).encode()
    if len(body) > limit:
        raise ValueError("Unbounded frame.")
    return HEADER.pack(len(body)) + body


def failure(code: str) -> dict[str, object]:
    return {"ok": False, "error": code}


def encode_value(value: object) -> dict[str, str] | None:
    if value is None:
        return None
    if type(value) is int:
        return {"int": str(value)}
    if isinstance(value, Decimal) and value.is_finite():
        return {"decimal": str(value)}
    if isinstance(value, datetime):
        return {"datetime": value.isoformat()}
    # Floats cannot retain NUMBER precision; text, bytes, LOBs and objects are outside the contract.
    raise UnsupportedValue()


def encoded_rows(description: object, rows: object) -> dict[str, object]:
    """Bound and encode a fetch; column names and row shape are validated again by the parent."""
    if not isinstance(description, list | tuple) or not isinstance(rows, list | tuple):
        return failure("invalid")
    if len(description) > MAX_COLUMNS or len(rows) > FETCH_ROWS:
        return failure("invalid")
    try:
        columns = [_column_name(column) for column in description]
        values = [_row(row) for row in rows]
    except UnsupportedValue:
        return failure("invalid")
    return {"ok": True, "columns": columns, "rows": values}


def _column_name(column: object) -> str:
    if isinstance(column, str | bytes):
        raise UnsupportedValue()
    try:
        name = column[0]
    except (LookupError, TypeError):
        raise UnsupportedValue() from None
    if type(name) is not str:
        raise UnsupportedValue()
    return name


def _row(row: object) -> list[dict[str, str] | None]:
    if not isinstance(row, tuple | list):
        raise UnsupportedValue()
    return [encode_value(value) for value in row]


def _milliseconds(value: object, ceiling: int) -> bool:
    return type(value) is int and 1 <= value <= ceiling


class OracleWorker:
    """Fixed open/fetch/close operations for one connection and read-only transaction."""

    def __init__(
        self,
        load_driver: Callable[[], OracleConnector],
        tls_context: Callable[[], object] = default_tls_context,
    ):
        self._load_driver, self._tls_context = load_driver, tls_context
        self._connection = None
        self._opened = self._ready = False
        self.finished = False

    async def handle(self, request: dict) -> dict[str, object]:
        operation = request.get("op")
        if operation == "open" and not self._opened:
            self._opened = True
            reply = await self._open(request)
            # Reads require the connection and its read-only transaction to have started.
            self._ready = reply == {"ok": True}
            return reply
        if operation == "fetch" and self._ready:
            return await self._fetch(request)
        if operation == "close":
            self.finished = True
            return await self._close(request)
        return failure("refused")

    async def _open(self, request: dict) -> dict[str, object]:
        host, port = request.get("host"), request.get("port")
        service, user, password = request.get("service_name"), request.get("user"), request.get("password")
        connect_ms, read_ms = request.get("connect_ms"), request.get("read_ms")
        server_dn = request.get("server_cert_dn")
        if not (
            all(type(value) is str and value for value in (host, service, user, password))
            and type(port) is int
            and 1 <= port <= 65535
            and _milliseconds(connect_ms, MAX_CONNECT_MS)
            and _milliseconds(read_ms, MAX_CALL_MS)
        ):
            return failure("refused")
        if not valid_server_dn(server_dn):
            return failure("tls")
        try:
            connect = self._load_driver()
        except DriverUnavailable:
            return failure("driver")
        try:
            # A fresh context per connection; the driver adjusts the one it receives.
            tls = verified_tls(self._tls_context())
        except ValueError:
            return failure("tls")
        try:
            # Cancelling connect is safe in 26.0.0: break/reset is skipped while connecting and
            # any connect failure disconnects. Async Thin does not apply tcp_connect_timeout itself.
            async with asyncio.timeout(connect_ms / 1000):
                self._connection = await connect(
                    user=user,
                    password=password,
                    host=host,
                    port=port,
                    service_name=service,
                    protocol="tcps",
                    ssl_context=tls,
                    ssl_server_dn_match=True,
                    ssl_server_cert_dn=server_dn,
                    tcp_connect_timeout=connect_ms / 1000,
                    retry_count=0,
                )
        except TimeoutError:
            return failure("timeout")
        except Exception:
            return failure("failed")
        return await self._statement(READ_ONLY_SQL, read_ms, fetch=False)

    async def _fetch(self, request: dict) -> dict[str, object]:
        query, call_ms = request.get("query"), request.get("timeout_ms")
        if type(query) is not str or query not in QUERIES or not _milliseconds(call_ms, MAX_CALL_MS):
            return failure("refused")
        return await self._statement(QUERIES[query], call_ms, fetch=True)

    async def _statement(self, sql: str, call_ms: int, *, fetch: bool) -> dict[str, object]:
        deadline = time.monotonic() + call_ms / 1000
        try:
            cursor = self._connection.cursor()
        except Exception:
            return failure("failed")
        try:
            cursor.arraysize = cursor.prefetchrows = FETCH_ROWS
            self._limit(deadline)
            # Exact NUMBER values for this statement only; global driver defaults stay untouched.
            await cursor.execute(sql, fetch_decimals=True)
            if not fetch:
                return {"ok": True}
            self._limit(deadline)
            rows = await cursor.fetchmany(FETCH_ROWS)
            description = cursor.description
        except Exception:
            return failure("timeout" if time.monotonic() >= deadline else "failed")
        finally:
            with suppress(Exception):
                cursor.close()
        return encoded_rows(description, rows)

    def _limit(self, deadline: float) -> None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError()
        # The driver bounds each round trip; 0 would disable the limit.
        self._connection.call_timeout = max(1, math.ceil(remaining * 1000))

    async def _close(self, request: dict) -> dict[str, object]:
        cleanup_ms = request.get("cleanup_ms")
        if not _milliseconds(cleanup_ms, MAX_CALL_MS):
            cleanup_ms = MAX_CALL_MS
        connection, self._connection, self._ready = self._connection, None, False
        if connection is None:
            return {"ok": True}
        failed = False
        # close() still disconnects in its own finally when the logoff round trip fails.
        for step in (connection.rollback, connection.close):
            with suppress(Exception):
                connection.call_timeout = cleanup_ms
            try:
                await step()
            except Exception:
                failed = True
        return failure("failed") if failed else {"ok": True}


def serve(stdin: BinaryIO, stdout: BinaryIO, worker: OracleWorker) -> None:
    stdout.write(encode_frame({"ready": True}, MAX_REPLY_BYTES))
    stdout.flush()
    # One loop for the whole read; requests are read synchronously between native operations.
    with asyncio.Runner() as runner:
        while not worker.finished:
            try:
                request = read_frame(stdin, MAX_REQUEST_BYTES)
            except ValueError:
                return
            if request is None:
                return
            reply = runner.run(worker.handle(request))
            try:
                frame = encode_frame(reply, MAX_REPLY_BYTES)
            except ValueError:
                frame = encode_frame(failure("invalid"), MAX_REPLY_BYTES)
            stdout.write(frame)
            stdout.flush()


def main() -> None:
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    # Stray output can never corrupt the reply stream; the parent discards stderr.
    sys.stdout = sys.stderr
    serve(stdin, stdout, OracleWorker(load_oracledb))
