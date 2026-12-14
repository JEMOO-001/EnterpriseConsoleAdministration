"""Real Oracle worker operations and framing over a synthetic, no-network python-oracledb seam.

This module also provides the child entries used by the process supervision tests. A worker
process learns its synthetic behaviour only from the configured user, as production workers
learn configuration only from the open request.
"""

import asyncio
import io
import os
import re
import ssl
import sys
import threading
from datetime import datetime
from decimal import Decimal

import pytest

from app.monitoring.hosts.database_queries import QUERY_SQL, DatabaseQuery
from app.monitoring.hosts.oracle_tls import valid_server_dn
from app.monitoring.hosts.oracle_worker import (
    HEADER,
    MAX_REPLY_BYTES,
    MAX_REQUEST_BYTES,
    READ_ONLY_SQL,
    DriverUnavailable,
    OracleWorker,
    encode_frame,
    encoded_rows,
    load_oracledb,
    read_frame,
    serve,
    verified_tls,
)

SENTINEL = "PRIVATE_ORACLE_PASSWORD_HOST_SQL_SENTINEL"
SERVER_DN = "CN=oracle.example,O=Example Metrics,C=US"
MAX_COUNTER = 2**63 - 1
# Naive like a Thin TIMESTAMP WITH TIME ZONE value; the fixed plan normalizes it to UTC.
AT = datetime(2026, 10, 8, 12)
PREFLIGHT = QUERY_SQL[DatabaseQuery.ORACLE_PREFLIGHT]
METRICS_SQL = QUERY_SQL[DatabaseQuery.ORACLE_METRICS]
METRIC_COLUMNS = (
    "SESSIONS_TOTAL",
    "SESSIONS_ACTIVE",
    "SESSIONS_INACTIVE",
    "SESSIONS_KILLED",
    "SESSIONS_CACHED",
    "SESSIONS_SNIPED",
    "SESSIONS_UNKNOWN",
    "SESSIONS_BLOCKED",
    "SESSIONS_BLOCKING_UNKNOWN",
    "ACTIVE_QUERIES_OVER_30_SECONDS",
    "SAMPLED_AT",
)
VALUES = (MAX_COUNTER, 2, MAX_COUNTER - 2, 0, 0, 0, 0, 1, 0, 0, AT)
CONNECT_OPTIONS = {
    "user",
    "password",
    "host",
    "port",
    "service_name",
    "protocol",
    "ssl_context",
    "ssl_server_dn_match",
    "ssl_server_cert_dn",
    "tcp_connect_timeout",
    "retry_count",
}


def described(*names):
    return [(name, "DB_TYPE_NUMBER", 39, None, 0, -127, True) for name in names]


BEHAVIOR = {
    "SYNTH_FAIL_READ_ONLY": ("fail", READ_ONLY_SQL),
    "SYNTH_FAIL_PREFLIGHT": ("fail", PREFLIGHT),
    "SYNTH_FAIL_METRICS": ("fail", METRICS_SQL),
    "SYNTH_FAIL_FETCH": ("fail", "fetchmany"),
    "SYNTH_FAIL_ROLLBACK": ("fail", "rollback"),
    "SYNTH_FAIL_CLOSE": ("fail", "close"),
    "SYNTH_CALL_TIMEOUT": ("call_timeout", METRICS_SQL),
    "SYNTH_HANG_CONNECT": ("hang", "connect"),
    "SYNTH_HANG_READ_ONLY": ("hang", READ_ONLY_SQL),
    "SYNTH_HANG_METRICS": ("hang", METRICS_SQL),
    "SYNTH_HANG_ROLLBACK": ("hang", "rollback"),
    "SYNTH_HANG_CLOSE": ("hang", "close"),
    "SYNTH_GARBAGE": ("garbage", METRICS_SQL),
    "SYNTH_EXIT": ("exit", METRICS_SQL),
}
RESPONSES = {
    "SYNTH_VERSION_21": {PREFLIGHT: (described("VERSION"), [(21,)])},
    "SYNTH_DUPLICATE_COLUMN": {
        METRICS_SQL: (described(*METRIC_COLUMNS, "SESSIONS_TOTAL"), [(*VALUES, 1)]),
    },
    "SYNTH_FLOAT": {METRICS_SQL: (described(*METRIC_COLUMNS), [(1.0, *VALUES[1:])])},
}


async def stubborn_wait():
    # Like the 26.0.0 reset after a cancelled round trip: the first cancellation is absorbed.
    try:
        await asyncio.Event().wait()
    except asyncio.CancelledError:
        await asyncio.Event().wait()


class SyntheticOracle:
    """Stand-in for python-oracledb connect_async and its AsyncConnection/AsyncCursor objects."""

    def __init__(self):
        self.responses = {
            PREFLIGHT: (described("VERSION"), [(19,)]),
            METRICS_SQL: (described(*METRIC_COLUMNS), [VALUES]),
        }
        self.behavior, self.contacts, self.events = {}, [], []

    async def connect_async(self, **options):
        self.contacts.append(options)
        self.events.append("connect")
        action, step = BEHAVIOR.get(options["user"], (None, None))
        self.behavior = {step: action} if action else {}
        self.responses.update(RESPONSES.get(options["user"], {}))
        await self.step("connect", None)
        return SyntheticConnection(self)

    async def step(self, name, connection):
        action = self.behavior.get(name)
        if action == "fail":
            raise RuntimeError(f"ORA-00000 {SENTINEL}")
        if action == "call_timeout":
            # Like Thin call_timeout: the driver stops the round trip itself and raises native text.
            await asyncio.sleep(connection.call_timeout / 1000 + 0.01)
            raise RuntimeError(f"DPY-4024 {SENTINEL}")
        if action == "hang":
            await stubborn_wait()
        if action == "garbage":
            os.write(1, b"\xff\xff\xff\xff")
            await stubborn_wait()
        if action == "exit":
            os._exit(3)


class SyntheticConnection:
    def __init__(self, driver):
        self.driver, self.call_timeout = driver, 0

    def cursor(self):
        return SyntheticCursor(self)

    def cancel(self):
        self.driver.events.append("cancel")

    async def rollback(self):
        self.driver.events.append(("rollback", self.call_timeout))
        await self.driver.step("rollback", self)

    async def close(self):
        self.driver.events.append(("close", self.call_timeout))
        await self.driver.step("close", self)


class SyntheticCursor:
    def __init__(self, connection):
        self.connection, self.arraysize, self.prefetchrows = connection, 100, 100
        self.description, self.rows = None, []

    async def execute(self, statement, *, fetch_decimals=None):
        driver = self.connection.driver
        driver.events.append(
            (
                "execute",
                statement,
                self.connection.call_timeout,
                self.arraysize,
                self.prefetchrows,
                fetch_decimals,
            )
        )
        await driver.step(statement, self.connection)
        self.description, rows = driver.responses.get(statement, (None, []))
        # Like Thin with fetch_decimals=True: NUMBER values arrive as exact Decimal values.
        self.rows = [
            tuple(Decimal(value) if fetch_decimals and type(value) is int else value for value in row)
            for row in rows
        ]

    async def fetchmany(self, size):
        driver = self.connection.driver
        driver.events.append(("fetchmany", size))
        await driver.step("fetchmany", self.connection)
        return self.rows[:size]

    def close(self):
        self.connection.driver.events.append("cursor_close")


def unverified_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def _serve_child(worker):
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr
    serve(stdin, stdout, worker)


def synthetic_main():
    """Supervision-test child entry: the real worker loop over the synthetic driver."""
    _serve_child(OracleWorker(lambda: SyntheticOracle().connect_async))


def missing_driver_main():
    def unavailable():
        raise DriverUnavailable()

    _serve_child(OracleWorker(unavailable))


def weak_tls_main():
    _serve_child(OracleWorker(lambda: SyntheticOracle().connect_async, tls_context=unverified_context))


def lingering_main():
    """Acknowledges close like a normal worker, then never exits; only a kill ends it."""
    _serve_child(OracleWorker(lambda: SyntheticOracle().connect_async))
    threading.Event().wait()


def open_request(user="C##METRICS_READER", **changes):
    return {
        "op": "open",
        "host": "oracle.example",
        "port": 2484,
        "service_name": "metricspdb.example",
        "user": user,
        "password": SENTINEL,
        "server_cert_dn": SERVER_DN,
        "connect_ms": 3000,
        "read_ms": 3000,
        **changes,
    }


def fetch_request(query=DatabaseQuery.ORACLE_METRICS, timeout_ms=3000):
    return {"op": "fetch", "query": query.value, "timeout_ms": timeout_ms}


def run(worker, *requests):
    async def scenario():
        return [await worker.handle(request) for request in requests]

    return asyncio.run(scenario())


def names(events):
    return [event[:2] if isinstance(event, tuple) else event for event in events]


def test_worker_opens_verified_tcps_read_only_transaction_and_reads_fixed_plans_exactly():
    driver = SyntheticOracle()
    worker = OracleWorker(lambda: driver.connect_async)
    opened, preflight, metrics, closed = run(
        worker,
        open_request(),
        fetch_request(DatabaseQuery.ORACLE_PREFLIGHT),
        fetch_request(),
        {"op": "close", "cleanup_ms": 1000},
    )
    assert opened == {"ok": True} and closed == {"ok": True} and worker.finished
    assert preflight == {"ok": True, "columns": ["VERSION"], "rows": [[{"decimal": "19"}]]}
    assert metrics["columns"] == list(METRIC_COLUMNS)
    assert metrics["rows"][0][0] == {"decimal": str(MAX_COUNTER)}
    assert metrics["rows"][0][-1] == {"datetime": AT.isoformat()}
    options = driver.contacts[0]
    assert set(options) == CONNECT_OPTIONS
    assert (options["host"], options["port"], options["service_name"]) == (
        "oracle.example",
        2484,
        "metricspdb.example",
    )
    assert options["user"] == "C##METRICS_READER" and options["password"] == SENTINEL
    assert options["protocol"] == "tcps" and options["retry_count"] == 0
    assert options["tcp_connect_timeout"] == 3
    # Server identity is the configured subject DN: the native driver turns check_hostname off.
    assert options["ssl_server_dn_match"] is True and options["ssl_server_cert_dn"] == SERVER_DN
    assert options["ssl_context"].verify_mode == ssl.CERT_REQUIRED
    assert names(driver.events) == [
        "connect",
        ("execute", READ_ONLY_SQL),
        "cursor_close",
        ("execute", PREFLIGHT),
        ("fetchmany", 2),
        "cursor_close",
        ("execute", METRICS_SQL),
        ("fetchmany", 2),
        "cursor_close",
        ("rollback", 1000),
        ("close", 1000),
    ]
    for event in driver.events:
        if isinstance(event, tuple) and event[0] == "execute":
            # Per-statement exact NUMBER fetch, two-row buffers and a live driver-side round-trip bound.
            assert 0 < event[2] <= 3000 and event[3:] == (2, 2, True)
    other = SyntheticOracle()
    run(OracleWorker(lambda: other.connect_async), open_request())
    assert other.contacts[0]["ssl_context"] is not options["ssl_context"]


def test_worker_refuses_foreign_operations_queries_and_bounds_without_native_contact():
    driver = SyntheticOracle()
    worker = OracleWorker(lambda: driver.connect_async)
    assert run(worker, fetch_request()) == [{"ok": False, "error": "refused"}]
    assert not driver.contacts
    refused = [
        {"op": "fetch", "query": "postgres_metrics", "timeout_ms": 3000},
        {"op": "fetch", "query": "sqlserver_preflight", "timeout_ms": 3000},
        {"op": "fetch", "query": METRICS_SQL, "timeout_ms": 3000},
        {"op": "fetch", "query": ["oracle_metrics"], "timeout_ms": 3000},
        fetch_request(timeout_ms=0),
        fetch_request(timeout_ms=3001),
        fetch_request(timeout_ms=True),
        fetch_request(timeout_ms=3.0),
        {"op": "execute", "sql": "SELECT 1 FROM dual"},
        open_request(),
    ]
    replies = run(worker, open_request(), *refused)
    assert replies[0] == {"ok": True}
    assert replies[1:] == [{"ok": False, "error": "refused"}] * len(refused)
    assert names(driver.events) == ["connect", ("execute", READ_ONLY_SQL), "cursor_close"]
    assert run(OracleWorker(lambda: driver.connect_async), open_request(port=0)) == [
        {"ok": False, "error": "refused"}
    ]


def legacy_protocols():
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED
    return context


def without_hostname():
    context = ssl.create_default_context()
    context.check_hostname = False
    return context


@pytest.mark.parametrize("factory", [unverified_context, without_hostname, legacy_protocols, lambda: None])
def test_wrong_tls_configuration_is_reported_before_contact(factory):
    with pytest.raises(ValueError):
        verified_tls(factory())
    driver = SyntheticOracle()
    worker = OracleWorker(lambda: driver.connect_async, tls_context=factory)
    assert run(worker, open_request()) == [{"ok": False, "error": "tls"}]
    assert not driver.contacts


AMBIGUOUS_DNS = [
    None,
    "",
    7,
    "O=Example Metrics",
    "CN=oracle.example,CN=other.example",
    "CN=*.example",
    "CN=ora*.example",
    "CN=oracle\\,example",
    "CN=oracle.example+O=Example",
    "cn=oracle.example",
    "CN=oracle.example, O=Example",
    "CN=oracle.example,EMAIL=a",
    "1.2.840.113549.1.9.1=a,CN=oracle.example",
    "CN=oracle.example,C=USA",
    "CN=",
    "CN= oracle.example",
    "CN=oracle.example,,O=Example",
    'CN="oracle.example"',
    "CN=oracle.example;O=Example",
    "CN=a=b",
    "CN=" + "a" * 300,
    ",".join(f"{name}=x" for name in ("CN", "O", "OU", "L", "ST", "DC")) + ",C=US" + ",OU=y" * 10,
]


@pytest.mark.parametrize("dn", AMBIGUOUS_DNS)
def test_worker_refuses_missing_or_ambiguous_server_dn_before_driver_or_contact(dn):
    assert not valid_server_dn(dn)
    loads, driver = [], SyntheticOracle()
    worker = OracleWorker(lambda: loads.append(1) or driver.connect_async)
    assert run(worker, open_request(server_cert_dn=dn)) == [{"ok": False, "error": "tls"}]
    assert not loads and not driver.contacts


@pytest.mark.parametrize(
    "dn",
    [
        "CN=oracle.example",
        SERVER_DN,
        "CN=oracle.example,OU=Data (GIS),O=Example & Co.,L=Springfield,ST=Example,C=US,DC=example",
    ],
)
def test_plain_exact_server_dn_grammar_matches_the_native_attribute_parse(dn):
    assert valid_server_dn(dn)
    # Verbatim from python-oracledb 26.0.0 impl/thin/crypto.pyx (DN_REGEX); every accepted pair
    # must survive the driver's parse unchanged so its dictionary comparison means what we configured.
    native = r'(?:^|,\s?)(?:(?P<name>[A-Z]+)=(?P<val>"(?:[^"]|"")+"|[^,]+))+'
    pairs = [tuple(part.split("=", 1)) for part in dn.split(",")]
    assert re.findall(native, dn) == pairs and len(dict(pairs)) == len(pairs)


def test_missing_optional_driver_is_reported_without_tls_or_contact(monkeypatch):
    # None in sys.modules makes `import oracledb` fail whether or not the package is installed.
    monkeypatch.setitem(sys.modules, "oracledb", None)
    with pytest.raises(DriverUnavailable):
        load_oracledb()
    contexts = []
    worker = OracleWorker(
        load_oracledb, tls_context=lambda: contexts.append(1) or ssl.create_default_context()
    )
    assert run(worker, open_request()) == [{"ok": False, "error": "driver"}]
    assert not contexts


@pytest.mark.parametrize(
    "user,code",
    [
        ("SYNTH_FAIL_READ_ONLY", "failed"),
        ("SYNTH_FAIL_PREFLIGHT", "failed"),
        ("SYNTH_FAIL_FETCH", "failed"),
        ("SYNTH_CALL_TIMEOUT", "timeout"),
    ],
)
def test_native_errors_and_call_timeouts_are_fixed_codes_without_native_text(user, code):
    driver = SyntheticOracle()
    worker = OracleWorker(lambda: driver.connect_async)
    replies = run(
        worker,
        open_request(user),
        fetch_request(DatabaseQuery.ORACLE_PREFLIGHT, 50),
        fetch_request(timeout_ms=50),
    )
    assert {"ok": False, "error": code} in replies
    assert SENTINEL not in repr(replies)
    assert "cancel" not in driver.events


@pytest.mark.parametrize("user", ["SYNTH_FAIL_ROLLBACK", "SYNTH_FAIL_CLOSE"])
def test_close_always_attempts_rollback_and_close_and_reports_failure(user):
    driver = SyntheticOracle()
    replies = run(
        OracleWorker(lambda: driver.connect_async), open_request(user), {"op": "close", "cleanup_ms": 500}
    )
    assert replies[-1] == {"ok": False, "error": "failed"}
    assert names(driver.events)[-2:] == [("rollback", 500), ("close", 500)]


@pytest.mark.parametrize(
    "description,rows",
    [
        pytest.param(described("VERSION"), [(1.0,)], id="float"),
        pytest.param(described("VERSION"), [("5",)], id="text"),
        pytest.param(described("VERSION"), [(b"5",)], id="bytes"),
        pytest.param(described("VERSION"), [(True,)], id="bool"),
        pytest.param(described("VERSION"), [(object(),)], id="native-object"),
        pytest.param(described("VERSION"), [(Decimal("NaN"),)], id="non-finite-decimal"),
        pytest.param(described("VERSION"), [{"VERSION": 19}], id="mapping-row"),
        pytest.param(["VERSION"], [(19,)], id="text-description"),
        pytest.param([()], [(19,)], id="empty-description-entry"),
        pytest.param([(None,)], [(19,)], id="unnamed-column"),
        pytest.param(None, [(19,)], id="missing-description"),
        pytest.param(described(*(f"C{n}" for n in range(25))), [tuple(range(25))], id="too-many-columns"),
        pytest.param(described("VERSION"), [(19,)] * 3, id="three-rows"),
    ],
)
def test_worker_never_encodes_unsupported_values_or_unbounded_fetches(description, rows):
    assert encoded_rows(description, rows) == {"ok": False, "error": "invalid"}


def test_frames_are_bounded_json_objects():
    assert read_frame(io.BytesIO(b""), MAX_REQUEST_BYTES) is None
    for raw in (
        HEADER.pack(MAX_REQUEST_BYTES + 1),
        HEADER.pack(0),
        b"\x00\x00",
        HEADER.pack(10) + b"{}",
        HEADER.pack(2) + b"[]",
        HEADER.pack(4) + b"nope",
    ):
        with pytest.raises(ValueError):
            read_frame(io.BytesIO(raw), MAX_REQUEST_BYTES)
    with pytest.raises(ValueError):
        encode_frame({"text": "x" * MAX_REPLY_BYTES}, MAX_REPLY_BYTES)
    assert read_frame(io.BytesIO(encode_frame({"op": "close"}, MAX_REQUEST_BYTES)), MAX_REQUEST_BYTES) == {
        "op": "close"
    }


def test_serve_announces_readiness_answers_in_order_and_stops_after_close():
    driver = SyntheticOracle()
    requests = [
        open_request(),
        fetch_request(DatabaseQuery.ORACLE_PREFLIGHT),
        {"op": "close", "cleanup_ms": 1000},
    ]
    stdin = io.BytesIO(b"".join(encode_frame(request, MAX_REQUEST_BYTES) for request in requests))
    stdout = io.BytesIO()
    serve(stdin, stdout, OracleWorker(lambda: driver.connect_async))
    stdout.seek(0)
    replies = []
    while (reply := read_frame(stdout, MAX_REPLY_BYTES)) is not None:
        replies.append(reply)
    assert replies == [
        {"ready": True},
        {"ok": True},
        {"ok": True, "columns": ["VERSION"], "rows": [[{"decimal": "19"}]]},
        {"ok": True},
    ]
    assert SENTINEL not in stdout.getvalue().decode()
