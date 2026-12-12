"""Synchronous pyodbc work confined to one supervised SQL Server metric process."""

import math
import sys
from collections.abc import Callable
from contextlib import suppress
from typing import BinaryIO

from app.monitoring.hosts.database_projection import InvalidDatabaseResponse
from app.monitoring.hosts.database_queries import QUERY_SQL, DatabaseQuery
from app.monitoring.hosts.sqlserver_options import (
    ODBC_DRIVER,
    PYODBC_VERSION,
    connection_string,
    valid_configuration,
)
from app.monitoring.hosts.sqlserver_protocol import (
    FETCH_ROWS,
    MAX_CALL_MS,
    MAX_COLUMNS,
    MAX_REPLY_BYTES,
    MAX_REQUEST_BYTES,
    column_names,
    datetimeoffset_utc,
    encode_frame,
    encoded_rows,
    failure,
    read_frame,
)

QUERIES = {
    query.value: query for query in (DatabaseQuery.SQLSERVER_PREFLIGHT, DatabaseQuery.SQLSERVER_METRICS)
}
OPEN_FIELDS = frozenset({"op", "host", "port", "database", "user", "password", "connect_ms"})


class DriverUnavailable(Exception):
    """The pinned optional Python package or fixed installed ODBC18 driver is unavailable."""


def load_pyodbc() -> object:
    try:
        import pyodbc
    except (ImportError, OSError):
        raise DriverUnavailable() from None
    if (
        getattr(pyodbc, "version", None) != PYODBC_VERSION
        or not callable(getattr(pyodbc, "connect", None))
        or not callable(getattr(pyodbc, "drivers", None))
    ):
        raise DriverUnavailable()
    return pyodbc


def _milliseconds(value: object) -> bool:
    return type(value) is int and 1 <= value <= MAX_CALL_MS


def native_failure(error: Exception) -> dict[str, object]:
    # Inspect only the separate five-character SQLSTATE, never native message text or SQL.
    state = error.args[0] if error.args and type(error.args[0]) is str else None
    if state in ("HYT00", "HYT01"):
        return failure("timeout")
    if state in ("IM002", "IM003", "IM004", "IM005", "IM006"):
        return failure("driver")
    if state in ("01004", "22001", "22003", "HY106"):
        return failure("invalid")
    return failure("failed")


class SqlServerWorker:
    """Only open/fixed fetch/rollback/close; native calls have no in-process cancellation."""

    def __init__(self, load_driver: Callable[[], object] = load_pyodbc):
        self._load_driver = load_driver
        self._connection = None
        self._opened = self._ready = False
        self._used_queries: set[str] = set()
        self.finished = False

    def handle(self, request: dict[str, object]) -> dict[str, object]:
        operation = request.get("op")
        if operation == "open" and not self._opened:
            self._opened = True
            reply = self._open(request)
            self._ready = reply == {"ok": True}
            return reply
        if operation == "fetch" and self._ready:
            return self._fetch(request)
        if operation == "close" and set(request) == {"op"}:
            self.finished = True
            return self._close()
        return failure("refused")

    def _open(self, request: dict[str, object]) -> dict[str, object]:
        host, port, database = request.get("host"), request.get("port"), request.get("database")
        user, password, connect_ms = request.get("user"), request.get("password"), request.get("connect_ms")
        if (
            set(request) != OPEN_FIELDS
            or not valid_configuration(host, port, database, user, password)
            or not _milliseconds(connect_ms)
        ):
            return failure("refused")
        try:
            driver = self._load_driver()
            # drivers() allocates the ODBC environment too, so pooling must be disabled first.
            driver.pooling = False
            installed = driver.drivers()
            if not isinstance(installed, list | tuple) or ODBC_DRIVER not in installed:
                return failure("driver")
        except DriverUnavailable:
            return failure("driver")
        except Exception:
            return failure("driver")
        try:
            self._connection = driver.connect(
                connection_string(host, port, database, user, password),
                autocommit=False,
                readonly=True,
                timeout=math.ceil(connect_ms / 1000),
            )
            # SQL_ATTR_ACCESS_MODE is a hint, not a write prohibition; only fixed SELECTs follow.
            self._connection.add_output_converter(-155, datetimeoffset_utc)
        except Exception as error:
            return native_failure(error)
        return {"ok": True}

    def _fetch(self, request: dict[str, object]) -> dict[str, object]:
        query_id, call_ms = request.get("query"), request.get("timeout_ms")
        if (
            set(request) != {"op", "query", "timeout_ms"}
            or type(query_id) is not str
            or query_id not in QUERIES
            or query_id in self._used_queries
            or not _milliseconds(call_ms)
        ):
            return failure("refused")
        self._used_queries.add(query_id)
        query = QUERIES[query_id]
        cursor = None
        try:
            # pyodbc applies this timeout to each newly created cursor's SQL_ATTR_QUERY_TIMEOUT.
            self._connection.timeout = math.ceil(call_ms / 1000)
            cursor = self._connection.cursor()
            cursor.arraysize = FETCH_ROWS
            cursor.execute(QUERY_SQL[query])
            description = cursor.description
            if not isinstance(description, list | tuple) or not 1 <= len(description) <= MAX_COLUMNS:
                raise InvalidDatabaseResponse()
            columns = []
            for column in description:
                if not isinstance(column, list | tuple) or not column:
                    raise InvalidDatabaseResponse()
                columns.append(column[0])
            names = column_names(query, columns)
            rows = cursor.fetchmany(FETCH_ROWS)
            if not isinstance(rows, list | tuple) or len(rows) > FETCH_ROWS:
                raise InvalidDatabaseResponse()
            bounded_rows = []
            for row in rows:
                # pyodbc.Row is indexable, but is not a tuple or registered ABC Sequence.
                if isinstance(row, str | bytes | dict) or len(row) != len(names):
                    raise InvalidDatabaseResponse()
                bounded_rows.append(tuple(row[index] for index in range(len(names))))
            # Two rows already fail the adapter's scalar contract; they are never truncated to one.
            reply = encoded_rows(query, names, bounded_rows)
            if cursor.nextset():
                raise InvalidDatabaseResponse()
            return reply
        except (InvalidDatabaseResponse, TypeError, ValueError):
            return failure("invalid")
        except Exception as error:
            return native_failure(error)
        finally:
            if cursor is not None:
                with suppress(Exception):
                    cursor.close()

    def _close(self) -> dict[str, object]:
        connection, self._connection, self._ready = self._connection, None, False
        if connection is None:
            return {"ok": True}
        failed = False
        for step in (connection.rollback, connection.close):
            try:
                step()
            except Exception:
                failed = True
        return failure("failed") if failed else {"ok": True}


def serve(stdin: BinaryIO, stdout: BinaryIO, worker: SqlServerWorker) -> None:
    stdout.write(encode_frame({"ready": True}, MAX_REPLY_BYTES))
    stdout.flush()
    while not worker.finished:
        try:
            request = read_frame(stdin, MAX_REQUEST_BYTES)
        except ValueError:
            return
        if request is None:
            return
        reply = worker.handle(request)
        # Drop the open request's credential references between native operations.
        request.clear()
        try:
            frame = encode_frame(reply, MAX_REPLY_BYTES)
        except ValueError:
            frame = encode_frame(failure("invalid"), MAX_REPLY_BYTES)
        stdout.write(frame)
        stdout.flush()


def main() -> None:
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    # Native Python output is discarded with stderr, leaving stdout for framed replies only.
    sys.stdout = sys.stderr
    serve(stdin, stdout, SqlServerWorker())
