"""Console diagnostics on real migrated private storage, including late session revocation."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta, timezone, tzinfo

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import insert, select

from app.auth.store import SessionStore
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError
from app.monitoring.logs.console_logs import ConsoleLogReader
from app.monitoring.models import LogRequest
from app.operations.records import Actor
from app.operations.trace_store import TraceRepository
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import traces
from tests.operations_support import ManualClock

NOW = datetime(2026, 10, 9, 12, tzinfo=UTC)
ACTOR = Actor.of("https://EXAMPLE.test/portal/", "PrivateOperator")


def query(**values):
    return LogRequest(
        **{
            "source": "Console",
            "from_time": NOW - timedelta(hours=1),
            "to_time": NOW,
            "level": "DEBUG",
            **values,
        }
    )


def row(number, *, actor=ACTOR, **values):
    return {
        "id": f"{number:032x}",
        "portal": actor.portal,
        "actor_key": actor.key,
        "actor": actor.username,
        "operation": "content.search",
        "status": "succeeded",
        "started_at": NOW - timedelta(minutes=20),
        "finished_at": NOW - timedelta(minutes=10),
        "duration_ms": 17,
        "step_count": 1,
        "failed_steps": 0,
        "omitted_steps": 0,
        "summary": "stored-subject-password-token-sentinel",
        "error_class": None,
        **values,
    }


async def save(database, *records):
    async with database.transaction() as session:
        await session.execute(insert(traces), list(records))


@asynccontextmanager
async def storage(path):
    database = Database(DatabaseLocation.sqlite_file(path))
    assert await database.open()
    try:
        yield database
    finally:
        await database.close()


def signed_in(clock):
    store = SessionStore(clock=clock.monotonic, wall_clock=lambda: clock.now().timestamp())
    _, previous = store.issue()
    _, current = store.establish(
        previous,
        PortalIdentity(ACTOR.username, "Private subject", "org_user", None),
        SecretStr("synthetic-console-session-sentinel"),
        clock.now().timestamp() + 3600,
    )
    return store, current, store.lease(current)


def reader(database, *, repository=None, confirm=lambda: None, clock=None, **policy):
    return ConsoleLogReader(
        database,
        repository or TraceRepository(),
        ACTOR,
        confirm,
        clock=clock or ManualClock(NOW),
        **policy,
    )


def test_reads_only_exact_portal_and_case_sensitive_owner_with_native_event_order(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(
                database,
                row(1),
                row(2, started_at=NOW - timedelta(days=5), finished_at=NOW - timedelta(minutes=10)),
                row(
                    3,
                    status="running",
                    finished_at=None,
                    duration_ms=None,
                    started_at=NOW - timedelta(minutes=2),
                ),
                row(4, actor=Actor.of(ACTOR.portal, "privateoperator")),
                row(5, actor=Actor.of("https://other.test/portal", ACTOR.username)),
                row(6, started_at=NOW - timedelta(minutes=3), finished_at=NOW - timedelta(hours=2)),
                row(7, actor=Actor.of(ACTOR.portal, "another-operator")),
            )
            offset = timezone(timedelta(hours=2))
            result = await reader(database).read(
                query(from_time=(NOW - timedelta(hours=1)).astimezone(offset), to_time=NOW.astimezone(offset))
            )
            assert [log.key for log in result.result.logs] == [
                "Console:" + f"{number:032x}" for number in (3, 2, 1)
            ]
            assert [log.time for log in result.result.logs] == [
                NOW - timedelta(minutes=2),
                NOW - timedelta(minutes=10),
                NOW - timedelta(minutes=10),
            ]
            assert result.from_time.tzinfo == result.to_time.tzinfo == UTC
            assert result.result.scanned == 3 and result.result.complete
            assert (
                ACTOR.username not in result.model_dump_json()
                and ACTOR.portal not in result.model_dump_json()
            )

    asyncio.run(run())


def test_exact_trace_filter_remains_private_and_is_applied_before_record_cap(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(database, *(row(number) for number in range(1, 203)))
            await save(database, row(500, actor=Actor.of(ACTOR.portal, "different-operator")))
            for number, expected in ((1, 1), (500, 0), (501, 0)):
                result = await reader(database).read(query(request_id=f"{number:032x}"))
                assert len(result.result.logs) == result.result.scanned == expected
                assert result.result.complete

    asyncio.run(run())


def test_fixed_classifications_never_copy_stored_text_or_unrecognized_operation(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(
                database,
                row(1, status="failed", error_class="NETWORK"),
                row(
                    2,
                    status="failed",
                    error_class="raw-error-subject-sentinel",
                    operation="raw-operation-sentinel",
                ),
                row(3, status="cancelled", error_class="raw-error-subject-sentinel"),
                row(4, status="interrupted"),
                row(5, status="running", finished_at=None, duration_ms=None),
                row(6),
            )
            inspection = await reader(database).read(query())
            logs = {log.key: log for log in inspection.result.logs}
            assert logs["Console:" + f"{1:032x}"].pattern == "console_failed_network:content.search"
            unknown = logs["Console:" + f"{2:032x}"]
            assert unknown.pattern == "console_failed_unknown:unknown_operation"
            assert (
                unknown.message
                == "Console operation: Console operation failed; a classified cause is unavailable."
            )
            assert [logs["Console:" + f"{number:032x}"].level for number in range(1, 7)] == [
                "SEVERE",
                "SEVERE",
                "WARNING",
                "WARNING",
                "INFO",
                "INFO",
            ]
            for private in (
                "stored-subject-password-token-sentinel",
                "raw-error-subject-sentinel",
                "raw-operation-sentinel",
                ACTOR.username,
            ):
                assert private not in inspection.model_dump_json()
            assert all(not log.pattern_inferred for log in inspection.result.logs)

    asyncio.run(run())


def test_native_total_duration_and_null_zero_have_no_invented_http_evidence(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(database, row(1, duration_ms=None), row(2, duration_ms=0), row(3, duration_ms=17))
            inspection = await reader(database).read(query())
            assert [log.elapsed_value for log in inspection.result.logs] == [17, 0, None]
            assert all(log.elapsed_unit == "ms" and log.code is None for log in inspection.result.logs)
            assert all(log.machine_ref is None and log.service_ref is None for log in inspection.result.logs)
            assert [log.request_ref for log in inspection.result.logs] == [
                "trace-" + f"{number:032x}" for number in (3, 2, 1)
            ]
            [observation] = inspection.result.observations
            assert observation.source == "console/trace-history"
            assert observation.http_status is observation.arcgis_code is observation.duration_ms is None
            assert any("total Console operation spans" in note for note in inspection.interpretation)

    asyncio.run(run())


def test_pattern_groups_keep_different_allowlisted_operations_distinct(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(database, row(1), row(2, operation="content.detail"))
            inspection = await reader(database).read(query())
            assert len(inspection.patterns) == 2
            assert {group.message for group in inspection.patterns} == {
                "Content search: Console operation completed.",
                "Item details: Console operation completed.",
            }
            assert all(group.count == 1 for group in inspection.patterns)

    asyncio.run(run())


def test_malformed_stored_identifiers_and_states_are_omitted_without_private_output(
    isolated_operation_storage,
):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(
                database,
                row(1, id="private-subject-not-an-opaque-id"),
                row(2, status="unsafe-state"),
                row(3, duration_ms=-1),
            )
            inspection = await reader(database).read(query())
            assert [log.key for log in inspection.result.logs] == ["Console:" + f"{3:032x}"]
            assert inspection.result.logs[0].elapsed_value is None
            assert not inspection.result.complete and inspection.result.scanned == 3
            assert "private-subject-not-an-opaque-id" not in inspection.model_dump_json()
            assert "unsafe-state" not in inspection.model_dump_json()
            assert any("Malformed" in note for note in inspection.result.limitations)

    asyncio.run(run())


@pytest.mark.parametrize(
    "level,count", [("SEVERE", 1), ("WARNING", 2), ("INFO", 3), ("FINE", 3), ("VERBOSE", 3), ("DEBUG", 3)]
)
def test_level_thresholds_use_console_status_severity(isolated_operation_storage, level, count):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(database, row(1, status="failed"), row(2, status="cancelled"), row(3))
            inspection = await reader(database).read(query(level=level))
            assert len(inspection.result.logs) == count and inspection.result.scanned == 3

    asyncio.run(run())


def test_text_filters_search_only_safe_projected_words(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(database, row(1, status="failed", error_class="TLS"))
            projected = await reader(database).read(query(text="verified tls"))
            private = await reader(database).read(query(text="stored-subject-password-token-sentinel"))
            assert len(projected.result.logs) == 1 and private.result.logs == []

    asyncio.run(run())


def test_scan_is_bounded_before_diagnostic_filters_and_reports_omission(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(database, row(1, status="failed"), *(row(number) for number in range(2, 202)))
            inspection = await reader(database).read(query(level="SEVERE"))
            assert inspection.result.scanned == 200 and inspection.result.logs == []
            assert not inspection.result.complete
            assert any("additional records were omitted" in note for note in inspection.result.limitations)
            ordered = await reader(database).read(query())
            assert [log.key for log in ordered.result.logs] == [
                "Console:" + f"{number:032x}" for number in range(201, 1, -1)
            ]

    asyncio.run(run())


def test_expired_finished_history_is_withheld_before_pruning_and_running_history_is_explicit(
    isolated_operation_storage,
):
    async def run():
        async with storage(isolated_operation_storage) as database:
            old = NOW - timedelta(days=31)
            await save(
                database,
                row(1, started_at=old, finished_at=old),
                row(2, started_at=old, status="running", finished_at=None, duration_ms=None),
            )
            inspection = await reader(database).read(
                query(from_time=old - timedelta(hours=1), to_time=old + timedelta(hours=1))
            )
            assert [log.key for log in inspection.result.logs] == ["Console:" + f"{2:032x}"]
            assert not inspection.result.complete
            assert any("30 days" in note and "5000" in note for note in inspection.result.limitations)
            assert any("extends beyond" in note for note in inspection.result.limitations)

    asyncio.run(run())


def test_recorded_omitted_steps_are_explicit_even_when_level_filter_hides_trace(isolated_operation_storage):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(database, row(1, omitted_steps=3))
            inspection = await reader(database).read(query(level="SEVERE"))
            assert not inspection.result.complete and inspection.result.logs == []
            assert any("omitted request steps" in note for note in inspection.result.limitations)

    asyncio.run(run())


@pytest.mark.parametrize(
    "values",
    [
        {"machine": "private-host"},
        {"service": "private-service"},
        {"user": "private-user"},
        {"component": "PORTAL"},
        {"request_id": "a" * 31},
        {"request_id": "g" * 32},
        {"request_id": "trace-" + "a" * 32},
        {"request_id": "a" * 33},
        {"source": "Portal"},
        {"from_time": NOW - timedelta(days=91), "to_time": NOW - timedelta(days=90, hours=23)},
        {"to_time": NOW + timedelta(seconds=1)},
    ],
)
def test_console_specific_invalid_inputs_are_rejected_before_storage(values):
    class NoStorage:
        def transaction(self):
            pytest.fail("Invalid Console input opened storage.")

    async def run():
        with pytest.raises(ValueError):
            await reader(NoStorage()).read(query(**values))

    asyncio.run(run())


@pytest.mark.parametrize(
    "values",
    [
        {"from_time": NOW.replace(tzinfo=None)},
        {"from_time": NOW - timedelta(hours=25)},
        {"from_time": NOW},
        {"text": "private\x00text"},
        {"level": "invented-level"},
    ],
)
def test_internal_constructed_request_cannot_bypass_typed_bounds_before_storage(values):
    class NoStorage:
        def transaction(self):
            pytest.fail("Constructed invalid Console input opened storage.")

    async def run():
        unchecked = LogRequest.model_construct(**{**query().model_dump(), **values})
        with pytest.raises(ValidationError):
            await reader(NoStorage()).read(unchecked)

    asyncio.run(run())


def test_utc_window_bound_accounts_for_timezone_offset_transition_before_storage():
    class FallBackZone(tzinfo):
        def utcoffset(self, value):
            return timedelta(hours=2 if value.day < 8 else 1)

        def dst(self, value):
            return timedelta(0)

    class NoStorage:
        def transaction(self):
            pytest.fail("An actual 25-hour UTC window opened storage.")

    async def run():
        zone = FallBackZone()
        window = query(
            from_time=datetime(2026, 10, 7, 12, tzinfo=zone),
            to_time=datetime(2026, 10, 8, 12, tzinfo=zone),
        )
        # The shared typed model sees 24 wall-clock hours in the same zone.
        assert window.to_time - window.from_time == timedelta(hours=24)
        with pytest.raises(ValueError, match="UTC window"):
            await reader(NoStorage()).read(window)

    asyncio.run(run())


@pytest.mark.parametrize("revocation", ["signout", "idle_expiry"])
def test_revocation_inside_transaction_rolls_back_and_withholds_history(
    isolated_operation_storage, revocation
):
    async def run():
        clock = ManualClock(NOW)
        store, current, lease = signed_in(clock)

        class RevokeAfterRead(TraceRepository):
            async def window(self, session, *args, **kwargs):
                records = await super().window(session, *args, **kwargs)
                # A sentinel write proves the reader's own transaction actually rolled back.
                await session.execute(insert(traces).values(**row(999)))
                if revocation == "signout":
                    store.replace(current)
                else:
                    clock.advance(SessionStore.IDLE_SECONDS)
                return records

        async with storage(isolated_operation_storage) as database:
            await save(database, row(1))
            with pytest.raises(PortalAuthenticationError):
                await reader(database, repository=RevokeAfterRead(), confirm=lease.confirm, clock=clock).read(
                    query()
                )
            async with database.transaction() as session:
                assert (await session.execute(select(traces.c.id))).scalars().all() == [f"{1:032x}"]

    asyncio.run(run())


def test_revocation_after_response_assembly_withholds_late_result(isolated_operation_storage, monkeypatch):
    async def run():
        clock = ManualClock(NOW)
        store, current, lease = signed_in(clock)
        from app.monitoring.logs.console_logs import group_logs

        def expire_when_grouping(logs):
            store.replace(current)
            return group_logs(logs)

        monkeypatch.setattr("app.monitoring.logs.console_logs.group_logs", expire_when_grouping)
        async with storage(isolated_operation_storage) as database:
            await save(database, row(1))
            with pytest.raises(PortalAuthenticationError):
                await reader(database, confirm=lease.confirm, clock=clock).read(query())

    asyncio.run(run())


def test_session_revoked_while_storage_opens_is_rechecked_before_query(isolated_operation_storage):
    async def run():
        clock = ManualClock(NOW)
        store, current, lease = signed_in(clock)

        class NoQuery(TraceRepository):
            async def window(self, *args, **kwargs):
                pytest.fail("A session revoked while opening storage reached the query.")

        async with storage(isolated_operation_storage) as database:

            class RevokeOnOpen:
                @asynccontextmanager
                async def transaction(self):
                    async with database.transaction() as session:
                        store.replace(current)
                        yield session

            with pytest.raises(PortalAuthenticationError):
                await reader(RevokeOnOpen(), repository=NoQuery(), confirm=lease.confirm, clock=clock).read(
                    query()
                )

    asyncio.run(run())
