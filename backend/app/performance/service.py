"""Private performance evidence from one consistent owned storage snapshot."""

import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.operations.catalog import Operation
from app.operations.models import TraceDetail
from app.operations.policy import not_found
from app.operations.records import Actor
from app.operations.trace_store import TraceRepository
from app.performance.diagnosis import UNKNOWN_PHASE_LIMITATION, PerformanceDiagnoser
from app.performance.models import PerformanceDiagnosis
from app.performance.probe_models import PROBE_OPERATIONS, PerformanceProbeResult
from app.performance.probe_storage import ProbeStorage
from app.performance.repository import PerformanceRepository
from app.storage.database import Database, shielded


class PerformanceService:
    def __init__(
        self,
        database: Database,
        traces: TraceRepository,
        diagnoser: PerformanceDiagnoser,
        clock: Clock,
        retention_days: int = 30,
    ) -> None:
        if type(retention_days) is not int or not 1 <= retention_days <= 365:
            raise ValueError("Performance history requires the configured trace retention policy.")
        self._database, self._traces, self._diagnoser, self._clock = database, traces, diagnoser, clock
        self._retention_days = retention_days
        self._repository = PerformanceRepository()
        self._probes = ProbeStorage()

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        transaction = self._database.transaction()
        session = await transaction.__aenter__()
        error: BaseException | None = None
        try:
            yield session
        except BaseException as caught:
            error = caught
            raise
        finally:
            # Starlette's cancelled anyio scope repeatedly interrupts ordinary
            # rollback/close awaits. Protect only bounded transaction completion,
            # while propagating the original cancellation after cleanup.
            await shielded(
                transaction.__aexit__(
                    None if error is None else type(error),
                    error,
                    None if error is None else error.__traceback__,
                )
            )

    async def store_probe(
        self,
        actor: Actor,
        trace_id: str,
        result: PerformanceProbeResult,
        *,
        confirm: Callable[[], None],
    ) -> None:
        confirm()
        if not isinstance(trace_id, str) or re.fullmatch(r"[a-f0-9]{32}", trace_id) is None:
            raise not_found()
        async with self._transaction() as session:
            confirm()
            stored = await self._traces.owned(session, actor, trace_id, lock=True)
            confirm()
            if stored is None or stored.summary.status != "running":
                raise not_found()
            await self._probes.write(session, trace_id, stored.summary.operation, result)
            confirm()
        confirm()

    async def read(self, actor: Actor, trace_id: str, *, confirm: Callable[[], None]) -> PerformanceDiagnosis:
        confirm()
        if not isinstance(trace_id, str) or re.fullmatch(r"[a-f0-9]{32}", trace_id) is None:
            raise not_found()
        cutoff = self._clock.now() - timedelta(days=self._retention_days)
        async with self._transaction() as session:
            confirm()
            # Shared per-trace locking matches the existing trace-detail reader.
            # Never inspect steps or baseline history before this owned lookup.
            stored = await self._traces.owned(session, actor, trace_id, lock=True)
            confirm()
            if stored is None or (
                stored.summary.status != "running"
                and stored.summary.finished_at is not None
                and stored.summary.finished_at < cutoff
            ):
                raise not_found()
            probe = (
                await self._probes.read(session, trace_id, stored.summary.operation)
                if stored.summary.operation in PROBE_OPERATIONS.values()
                else None
            )
            confirm()
            steps = await self._repository.steps(session, trace_id)
            confirm()
            # Operation names and configured aliases do not establish a stable physical target.
            candidates = (
                []
                if stored.summary.operation
                in (
                    Operation.PERFORMANCE_SERVER_INFORMATION,
                    Operation.PERFORMANCE_SERVICE_EMPTY_COUNT,
                    Operation.PERFORMANCE_OBSERVED_SERVICE_QUERY,
                )
                else await self._repository.baseline(session, actor, stored.summary, cutoff)
            )
            confirm()
            detail = TraceDetail(
                trace=stored.summary,
                steps=steps,
                notes=[],
                scope="Private recorded Console operation evidence.",
            )
            diagnosis = self._diagnoser.diagnose(detail, candidates, omitted_steps=stored.omitted_steps)
            limitations = list(diagnosis.limitations)
            if stored.summary.operation in (
                Operation.PERFORMANCE_SERVER_INFORMATION,
                Operation.PERFORMANCE_SERVICE_EMPTY_COUNT,
                Operation.PERFORMANCE_OBSERVED_SERVICE_QUERY,
            ):
                limitations.append(
                    "Configured Server probe comparisons are unavailable because retained operation history does not establish an exact physical-target cohort; aliases or operation names alone cannot supply that proof."
                )
            if probe is not None:
                limitations = [note for note in limitations if note != UNKNOWN_PHASE_LIMITATION]
                limitations.append(
                    "Only the retained fixed probe's displayed native transport intervals are measured; missing or incomplete phases remain unknown. Separate DNS and TCP, pure TTFB, infrastructure overhead, service execution and database durations are not established."
                )
            diagnosis = diagnosis.model_copy(
                update={
                    "probe": probe,
                    "limitations": [
                        *limitations,
                        f"Finished trace history is limited to {self._retention_days} days by completion time and existing account row caps; at most 200 prior candidates and 500 recorded steps are read.",
                    ],
                }
            )
            confirm()
        # Transaction completion may wait after the projection was checked.
        confirm()
        return diagnosis
