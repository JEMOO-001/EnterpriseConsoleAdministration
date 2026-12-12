"""Actual isolated synthetic processes exercise SQL Server deadlines, privacy and cleanup."""

import asyncio
import os
import time
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from app.monitoring.hosts.database_driver import DatabaseSetupRequired, NativeMetricAdapter
from app.monitoring.hosts.database_models import (
    DatabaseActor,
    DatabaseConnectionSettings,
    DatabaseMetricResult,
    DatabaseReadGrant,
)
from app.monitoring.hosts.database_projection import InvalidDatabaseResponse
from app.monitoring.hosts.database_queries import DatabaseQuery
from app.monitoring.hosts.database_service import (
    DatabaseMetricService,
    DatabaseReadDenied,
    ExactDatabaseReadPolicy,
)
from app.monitoring.hosts.sqlserver_transport import (
    UNCONFIRMED_EXIT,
    SqlServerCleanupUnconfirmed,
    SqlServerMetricTransport,
    SqlServerReadFailed,
    _SqlServerWorkerSession,
)
from app.monitoring.native_worker_spawn import (
    EXIT_UNCONFIRMED,
    STARTUP_UNCONFIRMED,
    NativeWorkerSpawnUnconfirmed,
    NativeWorkerStarter,
)
from tests.test_database_metric_sqlserver_worker import AT, MAX_COUNTER, SENTINEL

SYNTHETIC = "tests.test_database_metric_sqlserver_worker:synthetic_main"


class TrackedTransport(SqlServerMetricTransport):
    CONNECT_SECONDS = 0.5
    CLEANUP_SECONDS = 0.2
    EXIT_SECONDS = 0.1
    REAP_SECONDS = 1.0

    def __init__(self, worker=SYNTHETIC):
        super().__init__(worker=worker)
        self.processes = []
        self.spawned = asyncio.Event()

    async def _spawn(self):
        process = await super()._spawn()
        self.processes.append(process)
        self.spawned.set()
        return process


def settings(user="metrics_reader", **changes):
    return DatabaseConnectionSettings(
        engine="sqlserver",
        host="sql.example",
        port=1433,
        database="metrics",
        username=user,
        password=SecretStr(SENTINEL),
        **changes,
    )


def result():
    return DatabaseMetricResult(source_ref="sql-primary", engine="sqlserver", checked_at=datetime.now(UTC))


def confirmed(transport):
    assert transport.processes
    assert all(process.returncode is not None for process in transport.processes)


@pytest.mark.parametrize("user", ["metrics_reader", "SYNTH_VERSION_16", "SYNTH_VERSION_17"])
def test_actual_worker_composes_with_native_adapter_and_projects_exact_native_values(user):
    async def scenario():
        transport, observed = TrackedTransport(), result()
        await NativeMetricAdapter("sqlserver", transport).read(settings(user), observed)
        confirmed(transport)
        assert observed.complete and observed.availability == "available"
        assert observed.sampled_at == AT
        metrics = {metric.name: metric for metric in observed.metrics}
        assert metrics["sessions_total"].value == MAX_COUNTER
        assert metrics["sessions_total"].exact_value == str(MAX_COUNTER)
        assert metrics["database_allocated_bytes"].exact_value == "9007199254740993"
        assert metrics["sessions_dormant"].value == 0
        assert SENTINEL not in observed.model_dump_json()

    asyncio.run(scenario())


def test_actual_worker_preserves_null_as_partial_unknown_and_zero_as_observed():
    async def scenario():
        transport, observed = TrackedTransport(), result()
        await NativeMetricAdapter("sqlserver", transport).read(settings("SYNTH_NULL"), observed)
        confirmed(transport)
        metrics = {metric.name: metric for metric in observed.metrics}
        assert not observed.complete and observed.availability == "partial"
        assert metrics["database_allocated_bytes"].value is None
        assert metrics["database_allocated_bytes"].missing == "not_reported"
        assert metrics["sessions_dormant"].value == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "user,code", [("SYNTH_VERSION_14", "UNSUPPORTED_VERSION"), ("SYNTH_DENIED", "PRIVILEGES_REQUIRED")]
)
def test_native_capability_refusal_closes_and_reaps_worker(user, code):
    async def scenario():
        transport = TrackedTransport()
        with pytest.raises(DatabaseSetupRequired) as caught:
            await NativeMetricAdapter("sqlserver", transport).read(settings(user), result())
        assert caught.value.failure == code
        confirmed(transport)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "user", ["SYNTH_FLOAT", "SYNTH_DUPLICATE", "SYNTH_TOO_MANY", "SYNTH_NEXTSET", "SYNTH_TRUNCATE_FETCH"]
)
def test_invalid_native_scalar_contract_never_becomes_a_complete_result(user):
    async def scenario():
        transport, observed = TrackedTransport(), result()
        with pytest.raises(InvalidDatabaseResponse):
            await NativeMetricAdapter("sqlserver", transport).read(settings(user), observed)
        assert not observed.complete
        confirmed(transport)

    asyncio.run(scenario())


def test_missing_fixed_odbc18_is_setup_required_without_contact():
    async def scenario():
        transport = TrackedTransport("tests.test_database_metric_sqlserver_worker:missing_driver_main")
        with pytest.raises(DatabaseSetupRequired) as caught:
            await NativeMetricAdapter("sqlserver", transport).read(settings(), result())
        assert caught.value.failure == "DRIVER_NOT_CONFIGURED"
        confirmed(transport)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "user",
    [
        "SYNTH_HANG_CONNECT",
        "SYNTH_HANG_METRICS",
        "SYNTH_HANG_FETCH",
        "SYNTH_HANG_NEXTSET",
        "SYNTH_HANG_CURSOR_CLOSE",
        "SYNTH_HANG_ROLLBACK",
        "SYNTH_HANG_CLOSE",
    ],
)
def test_actual_blocking_native_hangs_are_killed_and_exit_confirmed(user):
    async def scenario():
        transport = TrackedTransport()
        started = time.monotonic()
        with pytest.raises(TimeoutError):
            async with transport(settings(user)) as connection:
                await connection.fetch(DatabaseQuery.SQLSERVER_METRICS, max_rows=2, timeout=0.2)
        assert time.monotonic() - started < 5.0
        confirmed(transport)

    asyncio.run(scenario())


def test_worker_startup_timeout_sends_no_credentials_and_reaps_child():
    async def scenario():
        transport = TrackedTransport("tests.test_database_metric_sqlserver_worker:startup_hang_main")
        transport.START_SECONDS = 0.3
        with pytest.raises(TimeoutError):
            async with transport(settings()):
                pytest.fail("Startup cannot finish.")
        confirmed(transport)

    asyncio.run(scenario())


@pytest.mark.skipif(
    os.name != "nt", reason="Regression exercises Windows asynchronous subprocess pipe setup."
)
@pytest.mark.parametrize("cancel", [False, True])
def test_actual_child_stalled_pipe_setup_has_bounded_caller_and_owned_late_cleanup(
    monkeypatch, caplog, cancel
):
    async def scenario():
        loop = asyncio.get_running_loop()
        entered, release = asyncio.Event(), asyncio.Event()
        original_pipe, original_write = loop.connect_write_pipe, asyncio.StreamWriter.write
        pipe_entries, writes = [], []

        async def gated_pipe(*args, **kwargs):
            pipe_entries.append(1)
            entered.set()
            await release.wait()
            return await original_pipe(*args, **kwargs)

        def capture_write(writer, data):
            writes.append(data)
            return original_write(writer, data)

        monkeypatch.setattr(loop, "connect_write_pipe", gated_pipe)
        monkeypatch.setattr(asyncio.StreamWriter, "write", capture_write)
        transport = TrackedTransport("tests.test_database_metric_sqlserver_worker:startup_hang_main")
        transport.START_SECONDS = 0.2
        inspection = asyncio.create_task(
            NativeMetricAdapter("sqlserver", transport).read(settings(), result())
        )
        try:
            # On Windows the real CreateProcess has occurred before this pipe-setup await.
            await asyncio.wait_for(entered.wait(), 3.0)
            started = time.monotonic()
            if cancel:
                inspection.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(inspection, 0.6)
            else:
                with pytest.raises(NativeWorkerSpawnUnconfirmed):
                    await asyncio.wait_for(inspection, 0.6)
            assert time.monotonic() - started < 0.6
            assert transport._starter.quarantined and transport._starter.pending_cleanup == 1
            assert transport._starter.unconfirmed_processes == 0
            assert not transport.processes and not writes
            with pytest.raises(NativeWorkerSpawnUnconfirmed):
                async with transport(settings()):
                    pytest.fail("Uncertain startup cannot accumulate another worker.")
            assert len(pipe_entries) == 1
            assert STARTUP_UNCONFIRMED in caplog.text and SENTINEL not in caplog.text
        finally:
            # Resume real pipe setup so the owner can obtain, kill and reap its actual late child.
            release.set()
            await asyncio.wait_for(transport.spawned.wait(), 3.0)
            for process in transport.processes:
                await asyncio.wait_for(process.wait(), 3.0)
            async with asyncio.timeout(3.0):
                while transport._starter.pending_cleanup:
                    await asyncio.sleep(0.01)
            if not inspection.done():
                inspection.cancel()
            try:
                await inspection
            except (asyncio.CancelledError, NativeWorkerSpawnUnconfirmed):
                pass
        confirmed(transport)
        assert not transport._starter.quarantined and not writes
        assert transport._starter.unconfirmed_processes == 0

    asyncio.run(scenario())


def test_ready_integer_is_not_a_trusted_readiness_message():
    async def scenario():
        transport = TrackedTransport("tests.test_database_metric_sqlserver_worker:invalid_ready_main")
        with pytest.raises(SqlServerReadFailed):
            async with transport(settings()):
                pytest.fail("Invalid readiness cannot admit credentials.")
        confirmed(transport)

    asyncio.run(scenario())


@pytest.mark.parametrize("user", ["SYNTH_GARBAGE_METRICS", "SYNTH_EXIT_METRICS", "SYNTH_FAIL_METRICS"])
def test_broken_ipc_exit_and_native_error_never_echo_private_text(user):
    async def scenario():
        transport = TrackedTransport()
        with pytest.raises(SqlServerReadFailed) as caught:
            async with transport(settings(user)) as connection:
                await connection.fetch(DatabaseQuery.SQLSERVER_METRICS, max_rows=2, timeout=0.5)
        assert SENTINEL not in str(caught.value)
        confirmed(transport)

    asyncio.run(scenario())


@pytest.mark.parametrize("user", ["SYNTH_HANG_METRICS", "SYNTH_HANG_ROLLBACK", "SYNTH_HANG_CLOSE"])
def test_cancellation_during_read_or_cleanup_kills_and_reaps_actual_child(user):
    async def scenario():
        transport, began = TrackedTransport(), asyncio.Event()

        async def inspection():
            async with transport(settings(user)) as connection:
                began.set()
                if user == "SYNTH_HANG_METRICS":
                    await connection.fetch(DatabaseQuery.SQLSERVER_METRICS, max_rows=2, timeout=3.0)

        task = asyncio.create_task(inspection())
        await asyncio.wait_for(began.wait(), 4.0)
        # In the cleanup cases, give the worker time to enter rollback/close.
        if user != "SYNTH_HANG_METRICS":
            await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        confirmed(transport)

    asyncio.run(scenario())


def test_gracefully_acknowledged_close_still_requires_confirmed_child_exit():
    async def scenario():
        transport = TrackedTransport("tests.test_database_metric_sqlserver_worker:lingering_main")
        async with transport(settings()) as connection:
            await connection.fetch(DatabaseQuery.SQLSERVER_PREFLIGHT, max_rows=2, timeout=1)
        confirmed(transport)
        assert transport.processes[0].returncode != 0

    asyncio.run(scenario())


def test_credentials_and_console_environment_are_absent_from_process_launch(monkeypatch):
    monkeypatch.setenv("CONSOLE_PASSWORD", SENTINEL)
    monkeypatch.setenv("ANTHROPIC_API_KEY", SENTINEL)
    original, launches = asyncio.create_subprocess_exec, []

    async def capture(*args, **options):
        launches.append((args, options))
        assert SENTINEL not in repr(args) and SENTINEL not in repr(options["env"])
        assert options["stderr"] == asyncio.subprocess.DEVNULL
        return await original(*args, **options)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", capture)

    async def scenario():
        transport = TrackedTransport()
        async with transport(settings("SYNTH_ENV")) as connection:
            await connection.fetch(DatabaseQuery.SQLSERVER_PREFLIGHT, max_rows=2, timeout=1)
        confirmed(transport)

    asyncio.run(scenario())
    assert len(launches) == 1 and launches[0][0][1:3] == ("-I", "-c")
    if os.name == "nt":
        assert launches[0][1]["creationflags"] != 0


@pytest.mark.parametrize(
    "changes",
    [
        {"host": "sql.example."},
        {"host": "tcp:sql.example"},
        {"database": "db\x00"},
        {"password": SecretStr("secret\n")},
        {"engine": "oracle"},
    ],
)
def test_invalid_configuration_cannot_spawn_worker(changes):
    configured = settings().model_copy(update=changes)

    async def scenario():
        transport = TrackedTransport()
        with pytest.raises(DatabaseSetupRequired):
            async with transport(configured):
                pytest.fail("Invalid configuration cannot open.")
        assert not transport.processes

    asyncio.run(scenario())


def test_query_allowlist_and_bounds_are_checked_before_ipc():
    async def scenario():
        transport = TrackedTransport()
        async with transport(settings()) as connection:
            for query, max_rows, timeout in (
                (DatabaseQuery.ORACLE_METRICS, 2, 1),
                ("sqlserver_metrics", 2, 1),
                (DatabaseQuery.SQLSERVER_METRICS, 3, 1),
                (DatabaseQuery.SQLSERVER_METRICS, True, 1),
                (DatabaseQuery.SQLSERVER_METRICS, 2, 0),
                (DatabaseQuery.SQLSERVER_METRICS, 2, float("nan")),
                (DatabaseQuery.SQLSERVER_METRICS, 2, True),
                (DatabaseQuery.SQLSERVER_METRICS, 2, 3.1),
            ):
                with pytest.raises(ValueError):
                    await connection.fetch(query, max_rows=max_rows, timeout=timeout)
            rows = await connection.fetch(DatabaseQuery.SQLSERVER_PREFLIGHT, max_rows=2, timeout=1)
            assert rows == [{"version": 15, "can_read_all": 1}]
            with pytest.raises(ValueError, match="one fetch per read"):
                await connection.fetch(DatabaseQuery.SQLSERVER_PREFLIGHT, max_rows=2, timeout=1)
        confirmed(transport)

    asyncio.run(scenario())


class UnreapedProcess:
    pid = 12345
    returncode = None

    def __init__(self):
        self.stdin = self
        self.waiting = asyncio.Event()
        self.killed = 0

    def close(self):
        pass

    def kill(self):
        self.killed += 1
        raise OSError("Private native process error " + SENTINEL)

    async def wait(self):
        self.waiting.set()
        await asyncio.Event().wait()


def test_unconfirmed_owned_exit_is_explicit_and_original_errors_remain_private(caplog):
    async def scenario():
        transport, process = TrackedTransport(), UnreapedProcess()
        transport.REAP_SECONDS = 0.03
        session = _SqlServerWorkerSession(process, transport, asyncio.get_running_loop().time() + 10)
        with pytest.raises(SqlServerCleanupUnconfirmed):
            await session.release(graceful=False)
        assert process.killed == 1
        await session.release(graceful=False, original=TimeoutError())
        assert UNCONFIRMED_EXIT in caplog.text and SENTINEL not in caplog.text

    asyncio.run(scenario())


def test_repeated_cancellation_is_held_only_until_bounded_reap_finishes():
    async def scenario():
        transport, process = TrackedTransport(), UnreapedProcess()
        transport.REAP_SECONDS = 0.12
        session = _SqlServerWorkerSession(process, transport, asyncio.get_running_loop().time() + 10)
        task = asyncio.create_task(session.release(graceful=False))
        await process.waiting.wait()
        started = time.monotonic()
        for _ in range(4):
            task.cancel()
            await asyncio.sleep(0.01)
        with pytest.raises(asyncio.CancelledError):
            await task
        assert time.monotonic() - started < 0.5 and process.killed == 1

    asyncio.run(scenario())


def test_deferred_startup_kill_failure_stays_quarantined_and_safe(caplog):
    async def scenario():
        release, spawned = asyncio.Event(), asyncio.Event()
        process = UnreapedProcess()

        async def spawn():
            await release.wait()
            spawned.set()
            return process

        starter = NativeWorkerStarter(spawn, reap_seconds=0.03)
        with pytest.raises(NativeWorkerSpawnUnconfirmed):
            await starter.start(seconds=0.01)
        assert starter.quarantined and starter.pending_cleanup == 1
        assert starter.unconfirmed_processes == 0
        release.set()
        await spawned.wait()
        async with asyncio.timeout(1.0):
            while starter.pending_cleanup:
                await asyncio.sleep(0.01)
        assert starter.quarantined and process.killed == 1
        assert starter.pending_cleanup == 0 and starter.unconfirmed_processes == 1
        with pytest.raises(NativeWorkerSpawnUnconfirmed):
            await starter.start(seconds=0.01)
        assert EXIT_UNCONFIRMED in caplog.text and SENTINEL not in caplog.text

    asyncio.run(scenario())


def test_service_budget_and_exact_grants_precede_worker_contact():
    async def scenario():
        actor = DatabaseActor("https://portal.example/portal", "Reader")
        transport = TrackedTransport()
        service = DatabaseMetricService(
            ExactDatabaseReadPolicy([DatabaseReadGrant(actor, "sql-primary")]),
            lambda _: settings("SYNTH_HANG_METRICS"),
            {"sqlserver": NativeMetricAdapter("sqlserver", transport)},
        )
        assert service.DEADLINE_SECONDS == transport.DEADLINE_SECONDS == 10
        with pytest.raises(DatabaseReadDenied):
            await service.read("sql-primary", DatabaseActor(actor.portal, "reader"), confirm=lambda: None)
        assert not transport.processes
        service.DEADLINE_SECONDS = 1.5
        started = time.monotonic()
        observed = await service.read("sql-primary", actor, confirm=lambda: None)
        assert observed.failure == "TIMEOUT" and not observed.complete
        assert time.monotonic() - started < 3.5
        confirmed(transport)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "worker",
    [
        "os:system",
        "tests.other:main",
        "app.monitoring.hosts.sqlserver_worker:main extra",
        "tests.test_database_metric_sqlserver_worker:main;import os",
    ],
)
def test_worker_entry_cannot_select_arbitrary_commands_or_modules(worker):
    with pytest.raises(ValueError):
        SqlServerMetricTransport(worker=worker)


def test_subprocess_unavailable_is_a_safe_setup_failure(monkeypatch):
    async def unavailable(*args, **kwargs):
        raise NotImplementedError(SENTINEL)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", unavailable)

    async def scenario():
        with pytest.raises(DatabaseSetupRequired) as caught:
            async with SqlServerMetricTransport()(settings()):
                pytest.fail("Subprocess cannot start.")
        assert caught.value.failure == "DRIVER_NOT_CONFIGURED" and SENTINEL not in str(caught.value)

    asyncio.run(scenario())
