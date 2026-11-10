"""Crash-recovered native edit traces keep uncertainty guidance without native replay."""

import asyncio
from datetime import timedelta

from app.operations.catalog import GUIDANCE, LOG_DEBUG_RECOVERY, STEP_NAMES, ErrorClass, Operation
from app.operations.records import RecordScope, StepRecord
from app.operations.trace_store import TraceRepository
from app.operations.traces import TraceService
from tests.test_log_debug_storage import ALICE, runtime


def test_expired_native_edit_traces_preserve_safe_guidance_and_finished_steps(isolated_operation_storage):
    async def run():
        async with runtime(isolated_operation_storage) as (database, _, clock):
            repository = TraceRepository()
            service = TraceService(database, repository, clock, RecordScope("Synthetic temporary storage"))
            cases = (
                ("a" * 32, "portaladmin/logs/settings/edit", "running"),
                ("b" * 32, "serveradmin/logs/settings/edit", "running"),
                ("c" * 32, "portaladmin/logs/settings", "running"),
                ("d" * 32, "portaladmin/logs/settings/edit", "ok"),
            )
            async with database.transaction() as session:
                for index, (trace_id, endpoint, state) in enumerate(cases, 1):
                    edit = endpoint.endswith("/edit")
                    await repository.start(
                        session,
                        trace_id,
                        ALICE,
                        Operation.LOG_DEBUG_APPLY if edit else Operation.MONITORING_LOG_SETTINGS,
                        clock.now(),
                        lease_expires_at=clock.now() + timedelta(seconds=1),
                    )
                    await repository.add_steps(
                        session,
                        trace_id,
                        [
                            StepRecord(
                                id=str(index) * 32,
                                number=1,
                                name=STEP_NAMES[endpoint],
                                status=state,
                                started_at=clock.now(),
                                finished_at=clock.now() if state == "ok" else None,
                                method="POST" if edit else "GET",
                                endpoint=endpoint,
                                message="Reported." if state == "ok" else "Running.",
                            )
                        ],
                    )
            clock.at += timedelta(seconds=2)
            async with database.transaction() as session:
                assert await repository.interrupt_expired(session, ALICE.portal, clock.now(), 4) == 4
            async with database.transaction() as session:
                assert await repository.interrupt_expired(session, ALICE.portal, clock.now(), 4) == 0
            for trace_id, endpoint, state in cases:
                detail = await service.detail(ALICE, trace_id)
                assert detail is not None and detail.trace.status == "interrupted"
                [step] = detail.steps
                if state == "ok":
                    assert step.status == "ok" and step.recovery is None and step.message == "Reported."
                elif endpoint.endswith("/edit"):
                    assert step.status == "interrupted" and step.recovery == LOG_DEBUG_RECOVERY
                    assert "read-only work is safe to run again" not in detail.model_dump_json()
                    assert any("does not prove" in note for note in detail.notes)
                else:
                    assert step.status == "interrupted"
                    assert step.recovery == GUIDANCE[ErrorClass.INTERRUPTED][1]

    asyncio.run(run())
