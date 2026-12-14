"""Fixed SQL Server worker operations using a synthetic pyodbc seam, with no network."""

import io
import os
import sys
import threading
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.monitoring.hosts.database_projection import InvalidDatabaseResponse
from app.monitoring.hosts.database_queries import QUERY_SQL, DatabaseQuery
from app.monitoring.hosts.sqlserver_options import (
    ODBC_DRIVER,
    connection_string,
    valid_configuration,
    valid_host,
)
from app.monitoring.hosts.sqlserver_protocol import (
    HEADER,
    MAX_REPLY_BYTES,
    MAX_REQUEST_BYTES,
    QUERY_COLUMNS,
    TIMESTAMPOFFSET,
    datetimeoffset_utc,
    decode_message,
    decoded_rows,
    encode_frame,
    encoded_rows,
    read_frame,
)
from app.monitoring.hosts.sqlserver_worker import DriverUnavailable, SqlServerWorker, load_pyodbc, serve

SENTINEL = "PRIVATE_SQLSERVER_PASSWORD_HOST_SQL_SENTINEL"
AT = datetime(2026, 10, 9, 12, 34, 56, 123456, tzinfo=UTC)
MAX_COUNTER = 2**63 - 1
PREFLIGHT = QUERY_SQL[DatabaseQuery.SQLSERVER_PREFLIGHT]
METRICS = QUERY_SQL[DatabaseQuery.SQLSERVER_METRICS]
VALUES = (MAX_COUNTER, 2, MAX_COUNTER - 2, 0, 0, 0, 1, 0, Decimal("9007199254740993"), AT)


def parse_odbc(text):
    """Independent MS-ODBCSTR brace parser: escaped braces stay inside a value."""
    values = {}
    while text:
        key, _, text = text.partition("=")
        assert text.startswith("{") and key not in values
        text, value = text[1:], ""
        while text:
            if text.startswith("}}"):
                value, text = value + "}", text[2:]
            elif text.startswith("}"):
                text = text[1:]
                break
            else:
                value, text = value + text[0], text[1:]
        assert text.startswith(";")
        text = text[1:]
        values[key] = value
    return values


class SyntheticRow:
    """pyodbc.Row is indexable without being a tuple or registered ABC Sequence."""

    def __init__(self, values):
        self.values = values

    def __len__(self):
        return len(self.values)

    def __getitem__(self, index):
        return self.values[index]


class SyntheticDriver:
    def __init__(self, installed=True):
        self.pooling = True
        self.installed = installed
        self.contacts, self.events = [], []
        self.behavior = ""
        self.connection = None

    def drivers(self):
        assert self.pooling is False
        self.events.append("drivers")
        return [ODBC_DRIVER] if self.installed else ["ODBC Driver 17 for SQL Server"]

    def connect(self, connection, **options):
        assert self.pooling is False
        fields = parse_odbc(connection)
        self.contacts.append((fields, options))
        self.behavior = fields["UID"]
        self.step("CONNECT")
        if self.behavior == "SYNTH_ENV":
            assert "CONSOLE_PASSWORD" not in os.environ and "ANTHROPIC_API_KEY" not in os.environ
            assert SENTINEL not in repr(sys.argv)
        self.connection = SyntheticConnection(self)
        return self.connection

    def step(self, action):
        self.events.append(action)
        if self.behavior == f"SYNTH_HANG_{action}":
            threading.Event().wait()
        if self.behavior == f"SYNTH_FAIL_{action}":
            raise RuntimeError("08001", SENTINEL)
        if self.behavior == f"SYNTH_TIMEOUT_{action}":
            raise RuntimeError("HYT00", SENTINEL)
        if self.behavior == f"SYNTH_TRUNCATE_{action}":
            raise RuntimeError("01004", SENTINEL)
        if self.behavior == f"SYNTH_GARBAGE_{action}":
            os.write(1, b"\xff\xff\xff\xff")
            threading.Event().wait()
        if self.behavior == f"SYNTH_EXIT_{action}":
            os._exit(3)


class SyntheticConnection:
    def __init__(self, driver):
        self.driver, self.timeout, self.converter = driver, 0, None

    def add_output_converter(self, kind, converter):
        assert kind == -155
        self.converter = converter
        self.driver.step("CONVERTER")

    def cursor(self):
        self.driver.step("CURSOR")
        self.driver.events.append(("query_timeout", self.timeout))
        return SyntheticCursor(self)

    def rollback(self):
        self.driver.step("ROLLBACK")

    def close(self):
        self.driver.step("CLOSE")


class SyntheticCursor:
    def __init__(self, connection):
        self.connection, self.arraysize, self.description, self.rows = connection, 100, None, []

    def execute(self, sql):
        driver = self.connection.driver
        assert sql in (PREFLIGHT, METRICS)
        query = DatabaseQuery.SQLSERVER_PREFLIGHT if sql == PREFLIGHT else DatabaseQuery.SQLSERVER_METRICS
        driver.step("PREFLIGHT" if sql == PREFLIGHT else "METRICS")
        self.description = [(name, int, None, None, None, None, True) for name in QUERY_COLUMNS[query]]
        if sql == PREFLIGHT:
            version = {"SYNTH_VERSION_14": 14, "SYNTH_VERSION_16": 16, "SYNTH_VERSION_17": 17}.get(
                driver.behavior, 15
            )
            self.rows = [(version, 0 if driver.behavior == "SYNTH_DENIED" else 1)]
        else:
            native_time = TIMESTAMPOFFSET.pack(2026, 10, 9, 12, 34, 56, 123456000, 0, 0)
            values = (*VALUES[:-1], self.connection.converter(native_time))
            if driver.behavior == "SYNTH_NULL":
                values = (*values[:8], None, values[-1])
            if driver.behavior == "SYNTH_FLOAT":
                values = (1.0, *values[1:])
            if driver.behavior == "SYNTH_DUPLICATE":
                self.description[-1] = self.description[0]
            self.rows = [values] * (3 if driver.behavior == "SYNTH_TOO_MANY" else 1)

    def fetchmany(self, size):
        assert size == self.arraysize == 2
        self.connection.driver.step("FETCH")
        return [SyntheticRow(row) for row in self.rows[:size]]

    def nextset(self):
        self.connection.driver.step("NEXTSET")
        return self.connection.driver.behavior == "SYNTH_NEXTSET"

    def close(self):
        self.connection.driver.step("CURSOR_CLOSE")


def open_request(user="metrics_reader", **changes):
    return {
        "op": "open",
        "host": "sql.example",
        "port": 1433,
        "database": "metrics",
        "user": user,
        "password": SENTINEL,
        "connect_ms": 3000,
        **changes,
    }


def fetch_request(query=DatabaseQuery.SQLSERVER_METRICS, **changes):
    return {
        "op": "fetch",
        "query": query.value if isinstance(query, DatabaseQuery) else query,
        "timeout_ms": 3000,
        **changes,
    }


def _serve_child(worker):
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr
    serve(stdin, stdout, worker)


def synthetic_main():
    _serve_child(SqlServerWorker(lambda: SyntheticDriver()))


def missing_driver_main():
    _serve_child(SqlServerWorker(lambda: SyntheticDriver(installed=False)))


def lingering_main():
    _serve_child(SqlServerWorker(lambda: SyntheticDriver()))
    threading.Event().wait()


def startup_hang_main():
    threading.Event().wait()


def invalid_ready_main():
    sys.stdout.buffer.write(encode_frame({"ready": 1}, MAX_REPLY_BYTES))
    sys.stdout.buffer.flush()
    threading.Event().wait()


def test_worker_uses_fixed_sql_auth_verified_tls_hints_pooling_and_exact_rows():
    driver, worker = SyntheticDriver(), None
    worker = SqlServerWorker(lambda: driver)
    assert worker.handle(open_request()) == {"ok": True}
    preflight = worker.handle(fetch_request(DatabaseQuery.SQLSERVER_PREFLIGHT))
    metrics = worker.handle(fetch_request())
    assert preflight["rows"] == [[{"int": "15"}, {"int": "1"}]]
    assert metrics["rows"][0][0] == {"int": str(MAX_COUNTER)}
    assert metrics["rows"][0][-2] == {"decimal": "9007199254740993"}
    assert metrics["rows"][0][-1] == {"datetime": AT.isoformat()}
    fields, options = driver.contacts[0]
    assert fields == {
        "Driver": ODBC_DRIVER,
        "Server": "tcp:sql.example,1433",
        "Database": "metrics",
        "UID": "metrics_reader",
        "PWD": SENTINEL,
        "Authentication": "SqlPassword",
        "Encrypt": "yes",
        "TrustServerCertificate": "no",
        "HostnameInCertificate": "sql.example",
        "Trusted_Connection": "no",
        "ConnectRetryCount": "0",
        "APP": "enterprise-console-database-metrics",
    }
    assert options == {"autocommit": False, "readonly": True, "timeout": 3}
    assert driver.events[0] == "drivers"
    assert driver.events.count(("query_timeout", 3)) == 2
    assert worker.handle({"op": "close"}) == {"ok": True}
    assert driver.events[-2:] == ["ROLLBACK", "CLOSE"]
    assert SENTINEL not in repr((preflight, metrics))


@pytest.mark.parametrize("value", ["abc;}def", "};;TrustServerCertificate=yes;{", " x y ", "'\"[]{}()=;é"])
def test_braced_credentials_preserve_values_and_cannot_add_odbc_options(value):
    fields = parse_odbc(connection_string("sql.example", 1433, "db;}Encrypt=no", "user;}UID=evil", value))
    assert fields["Database"] == "db;}Encrypt=no" and fields["UID"] == "user;}UID=evil"
    assert fields["PWD"] == value and fields["Encrypt"] == "yes"
    assert fields["TrustServerCertificate"] == "no" and len(fields) == 12


@pytest.mark.parametrize("host", ["sql.example", "SQL-01", "127.0.0.1"])
def test_plain_host_forms_are_unambiguous(host):
    assert valid_host(host)
    fields = parse_odbc(connection_string(host, 1433, "db", "user", "secret"))
    assert fields["HostnameInCertificate"] == host
    assert fields["Server"] == f"tcp:{host},1433"


@pytest.mark.parametrize(
    "changes",
    [
        {"host": "tcp:sql.example"},
        {"host": "sql.example,1433"},
        {"host": "sql\\instance"},
        {"host": "sql.example;Encrypt=no"},
        {"host": "."},
        {"host": "sql..example"},
        {"host": "sql.example."},
        {"host": "sql_bad.example"},
        {"host": "fe80::1%3"},
        {"host": "2001:db8::1"},
        {"port": True},
        {"port": 0},
        {"port": 65536},
        {"database": " db"},
        {"user": "user\x00"},
        {"password": "secret\x00"},
        {"password": "x" * 4097},
        {"driver": "evil"},
        {"sql": "SELECT 1"},
        {"connect_ms": 0},
        {"connect_ms": True},
        {"connect_ms": 3001},
    ],
)
def test_invalid_open_is_refused_before_driver_load_or_native_contact(changes):
    loads = []
    worker = SqlServerWorker(lambda: loads.append(1) or SyntheticDriver())
    assert worker.handle(open_request(**changes)) == {"ok": False, "error": "refused"}
    assert not loads


def test_foreign_queries_sql_extra_fields_and_invalid_bounds_never_execute():
    driver, worker = SyntheticDriver(), None
    worker = SqlServerWorker(lambda: driver)
    assert worker.handle(fetch_request()) == {"ok": False, "error": "refused"}
    assert worker.handle(open_request()) == {"ok": True}
    before = driver.events.copy()
    for request in (
        fetch_request(query="postgres_metrics"),
        fetch_request(query=METRICS),
        fetch_request(query=["sqlserver_metrics"]),
        fetch_request(timeout_ms=0),
        fetch_request(timeout_ms=True),
        fetch_request(timeout_ms=3001),
        fetch_request(sql="SELECT 1"),
        {"op": "execute", "sql": "SELECT 1"},
        open_request(),
    ):
        assert worker.handle(request) == {"ok": False, "error": "refused"}
    assert driver.events == before
    assert worker.handle(fetch_request(DatabaseQuery.SQLSERVER_PREFLIGHT))["ok"] is True
    after = driver.events.copy()
    assert worker.handle(fetch_request(DatabaseQuery.SQLSERVER_PREFLIGHT)) == {
        "ok": False,
        "error": "refused",
    }
    assert driver.events == after


def test_missing_python_package_wrong_version_or_missing_odbc18_has_no_connection(monkeypatch):
    monkeypatch.setitem(sys.modules, "pyodbc", None)
    with pytest.raises(DriverUnavailable):
        load_pyodbc()
    monkeypatch.setitem(
        sys.modules, "pyodbc", SimpleNamespace(version="5.2.0", connect=lambda: None, drivers=lambda: [])
    )
    with pytest.raises(DriverUnavailable):
        load_pyodbc()
    driver = SyntheticDriver(installed=False)
    assert SqlServerWorker(lambda: driver).handle(open_request()) == {"ok": False, "error": "driver"}
    assert not driver.contacts and driver.pooling is False


@pytest.mark.parametrize(
    "action,code",
    [
        ("FAIL_CONNECT", "failed"),
        ("FAIL_METRICS", "failed"),
        ("TIMEOUT_METRICS", "timeout"),
        ("TRUNCATE_FETCH", "invalid"),
    ],
)
def test_native_failures_are_safe_fixed_codes(action, code):
    worker = SqlServerWorker(lambda: SyntheticDriver())
    replies = [worker.handle(open_request("SYNTH_" + action))]
    if replies[0] == {"ok": True}:
        replies.append(worker.handle(fetch_request()))
    assert {"ok": False, "error": code} in replies and SENTINEL not in repr(replies)
    worker.handle({"op": "close"})


@pytest.mark.parametrize("step", ["ROLLBACK", "CLOSE"])
def test_close_failure_still_attempts_both_cleanup_steps(step):
    driver = SyntheticDriver()
    worker = SqlServerWorker(lambda: driver)
    worker.handle(open_request("SYNTH_FAIL_" + step))
    assert worker.handle({"op": "close"}) == {"ok": False, "error": "failed"}
    assert driver.events[-2:] == ["ROLLBACK", "CLOSE"]


def test_datetimeoffset_binary_converter_is_aware_exact_and_strict():
    assert datetimeoffset_utc(TIMESTAMPOFFSET.pack(2026, 10, 9, 12, 34, 56, 123456000, 0, 0)) == AT
    for raw in (
        b"",
        b"x" * 21,
        bytearray(20),
        TIMESTAMPOFFSET.pack(2026, 10, 9, 12, 34, 56, 123456100, 0, 0),
        TIMESTAMPOFFSET.pack(2026, 10, 9, 12, 34, 56, 1_000_000_000, 0, 0),
        TIMESTAMPOFFSET.pack(2026, 2, 30, 12, 34, 56, 0, 0, 0),
        TIMESTAMPOFFSET.pack(2026, 10, 9, 12, 34, 56, 0, 2, 0),
        TIMESTAMPOFFSET.pack(2026, 10, 9, 12, 34, 56, 0, 0, 1),
    ):
        with pytest.raises(InvalidDatabaseResponse):
            datetimeoffset_utc(raw)
    assert "AS datetimeoffset(6)" in METRICS


@pytest.mark.parametrize("value", [1.0, True, "1", b"1", Decimal("NaN"), object(), 10**131])
def test_worker_does_not_coerce_inexact_or_unbounded_native_counter_values(value):
    assert encoded_rows(DatabaseQuery.SQLSERVER_PREFLIGHT, ["version", "can_read_all"], [(value, 1)]) == {
        "ok": False,
        "error": "invalid",
    }


def test_null_zero_decimal_precision_and_column_contract_survive_ipc():
    query = DatabaseQuery.SQLSERVER_METRICS
    reply = encoded_rows(query, QUERY_COLUMNS[query], [(*VALUES[:8], None, AT)])
    row = decoded_rows(query, reply["columns"], reply["rows"], 2)[0]
    assert row["database_allocated_bytes"] is None and row["sessions_dormant"] == 0
    assert row["sessions_total"] == MAX_COUNTER and row["sampled_at"] == AT
    for columns, rows in (
        (["version", "VERSION"], [[{"int": "15"}, {"int": "1"}]]),
        (["version", "other"], []),
        (["version", "can_read_all"], [[{"int": "15"}]]),
        (["version", "can_read_all"], [[{"int": "15"}, {"int": "1"}]] * 3),
    ):
        with pytest.raises(InvalidDatabaseResponse):
            decoded_rows(DatabaseQuery.SQLSERVER_PREFLIGHT, columns, rows, 2)


@pytest.mark.parametrize(
    "body", [b"[]", b'{"op":"close","op":"open"}', b'{"ok":NaN}', b'{"ok":1.0}', b"{" * 2000, b"\xff"]
)
def test_duplicate_float_nested_and_malformed_frames_are_rejected(body):
    with pytest.raises(ValueError):
        decode_message(body)


def test_frame_size_truncation_and_reply_privacy():
    for raw in (HEADER.pack(MAX_REQUEST_BYTES + 1), HEADER.pack(0), b"\x00\x00", HEADER.pack(10) + b"{}"):
        with pytest.raises(ValueError):
            read_frame(io.BytesIO(raw), MAX_REQUEST_BYTES)
    with pytest.raises(ValueError):
        encode_frame({"x": "x" * MAX_REPLY_BYTES}, MAX_REPLY_BYTES)
    requests = [open_request(), fetch_request(DatabaseQuery.SQLSERVER_PREFLIGHT), {"op": "close"}]
    stdout = io.BytesIO()
    serve(
        io.BytesIO(b"".join(encode_frame(request, MAX_REQUEST_BYTES) for request in requests)),
        stdout,
        SqlServerWorker(lambda: SyntheticDriver()),
    )
    assert SENTINEL.encode() not in stdout.getvalue()
    stdout.seek(0)
    assert read_frame(stdout, MAX_REPLY_BYTES) == {"ready": True}
    assert read_frame(stdout, MAX_REPLY_BYTES) == {"ok": True}


def test_configuration_validation_remains_private_and_bounded():
    assert valid_configuration("sql.example", 1433, "db", "reader", "secret")
    with pytest.raises(ValueError, match="bounded SQL Server configuration") as caught:
        connection_string(SENTINEL + ";TrustServerCertificate=yes", 1433, "db", "reader", SENTINEL)
    assert SENTINEL not in str(caught.value)
