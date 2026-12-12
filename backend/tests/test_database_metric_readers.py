"""Synthetic driver boundaries exercise fixed production plans, authorization and privacy."""

import asyncio
import json
import ssl
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import asyncpg
import pytest
from pydantic import ValidationError

from app.monitoring.hosts.database_driver import NativeMetricAdapter, PostgresMetricAdapter
from app.monitoring.hosts.database_models import (
    MAX_COUNTER,
    DatabaseActor,
    DatabaseConnectionSettings,
    DatabaseReadGrant,
)
from app.monitoring.hosts.database_projection import METRICS
from app.monitoring.hosts.database_queries import POSTGRES_SETUP_SQL, QUERY_SQL, DatabaseQuery
from app.monitoring.hosts.database_service import (
    DatabaseMetricService,
    DatabaseReadDenied,
    ExactDatabaseReadPolicy,
)

ACTOR = DatabaseActor("https://configured.example/portal", "Reader")
SOURCE = "enterprise-db"
SENTINEL = "PRIVATE_SQL_PASSWORD_IP_PATH_SUBJECT"
AT = datetime(2026, 10, 8, 12, tzinfo=UTC)


def settings(engine="postgresql"):
    return DatabaseConnectionSettings(
        engine=engine,
        host="db.example",
        port=5432,
        database="private-db",
        username="private-reader",
        password=SENTINEL,
    )


def row(engine="postgresql"):
    values = {name: 0 for name in METRICS[engine]}
    values.update(sessions_total=5, sessions_active=2, sampled_at=AT)
    values["sessions_inactive" if engine == "oracle" else "sessions_idle"] = 3
    values["sessions_blocked"] = 1
    if engine == "postgresql":
        values.update(
            transactions_committed=17,
            transactions_rolled_back=4,
            deadlocks=2,
            cache_blocks_hit=MAX_COUNTER,
            disk_blocks_read=200,
            database_size_bytes=4096,
            stats_reset_at=AT - timedelta(days=1),
        )
    elif engine == "sqlserver":
        values.update(database_allocated_bytes=81920, active_requests_over_30_seconds=4)
    return values


class PostgresFixture:
    def __init__(self, metrics=None, preflight=None, failure=None):
        self.metrics = [row()] if metrics is None else metrics
        self.preflight = (
            [dict(version=170011, can_read_all=True, track_activities=True, track_counts=True)]
            if preflight is None
            else preflight
        )
        self.failure = failure
        self.events = []
        self.contacts = []
        self.closed = self.terminated = False
        self.wait_for_query = False

    async def connect(self, **kwargs):
        self.contacts.append(kwargs)
        self.events.append("connect")
        return self

    @asynccontextmanager
    async def transaction(self, *, readonly):
        self.events.append(("transaction", readonly))
        try:
            yield
        finally:
            self.events.append("transaction_exit")

    async def execute(self, sql, *, timeout):
        self.events.append(("execute", sql, timeout))

    async def fetch(self, sql, *, timeout):
        self.events.append(("fetch", sql, timeout))
        if self.failure:
            raise self.failure
        if sql == QUERY_SQL[DatabaseQuery.POSTGRES_PREFLIGHT]:
            return self.preflight
        assert sql == QUERY_SQL[DatabaseQuery.POSTGRES_METRICS]
        if self.wait_for_query:
            await asyncio.Event().wait()
        return self.metrics

    async def close(self, *, timeout):
        self.closed = True
        self.events.append("close")

    def terminate(self):
        self.terminated = True


def service(
    driver=None, *, actor=ACTOR, engine="postgresql", provider=None, grant=True, adapter=None, gate=None
):
    driver = driver or PostgresFixture()
    policy = ExactDatabaseReadPolicy([DatabaseReadGrant(actor, SOURCE)] if grant else [])
    adapter = adapter or PostgresMetricAdapter(driver.connect)
    return DatabaseMetricService(
        policy, provider or (lambda source: settings(engine)), {engine: adapter}, gate
    ), driver


def read(reader, actor=ACTOR, source=SOURCE, confirm=lambda: None):
    return asyncio.run(reader.read(source, actor, confirm=confirm))


def test_actual_postgres_plan_runs_on_fresh_read_only_tls_connection():
    reader, driver = service()
    first, second = read(reader), read(reader)
    assert first.complete and second.complete and first.availability == "available"
    assert len(driver.contacts) == 2
    options = driver.contacts[0]
    assert "dsn" not in options
    assert options["timeout"] == 3 and options["command_timeout"] == 3
    assert options["ssl"].verify_mode == ssl.CERT_REQUIRED and options["ssl"].check_hostname
    one = driver.events[:8]
    assert one == [
        "connect",
        ("transaction", True),
        *[("execute", sql, 3.0) for sql in POSTGRES_SETUP_SQL],
        ("fetch", QUERY_SQL[DatabaseQuery.POSTGRES_PREFLIGHT], 3.0),
        ("fetch", QUERY_SQL[DatabaseQuery.POSTGRES_METRICS], 3.0),
        "transaction_exit",
    ]
    assert driver.closed
    assert first.sampled_at == AT and first.stats_reset_at == AT - timedelta(days=1)
    metrics = {m.name: m for m in first.metrics}
    assert metrics["transactions_committed"].value == 17
    assert metrics["transactions_committed"].kind == "counter"
    assert metrics["cache_blocks_hit"].value == MAX_COUNTER and metrics["cache_blocks_hit"].unit == "blocks"
    assert metrics["database_size_bytes"].unit == "bytes"
    assert "rate" not in metrics and "health" not in first.model_dump()


def test_fixed_postgres_sql_has_actual_scope_own_pid_and_native_counter_semantics():
    sql = QUERY_SQL[DatabaseQuery.POSTGRES_METRICS]
    assert "pid <> pg_backend_pid()" in sql and "datname = current_database()" in sql
    assert "backend_type = 'client backend'" in sql
    assert "cardinality(pg_blocking_pids(pid)) > 0" in sql
    assert "COUNT(*) FILTER" in sql and "LIMIT 2" in sql
    assert "xact_commit AS transactions_committed" in sql and "blks_hit AS cache_blocks_hit" in sql
    assert "interval '30 seconds'" in sql and "stats_reset AS stats_reset_at" in sql
    assert not any(field in sql for field in ("usename", "client_addr", "query AS", "application_name"))
    for statement in QUERY_SQL.values():
        assert not any(
            keyword in statement.upper() for keyword in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ")
        )


@pytest.mark.parametrize(
    "actor,source",
    [
        (DatabaseActor(ACTOR.portal, "reader"), SOURCE),
        (DatabaseActor("https://other.example/portal", ACTOR.username), SOURCE),
        (ACTOR, "other-db"),
    ],
)
def test_exact_actor_denied_before_config_or_credentials_or_connection(actor, source):
    accesses = []
    reader, driver = service(provider=lambda key: accesses.append(key) or settings())
    with pytest.raises(DatabaseReadDenied, match="not permitted"):
        read(reader, actor=actor, source=source)
    assert not accesses and not driver.contacts


def test_authenticated_account_without_explicit_grant_is_denied():
    reader, driver = service(grant=False)
    with pytest.raises(DatabaseReadDenied):
        read(reader)
    assert not driver.contacts


@pytest.mark.parametrize(
    "source", ["", "../db", "postgresql://user:secret@host/db", "SELECT 1", "a" * 49, "db\n"]
)
def test_request_can_only_select_a_bounded_source_ref(source):
    reader, driver = service()
    with pytest.raises(ValueError) as caught:
        read(reader, source=source)
    assert source not in str(caught.value) if source else True
    assert not driver.contacts


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("version", 130000, "UNSUPPORTED_VERSION"),
        ("version", 190000, "UNSUPPORTED_VERSION"),
        ("version", "17", "INVALID_RESPONSE"),
        pytest.param("version", 10**10000, "INVALID_RESPONSE", id="huge-version-integer"),
        ("can_read_all", False, "PRIVILEGES_REQUIRED"),
        ("can_read_all", 1, "INVALID_RESPONSE"),
        ("track_activities", False, "STATISTICS_DISABLED"),
        ("track_counts", False, "STATISTICS_DISABLED"),
    ],
)
def test_version_privileges_and_statistics_precede_metrics(field, value, code):
    preflight = dict(version=170000, can_read_all=True, track_activities=True, track_counts=True)
    preflight[field] = value
    driver = PostgresFixture(preflight=[preflight])
    result = read(service(driver)[0])
    assert result.failure == code and not result.complete and not result.metrics
    assert all(
        event[1] != QUERY_SQL[DatabaseQuery.POSTGRES_METRICS]
        for event in driver.events
        if isinstance(event, tuple) and event[0] == "fetch"
    )
    assert driver.closed


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        -1,
        MAX_COUNTER + 1,
        1.5,
        float("nan"),
        float("inf"),
        "999",
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("1e999999"),
        Decimal("3.5"),
    ],
)
def test_missing_and_malformed_counter_values_stay_unknown(value):
    metric_row = row()
    metric_row["transactions_committed"] = value
    result = read(service(PostgresFixture(metrics=[metric_row]))[0])
    assert result.availability == "partial" and not result.complete
    metric = next(m for m in result.metrics if m.name == "transactions_committed")
    assert metric.value is None
    assert metric.missing == ("not_reported" if value is None else "invalid_value")
    assert next(m for m in result.metrics if m.name == "transactions_rolled_back").value == 4


def test_missing_columns_do_not_turn_into_zeros():
    metric_row = row()
    del metric_row["disk_blocks_read"]
    result = read(service(PostgresFixture(metrics=[metric_row]))[0])
    assert not result.complete
    metric = next(m for m in result.metrics if m.name == "disk_blocks_read")
    assert metric.value is None and metric.missing == "not_reported"


@pytest.mark.parametrize(
    "metrics",
    [[], [row(), row()], [row()] * 100, [dict(row(), **{f"extra{x}": SENTINEL for x in range(25)})]],
)
def test_scalar_row_and_column_ceiling_rejects_unbounded_response(metrics):
    result = read(service(PostgresFixture(metrics=metrics))[0])
    assert result.failure == "INVALID_RESPONSE" and not result.metrics and not result.complete


@pytest.mark.parametrize("field,value", [("sessions_total", 99), ("sessions_blocked", 6)])
def test_impossible_session_aggregates_are_not_reported(field, value):
    metric_row = row()
    metric_row[field] = value
    result = read(service(PostgresFixture(metrics=[metric_row]))[0])
    assert result.failure == "INVALID_RESPONSE" and not result.metrics


@pytest.mark.parametrize(
    "field,value",
    [("sampled_at", AT.replace(tzinfo=None)), ("sampled_at", SENTINEL), ("stats_reset_at", SENTINEL)],
)
def test_invalid_or_naive_source_timestamps_do_not_establish_complete_sample(field, value):
    metric_row = row()
    metric_row[field] = value
    result = read(service(PostgresFixture(metrics=[metric_row]))[0])
    assert not result.complete and result.failure == "INVALID_RESPONSE"
    assert SENTINEL not in result.model_dump_json()


def test_hostile_driver_exception_and_extra_column_are_not_returned_or_logged(caplog):
    driver = PostgresFixture(failure=RuntimeError(SENTINEL))
    result = read(service(driver)[0])
    assert result.failure == "CONNECTION_FAILED" and driver.closed
    assert SENTINEL not in result.model_dump_json() + caplog.text
    safe_row = row()
    safe_row["raw_sql_and_user"] = SENTINEL
    result = read(service(PostgresFixture(metrics=[safe_row]))[0])
    assert result.complete and SENTINEL not in result.model_dump_json()


@pytest.mark.parametrize(
    "error,code",
    [
        (asyncpg.InsufficientPrivilegeError(SENTINEL), "PRIVILEGES_REQUIRED"),
        (asyncpg.QueryCanceledError(SENTINEL), "TIMEOUT"),
    ],
)
def test_native_driver_failures_have_fixed_safe_classification(error, code):
    result = read(service(PostgresFixture(failure=error))[0])
    assert result.failure == code and not result.complete and SENTINEL not in result.model_dump_json()


def test_total_deadline_cancels_waiting_query_and_closes_connection():
    driver = PostgresFixture()
    driver.wait_for_query = True
    reader, _ = service(driver)
    reader.DEADLINE_SECONDS = 0.03
    result = read(reader)
    assert result.failure == "TIMEOUT" and not result.complete and driver.closed


def test_signout_while_queued_has_zero_configuration_and_connection_contact():
    async def scenario():
        gate = asyncio.Semaphore(0)
        alive = True
        accesses = []

        def confirm():
            if not alive:
                raise DatabaseReadDenied()

        reader, driver = service(provider=lambda key: accesses.append(key) or settings(), gate=gate)
        task = asyncio.create_task(reader.read(SOURCE, ACTOR, confirm=confirm))
        await asyncio.sleep(0)
        alive = False
        gate.release()
        with pytest.raises(DatabaseReadDenied):
            await task
        assert not accesses and not driver.contacts

    asyncio.run(scenario())


def test_signout_after_observation_withholds_completed_result():
    calls = 0

    def confirm():
        nonlocal calls
        calls += 1
        if calls == 3:
            raise DatabaseReadDenied()

    reader, driver = service()
    with pytest.raises(DatabaseReadDenied):
        read(reader, confirm=confirm)
    assert driver.closed


def test_external_cancellation_is_not_converted_to_an_error_result():
    async def scenario():
        driver = PostgresFixture()
        driver.wait_for_query = True
        reader, _ = service(driver)
        task = asyncio.create_task(reader.read(SOURCE, ACTOR, confirm=lambda: None))
        while not any(
            isinstance(e, tuple) and e[0] == "fetch" and e[1] == QUERY_SQL[DatabaseQuery.POSTGRES_METRICS]
            for e in driver.events
        ):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert driver.closed

    asyncio.run(scenario())


def test_queue_time_is_inside_total_budget_and_does_not_contact_source():
    reader, driver = service(gate=asyncio.Semaphore(0))
    reader.DEADLINE_SECONDS = 0.01
    result = read(reader)
    assert result.failure == "TIMEOUT" and not driver.contacts


def test_missing_backend_configuration_is_setup_not_empty_metrics_success():
    result = read(service(provider=lambda _: None)[0])
    assert result.failure == "NOT_CONFIGURED" and result.availability == "setup_required"
    assert not result.complete and not result.metrics


@pytest.mark.parametrize("engine", ["sqlserver", "oracle"])
def test_default_optional_native_driver_is_explicitly_setup_required(engine):
    reader = DatabaseMetricService(
        ExactDatabaseReadPolicy([DatabaseReadGrant(ACTOR, SOURCE)]), lambda _: settings(engine)
    )
    result = read(reader)
    assert result.engine == engine and result.failure == "DRIVER_NOT_CONFIGURED"
    assert result.availability == "setup_required" and not result.metrics


class NativeFixture:
    def __init__(self, engine, *, version=None, capability=1):
        self.engine = engine
        self.version = version if version is not None else (16 if engine == "sqlserver" else 19)
        self.capability = capability
        self.events = []

    @asynccontextmanager
    async def connect(self, configuration):
        self.events.append("enter")
        try:
            yield self
        finally:
            self.events.append("exit")

    async def fetch(self, query, *, max_rows, timeout):
        self.events.append((query, max_rows, timeout))
        if query.value.endswith("preflight"):
            return [dict(version=Decimal(self.version), can_read_all=self.capability)]
        return [
            {key: Decimal(value) if type(value) is int else value for key, value in row(self.engine).items()}
        ]


@pytest.mark.parametrize("engine", ["sqlserver", "oracle"])
def test_optional_native_contract_uses_fixed_query_ids_and_own_semantics(engine):
    driver = NativeFixture(engine)
    adapter = NativeMetricAdapter(engine, driver.connect)
    result = read(service(engine=engine, adapter=adapter)[0])
    assert result.complete and result.availability == "available"
    assert driver.events[0] == "enter" and driver.events[-1] == "exit"
    assert all(event[1:] == (2, 3.0) for event in driver.events if isinstance(event, tuple))
    assert all(isinstance(event[0], DatabaseQuery) for event in driver.events if isinstance(event, tuple))
    assert all(metric.kind == "gauge" for metric in result.metrics)
    assert "transactions_committed" not in {m.name for m in result.metrics}
    if engine == "oracle":
        assert result.scope == "instance_current_container"
        sql = QUERY_SQL[DatabaseQuery.ORACLE_METRICS]
        assert "blocking_session_status = 'VALID'" in sql and "'CON_ID'" in sql and "'SID'" in sql
    else:
        sql = QUERY_SQL[DatabaseQuery.SQLSERVER_METRICS]
        assert "blocking_session_id > 0" in sql and "total_elapsed_time > 30000" in sql
        assert "session_id <> @@SPID" in sql and "* 8192" in sql


@pytest.mark.parametrize(
    "engine,version,capability,code",
    [
        ("sqlserver", 14, 1, "UNSUPPORTED_VERSION"),
        ("sqlserver", 16, 0, "PRIVILEGES_REQUIRED"),
        ("sqlserver", 16, None, "INVALID_RESPONSE"),
        ("oracle", 21, 1, "UNSUPPORTED_VERSION"),
    ],
)
def test_optional_native_unsupported_version_or_capability_never_reads_metrics(
    engine, version, capability, code
):
    driver = NativeFixture(engine, version=version, capability=capability)
    result = read(service(engine=engine, adapter=NativeMetricAdapter(engine, driver.connect))[0])
    assert result.failure == code and not result.metrics and not result.complete
    assert sum(isinstance(event, tuple) for event in driver.events) == 1


@pytest.mark.parametrize("cleanup", ["error", "timeout"])
def test_oracle_cleanup_failure_retains_observed_metrics_with_instance_container_scope(cleanup):
    class FailedCleanup(NativeFixture):
        @asynccontextmanager
        async def connect(self, configuration):
            async with super().connect(configuration) as connection:
                yield connection
            if cleanup == "timeout":
                await asyncio.Event().wait()
            raise RuntimeError(SENTINEL)

    driver = FailedCleanup("oracle")
    reader, _ = service(engine="oracle", adapter=NativeMetricAdapter("oracle", driver.connect))
    reader.DEADLINE_SECONDS = 0.03
    result = read(reader)
    assert not result.complete and result.failure == (
        "TIMEOUT" if cleanup == "timeout" else "CONNECTION_FAILED"
    )
    assert result.metrics and result.sampled_at == AT
    assert result.scope == "instance_current_container"
    assert any("current container" in text for text in result.interpretation)
    assert SENTINEL not in result.model_dump_json()


@pytest.mark.parametrize("host", ["https://db.example", "db;SELECT 1", "../db", "db\n", "db/user"])
def test_configuration_is_structured_and_rejects_url_path_options(host):
    with pytest.raises(ValidationError) as caught:
        DatabaseConnectionSettings(**{**settings().model_dump(), "password": SENTINEL, "host": host})
    assert host not in str(caught.value)
    assert SENTINEL not in str(caught.value)


def test_configuration_password_is_hidden_from_repr_and_serialization():
    configuration = settings()
    assert SENTINEL not in repr(configuration) + json.dumps(configuration.model_dump(mode="json"))
