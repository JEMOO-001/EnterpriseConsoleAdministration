"""Real per-read Oracle worker processes behind the actual transport, service and adapter.

Only the worker's python-oracledb seam is synthetic (tests.test_database_metric_oracle_worker).
Process spawning, pipes, framing, deadlines, kill/reap, decoding and projection are production code.
"""

import asyncio
import json
import math
import sys
import time
from contextlib import suppress
from datetime import UTC
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.monitoring.hosts.database_driver import DatabaseSetupRequired, NativeMetricAdapter
from app.monitoring.hosts.database_models import (
    MAX_COUNTER,
    DatabaseActor,
    DatabaseConnectionSettings,
    DatabaseReadGrant,
)
from app.monitoring.hosts.database_projection import METRICS, InvalidDatabaseResponse
from app.monitoring.hosts.database_queries import QUERY_SQL, DatabaseQuery
from app.monitoring.hosts.database_service import (
    DatabaseMetricService,
    DatabaseReadDenied,
    ExactDatabaseReadPolicy,
)
from app.monitoring.hosts.oracle_transport import (
    BACKEND_ROOT,
    UNCONFIRMED_EXIT,
    WORKER_BOOTSTRAP,
    WORKER_ENVIRONMENT,
    OracleMetricTransport,
    decoded_rows,
)
from app.monitoring.hosts.oracle_worker import encoded_rows
from tests import test_database_metric_oracle_worker as synthetic

ACTOR = DatabaseActor("https://configured.example/portal", "Reader")
SOURCE = "enterprise-oracle"
SENTINEL = synthetic.SENTINEL
SERVER_DN = synthetic.SERVER_DN
AT = synthetic.AT
SYNTHETIC = "tests.test_database_metric_oracle_worker:synthetic_main"
LINGERING = "tests.test_database_metric_oracle_worker:lingering_main"
PREFLIGHT, METRICS_QUERY = DatabaseQuery.ORACLE_PREFLIGHT, DatabaseQuery.ORACLE_METRICS


def settings(engine="oracle", **changes):
    values = dict(
        engine=engine,
        host="oracle.example",
        port=2484,
        database="metricspdb.example",
        username="C##METRICS_READER",
        password=SENTINEL,
        oracle_server_cert_dn=SERVER_DN,
    )
    return DatabaseConnectionSettings(**{**values, **changes})


def supervisor(worker=SYNTHETIC, **limits):
    value = OracleMetricTransport(worker=worker)
    # Interpreter start-up on a loaded machine is not what these tests bound.
    value.START_SECONDS = 60.0
    for name, seconds in limits.items():
        setattr(value, name, seconds)
    return value


def service(*, transport=None, grant=True, provider=None):
    adapter = NativeMetricAdapter("oracle", transport or supervisor())
    policy = ExactDatabaseReadPolicy([DatabaseReadGrant(ACTOR, SOURCE)] if grant else [])
    return DatabaseMetricService(policy, provider or (lambda _: settings()), {"oracle": adapter})


def as_user(user):
    return lambda _: settings(username=user)


def read(reader):
    async def scenario():
        # A regression must fail here rather than hang the suite.
        async with asyncio.timeout(60):
            result = await reader.read(SOURCE, ACTOR, confirm=lambda: None)
        # No supervision, retry or cleanup task outlives the read.
        assert asyncio.all_tasks() == {asyncio.current_task()}
        return result

    return asyncio.run(scenario())


def direct(transport, user, *fetches):
    async def scenario():
        async with asyncio.timeout(60):
            async with transport(settings(username=user)) as connection:
                return [
                    await connection.fetch(query, max_rows=2, timeout=timeout) for query, timeout in fetches
                ]

    return asyncio.run(scenario())


class Spawned(list):
    """Real worker processes the transport started; `kill` may wrap their kill to model OS failure."""

    kill = None


@pytest.fixture
def spawned(monkeypatch):
    """Record the real worker processes the transport starts, to prove each one is reaped."""
    processes = Spawned()
    spawn = asyncio.create_subprocess_exec

    async def recording(*args, **options):
        process = await spawn(*args, **options)
        processes.append((args, options, process))
        if processes.kill is not None:
            real_kill, wrapper = process.kill, processes.kill
            process.kill = lambda: wrapper(real_kill)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", recording)
    return processes


def reaped(spawned, *, killed):
    assert spawned
    for _, _, process in spawned:
        assert process.returncode is not None
        assert (process.returncode != 0) is killed


async def stop(task):
    """Test teardown: a still-running read is cancelled and awaited within a bound."""
    if not task.done():
        task.cancel()
        with suppress(Exception, asyncio.CancelledError):
            async with asyncio.timeout(30):
                await task


async def end_unconfirmed(spawned):
    """Test-owned cleanup for workers a refused kill deliberately left running."""
    for _, _, process in spawned:
        if process.returncode is None:
            type(process).kill(process)
            async with asyncio.timeout(30):
                await process.wait()


async def wait_until(condition, task):
    async with asyncio.timeout(30):
        while not condition() and not task.done():
            await asyncio.sleep(0.01)
    assert not task.done()


def refused_kill(_):
    raise PermissionError("Access is denied.")


def test_fixed_plans_read_through_isolated_workers_with_credentials_only_on_the_pipe(spawned):
    assert [column.lower() for column in synthetic.METRIC_COLUMNS[:-1]] == list(METRICS["oracle"])
    assert synthetic.MAX_COUNTER == MAX_COUNTER
    reader = service()
    first, second = read(reader), read(reader)
    assert first.complete and second.complete and first.availability == "available"
    assert first.scope == "instance_current_container"
    metrics = {metric.name: metric for metric in first.metrics}
    assert metrics["sessions_total"].value == MAX_COUNTER
    assert metrics["sessions_total"].exact_value == str(MAX_COUNTER)
    assert first.sampled_at == AT.replace(tzinfo=UTC)
    assert SENTINEL not in first.model_dump_json() and SERVER_DN not in first.model_dump_json()
    assert len(spawned) == 2
    reaped(spawned, killed=False)
    for args, options, _ in spawned:
        assert list(args) == [sys.executable, "-I", "-c", WORKER_BOOTSTRAP, str(BACKEND_ROOT), SYNTHETIC]
        assert Path(args[4]) == Path(__file__).resolve().parents[1]
        assert set(options["env"]) <= set(WORKER_ENVIRONMENT)
        assert options["stderr"] == asyncio.subprocess.DEVNULL
        # Credentials and the expected server DN travel only in the open frame on the pipe.
        assert SENTINEL not in repr(args) + repr(options) and SERVER_DN not in repr(args) + repr(options)


def test_worker_rows_map_to_lower_case_exact_values_and_only_the_fixed_column_gains_utc():
    assert "SYSTIMESTAMP AT TIME ZONE 'UTC' AS sampled_at" in QUERY_SQL[METRICS_QUERY]
    exact = tuple(Decimal(value) if type(value) is int else value for value in synthetic.VALUES)
    preflight = encoded_rows(synthetic.described("VERSION", "OBSERVED_AT"), [(Decimal(19), AT)])
    metrics = encoded_rows(synthetic.described(*synthetic.METRIC_COLUMNS), [exact])
    # The same JSON round trip as across the worker pipe.
    preflight, metrics = (json.loads(json.dumps(reply)) for reply in (preflight, metrics))
    assert decoded_rows(PREFLIGHT, preflight["columns"], preflight["rows"], 2) == [
        {"version": Decimal(19), "observed_at": AT}
    ]
    row = decoded_rows(METRICS_QUERY, metrics["columns"], metrics["rows"], 2)[0]
    assert row["sampled_at"] == AT.replace(tzinfo=UTC) and row["sessions_total"] == MAX_COUNTER
    assert decoded_rows(METRICS_QUERY, ["SESSIONS_TOTAL"], [[{"int": str(MAX_COUNTER)}]], 2) == [
        {"sessions_total": MAX_COUNTER}
    ]


COLUMNS = ["SESSIONS_TOTAL", "SESSIONS_ACTIVE"]
ROW = [{"decimal": "5"}, {"int": "2"}]


@pytest.mark.parametrize(
    "columns,rows,max_rows",
    [
        pytest.param(["SESSIONS_TOTAL", "SESSIONS_TOTAL"], [ROW], 2, id="duplicate-column"),
        pytest.param(["SESSIONS_TOTAL", "sessions_total"], [ROW], 2, id="case-duplicate-column"),
        pytest.param(["SESSIONS TOTAL", "X"], [ROW], 2, id="spaced-column"),
        pytest.param(["X" * 129, "Y"], [ROW], 2, id="long-column"),
        pytest.param(["", "Y"], [ROW], 2, id="empty-column"),
        pytest.param([None, "Y"], [ROW], 2, id="unnamed-column"),
        pytest.param([f"C{n}" for n in range(25)], [[None] * 25], 2, id="too-many-columns"),
        pytest.param([], [], 2, id="no-columns"),
        pytest.param("SESSIONS_TOTAL", [ROW], 2, id="text-columns"),
        pytest.param(COLUMNS, [ROW[:1]], 2, id="short-row"),
        pytest.param(COLUMNS, [[*ROW, None]], 2, id="long-row"),
        pytest.param(COLUMNS, [dict(zip(COLUMNS, ROW, strict=True))], 2, id="mapping-row"),
        pytest.param(COLUMNS, {"rows": 1}, 2, id="rows-object"),
        pytest.param(COLUMNS, [ROW] * 3, 2, id="three-rows"),
        pytest.param(COLUMNS, [ROW] * 2, 1, id="beyond-requested-rows"),
        pytest.param(COLUMNS, [[{"float": "1.0"}, None]], 2, id="float-tag"),
        pytest.param(COLUMNS, [[{"int": "1.5"}, None]], 2, id="fractional-int"),
        pytest.param(COLUMNS, [[{"int": "9" * 131}, None]], 2, id="unbounded-int"),
        pytest.param(COLUMNS, [[{"decimal": "NaN"}, None]], 2, id="nan-decimal"),
        pytest.param(COLUMNS, [[{"datetime": "yesterday"}, None]], 2, id="bad-datetime"),
        pytest.param(COLUMNS, [[{"int": "1", "decimal": "1"}, None]], 2, id="two-tags"),
        pytest.param(COLUMNS, [["5", None]], 2, id="bare-text"),
        pytest.param(COLUMNS, [[5, None]], 2, id="bare-number"),
        pytest.param(COLUMNS, [[True, None]], 2, id="bare-bool"),
    ],
)
def test_malformed_worker_columns_rows_and_values_are_invalid(columns, rows, max_rows):
    with pytest.raises(InvalidDatabaseResponse):
        decoded_rows(METRICS_QUERY, columns, rows, max_rows)


@pytest.mark.parametrize("engine", ["postgresql", "sqlserver"])
def test_non_oracle_configuration_never_spawns_a_worker(engine, spawned):
    async def scenario():
        async with supervisor()(settings(engine)):
            pass

    with pytest.raises(DatabaseSetupRequired) as caught:
        asyncio.run(scenario())
    assert caught.value.failure == "DRIVER_NOT_CONFIGURED" and not spawned


@pytest.mark.parametrize(
    "field,value",
    [
        ("username", "reader[PROXY_TARGET]"),
        ("username", "reader/secret@db"),
        ("username", '"Reader"'),
        ("database", "svc)(ADDRESS=(HOST=other.example))"),
        ("database", "svc?wallet_location=/private"),
        ("database", "tcps://other.example/svc"),
    ],
)
def test_unstructured_oracle_identifiers_are_setup_required_without_a_worker(field, value, spawned):
    result = read(service(provider=lambda _: settings(**{field: value})))
    assert result.failure == "NOT_CONFIGURED" and result.availability == "setup_required"
    assert not spawned and value not in result.model_dump_json()


@pytest.mark.parametrize("dn", [dn for dn in synthetic.AMBIGUOUS_DNS if isinstance(dn, str | None)])
def test_missing_or_ambiguous_server_dn_is_refused_before_any_worker_or_credential(dn, spawned):
    result = read(service(provider=lambda _: settings(oracle_server_cert_dn=dn)))
    assert result.failure == "DRIVER_NOT_CONFIGURED" and result.availability == "setup_required"
    assert not spawned and not result.metrics and not result.complete
    assert not dn or dn not in result.model_dump_json()


def test_server_dn_and_credentials_never_serialize_and_control_text_is_rejected():
    configuration = settings()
    public = repr(configuration) + str(configuration.model_dump()) + configuration.model_dump_json()
    assert SERVER_DN not in public and SENTINEL not in public
    assert configuration.oracle_server_cert_dn == SERVER_DN
    assert settings(engine="postgresql", oracle_server_cert_dn=None).oracle_server_cert_dn is None
    for dn in ("CN=oracle.example\nO=Other", " CN=oracle.example", "C" * 2049):
        with pytest.raises(ValidationError) as caught:
            settings(oracle_server_cert_dn=dn)
        assert "oracle.example" not in str(caught.value) and SENTINEL not in str(caught.value)


def test_denied_actor_never_reaches_configuration_or_a_worker(spawned):
    accesses = []
    reader = service(grant=False, provider=lambda key: accesses.append(key) or settings())
    with pytest.raises(DatabaseReadDenied):
        read(reader)
    assert not spawned and not accesses


INVALID_READS = [
    (DatabaseQuery.POSTGRES_METRICS, 2, 3.0),
    (DatabaseQuery.SQLSERVER_PREFLIGHT, 2, 3.0),
    (QUERY_SQL[METRICS_QUERY], 2, 3.0),
    ("oracle_metrics", 2, 3.0),
    (METRICS_QUERY, 0, 3.0),
    (METRICS_QUERY, 3, 3.0),
    (METRICS_QUERY, True, 3.0),
    (METRICS_QUERY, 2.0, 3.0),
    (METRICS_QUERY, 2, 0),
    (METRICS_QUERY, 2, 3.5),
    (METRICS_QUERY, 2, math.nan),
    (METRICS_QUERY, 2, math.inf),
    (METRICS_QUERY, 2, True),
]


def test_foreign_queries_raw_sql_and_unbounded_reads_never_reach_the_worker(spawned):
    async def scenario():
        async with asyncio.timeout(60):
            async with supervisor()(settings()) as connection:
                for query, max_rows, timeout in INVALID_READS:
                    with pytest.raises(ValueError) as caught:
                        await connection.fetch(query, max_rows=max_rows, timeout=timeout)
                    assert "SELECT" not in str(caught.value) and SENTINEL not in str(caught.value)
                # The pipe protocol is still in step, so nothing was written for any rejected read.
                return await connection.fetch(PREFLIGHT, max_rows=2, timeout=3.0)

    assert asyncio.run(scenario()) == [{"version": Decimal(19)}]
    reaped(spawned, killed=False)


def test_released_session_cannot_read_again(spawned):
    async def scenario():
        async with supervisor()(settings()) as connection:
            pass
        with pytest.raises(RuntimeError):
            await connection.fetch(PREFLIGHT, max_rows=2, timeout=3.0)

    asyncio.run(scenario())
    reaped(spawned, killed=False)


@pytest.mark.parametrize("entry", ["missing_driver_main", "weak_tls_main"])
def test_worker_reported_driver_or_tls_setup_failure_is_setup_required(entry, spawned):
    transport = supervisor(f"tests.test_database_metric_oracle_worker:{entry}")
    result = read(service(transport=transport))
    assert result.failure == "DRIVER_NOT_CONFIGURED" and result.availability == "setup_required"
    assert result.scope == "instance_current_container" and not result.metrics
    reaped(spawned, killed=False)


@pytest.mark.parametrize(
    "user,failure",
    [
        ("SYNTH_FAIL_READ_ONLY", "CONNECTION_FAILED"),
        ("SYNTH_FAIL_PREFLIGHT", "CONNECTION_FAILED"),
        ("SYNTH_FAIL_METRICS", "CONNECTION_FAILED"),
        ("SYNTH_FAIL_FETCH", "CONNECTION_FAILED"),
        ("SYNTH_VERSION_21", "UNSUPPORTED_VERSION"),
        ("SYNTH_DUPLICATE_COLUMN", "INVALID_RESPONSE"),
        ("SYNTH_FLOAT", "INVALID_RESPONSE"),
    ],
)
def test_reported_native_failures_are_fixed_codes_after_graceful_worker_close(user, failure, spawned, caplog):
    result = read(service(provider=as_user(user)))
    assert result.failure == failure and not result.complete and not result.metrics
    assert SENTINEL not in result.model_dump_json() + caplog.text
    reaped(spawned, killed=False)


def test_driver_call_timeout_is_a_timeout_after_graceful_worker_close(spawned):
    with pytest.raises(TimeoutError):
        direct(supervisor(), "SYNTH_CALL_TIMEOUT", (METRICS_QUERY, 0.2))
    reaped(spawned, killed=False)


@pytest.mark.parametrize("user", ["SYNTH_HANG_CONNECT", "SYNTH_HANG_READ_ONLY", "SYNTH_HANG_METRICS"])
def test_cancellation_resistant_native_hang_is_ended_by_killing_the_worker(user, spawned):
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        direct(
            supervisor(CONNECT_SECONDS=0.3, READ_SECONDS=0.3, GRACE_SECONDS=0.2),
            user,
            (METRICS_QUERY, 0.3),
        )
    assert time.monotonic() - started < 30
    reaped(spawned, killed=True)


@pytest.mark.parametrize(
    "user,failure,killed",
    [
        ("SYNTH_HANG_ROLLBACK", "TIMEOUT", True),
        ("SYNTH_HANG_CLOSE", "TIMEOUT", True),
        ("SYNTH_FAIL_ROLLBACK", "CONNECTION_FAILED", False),
        ("SYNTH_FAIL_CLOSE", "CONNECTION_FAILED", False),
    ],
)
def test_cleanup_failure_after_observation_keeps_metrics_but_not_completion(user, failure, killed, spawned):
    transport = supervisor(CLEANUP_SECONDS=0.2, GRACE_SECONDS=0.2)
    result = read(service(transport=transport, provider=as_user(user)))
    assert result.failure == failure and not result.complete
    assert result.metrics and result.sampled_at == AT.replace(tzinfo=UTC)
    assert SENTINEL not in result.model_dump_json()
    reaped(spawned, killed=killed)


def test_service_deadline_kills_worker_hung_in_native_reset(spawned):
    reader = service(provider=as_user("SYNTH_HANG_METRICS"))
    reader.DEADLINE_SECONDS = 3.0
    started = time.monotonic()
    result = read(reader)
    assert result.failure == "TIMEOUT" and not result.complete and not result.metrics
    assert time.monotonic() - started < reader.DEADLINE_SECONDS + 2 * OracleMetricTransport.REAP_SECONDS + 1
    reaped(spawned, killed=True)


def test_external_cancellation_kills_worker_and_propagates(spawned):
    async def scenario():
        reader = service(provider=as_user("SYNTH_HANG_METRICS"))
        task = asyncio.create_task(reader.read(SOURCE, ACTOR, confirm=lambda: None))
        try:
            await wait_until(lambda: spawned, task)
            # Let the worker reach its hung native call; cancellation in any phase must kill it.
            await asyncio.sleep(0.5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            await stop(task)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(scenario())
    reaped(spawned, killed=True)


def test_worker_lingering_after_acknowledged_close_is_killed_within_the_reap_bound(spawned):
    started = time.monotonic()
    result = read(service(transport=supervisor(LINGERING, REAP_SECONDS=0.5)))
    # Rollback and close were acknowledged and the process is reaped, so the read stands.
    assert result.complete and result.availability == "available"
    assert time.monotonic() - started < 30
    reaped(spawned, killed=True)


def test_cancellation_during_graceful_exit_wait_kills_the_worker_at_once(spawned):
    async def scenario():
        reader = service(transport=supervisor(LINGERING, REAP_SECONDS=30.0))
        task = asyncio.create_task(reader.read(SOURCE, ACTOR, confirm=lambda: None))
        try:
            # The supervisor closes the worker's stdin when the acknowledged close starts its exit wait.
            await wait_until(lambda: spawned and spawned[0][2].stdin.is_closing(), task)
            cancelled_at = time.monotonic()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            # Far below the 30-second graceful wait: cancellation ends it and kills immediately.
            assert time.monotonic() - cancelled_at < 5
        finally:
            await stop(task)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(scenario())
    reaped(spawned, killed=True)


def test_second_cancellation_during_cleanup_still_kills_and_reaps(spawned):
    kills = []

    def delayed(real_kill):
        # The real kill lands later, holding the bounded reap open for a second cancellation.
        kills.append(time.monotonic())
        asyncio.get_running_loop().call_later(0.5, real_kill)

    spawned.kill = delayed

    async def scenario():
        reader = service(provider=as_user("SYNTH_HANG_METRICS"))
        task = asyncio.create_task(reader.read(SOURCE, ACTOR, confirm=lambda: None))
        try:
            await wait_until(lambda: spawned, task)
            await asyncio.sleep(0.5)
            task.cancel()
            await wait_until(lambda: kills, task)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            await stop(task)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(scenario())
    assert len(kills) == 1
    reaped(spawned, killed=True)


def test_refused_kill_cannot_return_a_successful_read(spawned, caplog):
    spawned.kill = refused_kill

    async def scenario():
        reader = service(transport=supervisor(LINGERING, REAP_SECONDS=0.3))
        # This tests refused cleanup, not the service deadline; the existing 30s guard owns the scenario.
        reader.DEADLINE_SECONDS = 60.0
        try:
            async with asyncio.timeout(30):
                result = await reader.read(SOURCE, ACTOR, confirm=lambda: None)
            alive = [process.returncode is None for _, _, process in spawned]
        finally:
            await end_unconfirmed(spawned)
        return result, alive

    result, alive = asyncio.run(scenario())
    assert alive == [True]
    # Observed values are kept, but completion is withheld while the worker exit is unconfirmed.
    assert not result.complete and result.failure == "CONNECTION_FAILED" and result.metrics
    assert SENTINEL not in result.model_dump_json() + caplog.text


def test_unconfirmed_exit_keeps_the_cancellation_and_reports_a_fixed_warning(spawned, caplog):
    spawned.kill = refused_kill

    async def scenario():
        reader = service(transport=supervisor(REAP_SECONDS=0.3), provider=as_user("SYNTH_HANG_METRICS"))
        task = asyncio.create_task(reader.read(SOURCE, ACTOR, confirm=lambda: None))
        try:
            await wait_until(lambda: spawned, task)
            await asyncio.sleep(0.5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert spawned[0][2].returncode is None
        finally:
            await stop(task)
            await end_unconfirmed(spawned)

    asyncio.run(scenario())
    assert UNCONFIRMED_EXIT in caplog.text
    assert SENTINEL not in caplog.text and SERVER_DN not in caplog.text


@pytest.mark.parametrize("user", ["SYNTH_GARBAGE", "SYNTH_EXIT"])
def test_malformed_or_vanished_worker_is_killed_reaped_and_generic(user, spawned):
    result = read(service(provider=as_user(user)))
    assert result.failure == "CONNECTION_FAILED" and not result.complete and not result.metrics
    reaped(spawned, killed=True)


@pytest.mark.parametrize(
    "worker",
    [
        "os:system",
        "subprocess:run",
        "app.core.config:Settings",
        "app.monitoring.hosts.oracle_worker:main extra",
        "tests.Bad:main",
        "tests.x:main;import os",
    ],
)
def test_worker_entry_has_a_fixed_shape(worker):
    with pytest.raises(ValueError):
        OracleMetricTransport(worker=worker)
