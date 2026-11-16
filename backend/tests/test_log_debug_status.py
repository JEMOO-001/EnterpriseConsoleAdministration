"""Real isolated SQLite status evidence; no live targets or public mutation composition."""

import asyncio
from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import delete, insert, select, update

from app.clients.sharing import PortalAuthenticationError
from app.monitoring.logs.log_debug_api_models import (
    LogDebugEmptyRequest,
    LogDebugPreviewRequest,
    LogDebugPreviewResponse,
)
from app.monitoring.logs.log_debug_recovery_checks import LogDebugRecoveryChecks
from app.monitoring.logs.log_debug_status import LogDebugStatusRepository, LogDebugStatusStore
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.database import StorageUnavailable
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events
from app.storage.schema import log_debug_locks as locks
from app.storage.schema import log_debug_recovery as recovery
from app.storage.schema import log_debug_recovery_checks as checks
from tests.test_log_debug_recovery_storage import EXECUTOR, OWNER, fresh, intent, prepared
from tests.test_log_debug_storage import (
    ALICE,
    AT,
    DIRECTORY,
    PRIVATE,
    SESSION,
    TestClock,
    confirm,
    inspection,
    runtime,
)
from tests.test_log_debug_writer import environment


async def status(database, clock, action_id, *, actor=ALICE, admission=confirm):
    return await LogDebugStatusStore(database, clock=clock).status(actor, action_id, confirm=admission)


async def snapshot(database):
    async with database.transaction() as session:
        result = []
        for table in (actions, events, locks, recovery, checks):
            result.append((await session.execute(select(table))).all())
        return result


def no_private(model):
    serialized = model.model_dump_json() + repr(model)
    assert all(
        value not in serialized
        for value in (DIRECTORY, PRIVATE, SESSION, ALICE.username, "portal.example", "gis.example")
    )
    assert (
        not {"baseline", "identity", "session_ref", "username", "portal", "physical_key", "log_dir_digest"}
        & model.model_dump().keys()
    )


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_strict_preview_projection_and_status_preserve_zero_settings_without_private_facts(
    isolated_operation_storage, source
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record = await store.create_preview(ALICE, SESSION, inspection(source), confirm=confirm)
            preview = LogDebugPreviewResponse.from_private(record)
            assert preview.source == source and preview.previous_level == "OFF"
            assert preview.window_seconds == 900 and preview.requested_level == "FINE"
            assert preview.max_log_file_age_days == 0
            assert preview.max_error_reports_count == (None if source == "Portal" else 0)
            assert preview.directory_preserved and preview.restoration_required
            before = await snapshot(database)
            result = await status(database, clock, record.id)
            assert (
                result.state == "preview"
                and result.original_attempt == result.restoration_attempt == "not_started"
            )
            assert (
                result.current_level is None
                and result.evidence_code is None
                and result.restore_due_at is None
            )
            assert not result.manual_required and not result.overdue
            assert await snapshot(database) == before
            no_private(preview)
            no_private(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "model,payload",
    [
        (LogDebugPreviewRequest, {"source": "https://attacker.example"}),
        (LogDebugPreviewRequest, {"source": "Portal", "duration": 900}),
        (LogDebugPreviewRequest, {"source": "Portal", "logLevel": "FINE"}),
        (LogDebugPreviewRequest, {"source": 1}),
        (LogDebugEmptyRequest, {"token": "not-accepted"}),
    ],
)
def test_browser_models_refuse_unrecognized_fields_and_sources(model, payload):
    with pytest.raises(ValidationError):
        model.model_validate(payload)
    assert LogDebugPreviewRequest(source="Portal").source == "Portal"
    assert LogDebugEmptyRequest().model_dump() == {}


def test_reserved_and_zero_intent_abandonment_are_not_native_success(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            reserved = await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            result = await status(database, clock, preview.id)
            assert result.state == "reserved" and result.original_attempt == "not_started"
            assert result.restore_due_at == AT + timedelta(seconds=900)
            clock.at = preview.expires_at
            await store.abandon_reservation(reserved, portal=ALICE.portal)
            result = await status(database, clock, preview.id)
            assert result.state == "not_applied" and result.current_level is None
            assert result.evidence_code is None and not result.manual_required and not result.overdue
            assert result.original_attempt == result.restoration_attempt == "not_started"

    asyncio.run(run())


def test_unrecorded_original_is_pending_until_overdue_without_changing_its_journal(
    isolated_operation_storage,
):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            capture = inspection()
            preview = await store.create_preview(ALICE, SESSION, capture, confirm=confirm)
            record = await store.reserve(ALICE, preview.id, SESSION, capture, confirm=confirm)
            await store.begin_dispatch(ALICE, record.id, SESSION, capture, confirm=confirm)
            before = await snapshot(database)
            pending = await status(database, clock, record.id)
            assert pending.state == "dispatching" and pending.original_attempt == "unrecorded"
            assert not pending.manual_required and not pending.overdue
            assert pending.current_level is None and pending.evidence_code is None
            clock.at = record.restore_due_at
            overdue = await status(database, clock, record.id)
            assert overdue.state == "dispatching" and overdue.original_attempt == "unrecorded"
            assert overdue.manual_required and overdue.overdue
            assert overdue.current_level is None and overdue.evidence_code is None
            assert await snapshot(database) == before

    asyncio.run(run())


def test_stage_timestamp_is_sampled_after_waiting_sql_admission(isolated_operation_storage):
    async def run():
        async with prepared(isolated_operation_storage) as (database, store, _, clock, record):
            entered, release = asyncio.Event(), asyncio.Event()

            async def read_stages():
                async with database.transaction() as session:

                    class WaitingRead:
                        async def execute(self, statement):
                            entered.set()
                            await release.wait()
                            return await session.execute(statement)

                    return await LogDebugStatusRepository()._stages(WaitingRead(), record, clock.now)

            task = asyncio.create_task(read_stages())
            try:
                await asyncio.wait_for(entered.wait(), 2)
                clock.at += timedelta(seconds=1)
                progress = await LogDebugRecoveryChecks(database, clock=clock).record_check_failure(
                    record, "timeout"
                )
                release.set()
                stages = await asyncio.wait_for(task, 2)
                assert stages["restore_check_failed"].last == clock.at
                assert await store.owned(ALICE, record.id, confirm=confirm) == record
                projected = await status(database, clock, record.id)
                assert (
                    projected.recovery_failure_count == 1
                    and projected.next_check_at == progress.next_check_at
                )
                assert not projected.manual_required
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["reported", "refused", "unknown"])
def test_fine_evidence_preserves_original_attempt_certainty_and_baseline_uncertainty(
    isolated_operation_storage, outcome
):
    async def run():
        async with prepared(isolated_operation_storage, outcome=outcome) as (
            database,
            store,
            _,
            clock,
            record,
        ):
            await store.reconcile(ALICE, record.id, record.version, fresh(record, clock), confirm=confirm)
            result = await status(database, clock, record.id)
            assert result.state == "active" and result.current_level == "FINE"
            assert result.evidence_code == "fine_confirmed" and result.evidence_at == clock.at
            assert result.original_attempt == outcome and result.restoration_attempt == "not_started"
            assert result.manual_required == (outcome != "reported") and result.overdue
            current = await store.owned(ALICE, record.id, confirm=confirm)
            clock.at += timedelta(seconds=1)
            await store.reconcile(
                ALICE, record.id, current.version, fresh(record, clock, level="OFF"), confirm=confirm
            )
            result = await status(database, clock, record.id)
            assert result.current_level == "OFF"
            assert result.state == ("needs_recheck" if outcome == "unknown" else "restored")
            assert result.manual_required == (outcome == "unknown")
            no_private(result)

    asyncio.run(run())


@pytest.mark.parametrize("changes", [{"logLevel": "INFO"}, {"maxLogFileAge": 4}])
def test_generic_conflict_keeps_unpersisted_current_level_unknown(isolated_operation_storage, changes):
    async def run():
        async with prepared(isolated_operation_storage) as (database, store, _, clock, record):
            await store.reconcile(
                ALICE, record.id, record.version, fresh(record, clock, changes=changes), confirm=confirm
            )
            result = await status(database, clock, record.id)
            assert result.state == "conflict" and result.manual_required and result.current_level is None
            assert result.evidence_code == (
                "level_conflict" if "logLevel" in changes else "settings_conflict"
            )

    asyncio.run(run())


@pytest.mark.parametrize("outcome", [None, "reported", "refused", "unknown"])
def test_restoration_intent_and_outcomes_are_distinct_from_current_native_evidence(
    isolated_operation_storage, outcome
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, store, recover, clock, record):
            _, receipt = await intent(recover, record, clock)
            result = await status(database, clock, record.id)
            assert result.state == "restoring" and result.restoration_attempt == "unrecorded"
            assert result.manual_required and result.current_level is None
            if outcome is not None:
                clock.at += timedelta(seconds=1)
                current = await recover.record_restore(receipt, outcome)
                result = await status(database, clock, record.id)
                assert result.state == "restore_recheck" and result.restoration_attempt == outcome
                assert result.current_level is None and result.manual_required == (outcome == "unknown")
                clock.at += timedelta(seconds=1)
                await store.reconcile(
                    ALICE, record.id, current.version, fresh(record, clock, level="OFF"), confirm=confirm
                )
                result = await status(database, clock, record.id)
                assert result.state == ("needs_recheck" if outcome == "unknown" else "restored")
                assert result.restoration_attempt == outcome and result.manual_required == (
                    outcome == "unknown"
                )
                assert result.current_level == "OFF"
                no_private(result)

    asyncio.run(run())


def test_backoff_and_manual_block_are_safe_stored_observations_and_status_is_read_only(
    isolated_operation_storage,
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, _, clock, record):
            scheduler = LogDebugRecoveryChecks(database, clock=clock)
            first = await scheduler.record_check_failure(record, "timeout")
            result = await status(database, clock, record.id)
            assert result.recovery_failure_count == 1 and result.next_check_at == first.next_check_at
            assert result.recovery_block_reason is None and not result.manual_required
            clock.at = first.next_check_at
            await scheduler.record_check_failure(record, "authority_unverified")
            before = await snapshot(database)
            result = await status(database, clock, record.id)
            assert result.recovery_failure_count == 2 and result.next_check_at is None
            assert result.recovery_block_reason == "authority_unverified" and result.manual_required
            assert await snapshot(database) == before
            no_private(result)

    asyncio.run(run())


def test_fine_recheck_after_timeout_exposes_stale_budget_as_attention_not_an_actionable_retry(
    isolated_operation_storage,
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, store, recover, clock, record):
            scheduler = LogDebugRecoveryChecks(database, clock=clock)
            progress = await scheduler.record_check_failure(record, "timeout")
            clock.at += timedelta(seconds=1)
            await store.reconcile(ALICE, record.id, record.version, fresh(record, clock), confirm=confirm)
            current = await store.owned(ALICE, record.id, confirm=confirm)
            assert current.version > progress.action_version and current.state == "active"
            before = await snapshot(database)
            result = await status(database, clock, record.id)
            assert result.original_attempt == "reported" and result.current_level == "FINE"
            assert result.manual_required and result.next_check_at is None
            assert result.recovery_failure_count == 1 and result.recovery_block_reason is None
            assert await snapshot(database) == before
            clock.at = progress.next_check_at
            assert (await scheduler.due(ALICE.portal, cutoff=clock.at)).items == ()
            with pytest.raises(OperationsError) as error:
                await recover.claim(current, OWNER, EXECUTOR, confirm=confirm)
            assert error.value.code == "LOG_DEBUG_RECOVERY_CHECK_CHANGED"
            assert await snapshot(database) == before
            assert (await status(database, clock, record.id)).next_check_at is None

    asyncio.run(run())


@pytest.mark.parametrize("outcome", ["reported", "refused"])
def test_settled_restoration_keeps_older_backoff_actionable_for_read_only_recheck(
    isolated_operation_storage,
    outcome,
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, recover, clock, record):
            scheduler = LogDebugRecoveryChecks(database, clock=clock)
            progress = await scheduler.record_check_failure(record, "timeout")
            clock.at = progress.next_check_at
            _, receipt = await intent(recover, record, clock)
            clock.at += timedelta(seconds=1)
            current = await recover.record_restore(receipt, outcome)
            assert current.version > progress.action_version
            before = await snapshot(database)
            result = await status(database, clock, record.id)
            assert result.state == "restore_recheck" and result.restoration_attempt == outcome
            assert not result.manual_required and result.next_check_at == progress.next_check_at
            assert result.recovery_failure_count == 1 and result.recovery_block_reason is None
            page = await scheduler.due(ALICE.portal, cutoff=clock.at)
            assert len(page.items) == 1 and page.items[0].mode == "recheck"
            assert page.items[0].record == current
            assert await snapshot(database) == before

    asyncio.run(run())


def test_unknown_fine_evidence_survives_rechecks_and_database_reopen_without_becoming_permission(
    isolated_operation_storage,
):
    async def run():
        async with prepared(isolated_operation_storage, outcome="unknown") as (
            database,
            store,
            _,
            clock,
            record,
        ):
            for _ in range(4):
                await store.reconcile(ALICE, record.id, record.version, fresh(record, clock), confirm=confirm)
                record = await store.owned(ALICE, record.id, confirm=confirm)
                clock.at += timedelta(seconds=1)
            expected = await status(database, clock, record.id)
        async with runtime(isolated_operation_storage) as (database, _, clock):
            clock.at = record.updated_at + timedelta(seconds=1)
            before = await snapshot(database)
            result = await status(database, clock, record.id)
            assert result == expected and result.state == "active" and result.current_level == "FINE"
            assert result.original_attempt == "unknown" and result.manual_required
            assert await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize("delta,overdue", [(-1, False), (0, True), (1, True)])
def test_overdue_uses_exact_fixed_deadline(isolated_operation_storage, delta, overdue):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, _, clock, record):
            clock.at = record.restore_due_at + timedelta(seconds=delta)
            result = await status(database, clock, record.id)
            assert result.overdue is overdue and result.original_attempt == "reported"

    asyncio.run(run())


@pytest.mark.parametrize(
    "actor,action_id",
    [
        (Actor(ALICE.portal, "Alice"), None),
        (Actor(ALICE.portal, "bob"), None),
        (Actor("https://another.example/portal", "alice"), None),
        (ALICE, "bad-id"),
        (ALICE, "f" * 32),
    ],
)
def test_owner_scope_case_tenant_and_ids_share_safe_not_found(isolated_operation_storage, actor, action_id):
    async def run():
        async with runtime(isolated_operation_storage) as (database, store, clock):
            record = await store.create_preview(ALICE, SESSION, inspection(), confirm=confirm)
            with pytest.raises(OperationsError) as error:
                await status(database, clock, action_id or record.id, actor=actor)
            assert error.value.code == "NOT_FOUND"

    asyncio.run(run())


def test_ending_admission_during_storage_withholds_the_result_without_writing(
    isolated_operation_storage, monkeypatch
):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, _, clock, record):
            live = True
            original = LogDebugStatusRepository.status

            async def ends(self, *args, **kwargs):
                nonlocal live
                result = await original(self, *args, **kwargs)
                live = False
                return result

            def admission():
                if not live:
                    raise PortalAuthenticationError()

            monkeypatch.setattr(LogDebugStatusRepository, "status", ends)
            before = await snapshot(database)
            with pytest.raises(PortalAuthenticationError):
                await status(database, clock, record.id, admission=admission)
            assert await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize(
    "damage",
    [
        "duplicate_outcome",
        "unknown_stage",
        "missing_lock",
        "wrong_version",
        "future_check",
        "missing_intent",
        "wrong_executor",
    ],
)
def test_contradictory_stored_facts_refuse_a_safe_projection(isolated_operation_storage, damage):
    async def run():
        async with prepared(isolated_operation_storage) as (database, _, recover, clock, record):
            if damage == "wrong_executor":
                await intent(recover, record, clock)
            async with database.transaction() as session:
                if damage in ("duplicate_outcome", "unknown_stage"):
                    await session.execute(
                        insert(events).values(
                            id=new_id(),
                            action_id=record.id,
                            stage="reported" if damage == "duplicate_outcome" else "unsafe-stage",
                            created_at=clock.at,
                        )
                    )
                elif damage == "missing_lock":
                    await session.execute(delete(locks).where(locks.c.action_id == record.id))
                elif damage == "wrong_version":
                    await session.execute(update(actions).where(actions.c.id == record.id).values(version=99))
                elif damage == "future_check":
                    await session.execute(
                        insert(checks).values(
                            action_id=record.id,
                            failure_count=1,
                            next_check_at=clock.at + timedelta(minutes=2),
                            block_reason=None,
                            action_version=record.version + 1,
                            updated_at=clock.at,
                        )
                    )
                elif damage == "missing_intent":
                    await session.execute(
                        delete(events).where(events.c.action_id == record.id, events.c.stage == "dispatching")
                    )
                else:
                    await session.execute(
                        update(events)
                        .where(events.c.action_id == record.id, events.c.stage == "restore_dispatching")
                        .values(executor="different-admin")
                    )
            before = await snapshot(database)
            with pytest.raises(StorageUnavailable) as error:
                await status(database, clock, record.id)
            assert PRIVATE not in str(error.value) and await snapshot(database) == before

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_real_fixed_writer_outcome_is_projected_without_another_native_request(
    isolated_operation_storage, source
):
    async def run():
        async with environment(isolated_operation_storage, source) as (
            database,
            _,
            capture,
            preview,
            _,
            upstream,
            writer,
            options,
            _,
            _,
        ):
            await writer.apply(preview.id, capture, **options)
            before = await snapshot(database)
            result = await status(database, TestClock(), preview.id)
            assert result.original_attempt == "reported" and result.state == "needs_recheck"
            assert result.current_level is None and result.evidence_at is None
            assert len(upstream.requests) == 1 and await snapshot(database) == before
            no_private(result)

    asyncio.run(run())
