import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from itertools import count

import anyio

from app.clients.observer import RequestSpan
from app.core.clock import Clock
from app.operations.catalog import (
    GUIDANCE,
    STEP_NAMES,
    ErrorClass,
    classify_operation,
    classify_span,
    failure_message,
)
from app.operations.models import TraceDetail, TracesPage
from app.operations.records import Actor, RecordScope, StepRecord, TraceOutcome, new_id
from app.operations.trace_store import INTERRUPTED_SUMMARY, TraceRepository
from app.storage.database import Database, StorageUnavailable, shielded

log = logging.getLogger("portal_console.operations")
OK_MESSAGE = "Portal returned the expected response."


def _plural(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


class RequestRecorder:
    """Records each outbound Portal request of one signed-in operation as a durable step.

    Implements the client RequestObserver seam. The step is written as running before the
    request is sent and with its outcome as soon as it ends, each in its own transaction, so a
    crash keeps every finished step. Concurrent requests of one operation each get a step.
    """

    def __init__(
        self, database: Database, repository: TraceRepository, trace_id: str, clock: Clock, limit: int
    ):
        self.trace_id = trace_id
        self.requests = 0
        self.omitted = 0
        self.failures: list[StepRecord] = []
        self._database = database
        self._repository = repository
        self._clock = clock
        self._limit = limit
        self._numbers = count(1)

    @asynccontextmanager
    async def request(
        self, method: str, endpoint: str, target: str | None = None
    ) -> AsyncIterator[RequestSpan]:
        span = RequestSpan(method, endpoint, target)
        number = self.requests = next(self._numbers)
        if number > self._limit:
            self.omitted += 1
            yield span
            return
        step = StepRecord(
            id=new_id(),
            number=number,
            name=STEP_NAMES.get(span.endpoint, "Portal request"),
            status="running",
            started_at=self._clock.now(),
            method=method,
            endpoint=endpoint,
            target=target,
            message="Running.",
        )
        # Unavailable storage refuses the request before it is sent.
        await shielded(self._start(step))
        # Deliver pending cancellation before the caller can send the native request.
        await anyio.lowlevel.checkpoint()
        began = self._clock.monotonic()
        error: BaseException | None = None
        try:
            yield span
        except BaseException as caught:
            error = caught
            raise
        finally:
            await self._close(step, span, error, began)

    async def _start(self, step: StepRecord) -> None:
        async with self._database.transaction() as session:
            await self._repository.add_steps(session, self.trace_id, [step])

    async def _close(
        self, step: StepRecord, span: RequestSpan, error: BaseException | None, began: float
    ) -> None:
        error_class = classify_span(span, error)
        done = step.update(
            status="ok"
            if error_class is None
            else "cancelled"
            if error_class == ErrorClass.CANCELLED
            else "failed",
            finished_at=self._clock.now(),
            duration_ms=round((self._clock.monotonic() - began) * 1000),
            http_status=span.http_status,
            arcgis_code=span.arcgis_code,
            error_class=error_class,
            message=OK_MESSAGE
            if error_class is None
            else failure_message(error_class, span.http_status, span.arcgis_code),
            recovery=None if error_class is None else GUIDANCE[error_class][1],
        )
        if error_class is not None:
            self.failures.append(done)
        try:
            await shielded(self._save(done))
        except StorageUnavailable:
            if error is None:
                # A Portal result whose record cannot be written is not returned.
                raise
            log.warning("Trace step outcome not recorded: operation storage unavailable")

    async def _save(self, step: StepRecord) -> None:
        async with self._database.transaction() as session:
            await self._repository.save_step(session, self.trace_id, step, expected="running")


class JobTrace:
    """Durable progress of one job: planned steps are written as pending, then before and after
    each one runs, so a restart shows exactly how far the job got."""

    def __init__(self, database: Database, repository: TraceRepository, trace_id: str, clock: Clock):
        self.trace_id = trace_id
        self._database = database
        self._repository = repository
        self._clock = clock
        self._began: dict[str, float] = {}

    async def plan(self, steps: list[tuple[str, str | None, str | None]]) -> list[StepRecord]:
        records = [
            StepRecord(
                id=new_id(),
                number=number,
                name=name,
                status="pending",
                method=method,
                endpoint=endpoint,
                message="Waiting to run.",
            )
            for number, (name, method, endpoint) in enumerate(steps, start=1)
        ]
        async with self._database.transaction() as session:
            await self._repository.add_steps(session, self.trace_id, records)
        return records

    async def start(self, step: StepRecord) -> StepRecord:
        running = step.update(status="running", started_at=self._clock.now(), message="Running.")
        self._began[step.id] = self._clock.monotonic()
        await self._save(running, expected="pending")
        return running

    async def complete(
        self,
        step: StepRecord,
        *,
        error_class: ErrorClass | None,
        http_status: int | None,
        arcgis_code: int | None,
        retries: int,
        message: str,
        recovery: str | None,
    ) -> StepRecord:
        began = self._began.pop(step.id, self._clock.monotonic())
        done = step.update(
            status="ok" if error_class is None else "failed",
            finished_at=self._clock.now(),
            duration_ms=round((self._clock.monotonic() - began) * 1000),
            http_status=http_status,
            arcgis_code=arcgis_code,
            error_class=error_class,
            retries=retries,
            message=message,
            recovery=recovery,
        )
        await self._save(done, expected="running")
        return done

    async def _save(self, step: StepRecord, expected: str) -> None:
        async with self._database.transaction() as session:
            await self._repository.save_step(session, self.trace_id, step, expected)


class TraceService:
    """Actor-private operation traces: recording signed-in requests and reading history."""

    REQUEST_LEASE = timedelta(minutes=5)
    MAX_REQUEST_STEPS = 200

    def __init__(self, database: Database, repository: TraceRepository, clock: Clock, scope: RecordScope):
        self._database = database
        self._repository = repository
        self._clock = clock
        self._scope = scope

    @asynccontextmanager
    async def record_request(self, actor: Actor, operation: str) -> AsyncIterator[RequestRecorder]:
        """Record one signed-in Console read. The trace is written before any Portal request, so
        unavailable storage refuses the operation instead of running it unrecorded."""
        trace_id, started_at, began = new_id(), self._clock.now(), self._clock.monotonic()
        recorder = RequestRecorder(
            self._database, self._repository, trace_id, self._clock, self.MAX_REQUEST_STEPS
        )
        try:
            await shielded(self._start(actor, operation, trace_id, started_at))
            await anyio.lowlevel.checkpoint()
            yield recorder
        except BaseException as error:
            try:
                # Recorded even while the request is being cancelled.
                await shielded(self._finish(recorder, self._failed(error, recorder, began)))
            except StorageUnavailable:
                # The trace stays running until its lease passes; recovery then marks it interrupted.
                log.warning("Trace outcome not recorded: operation storage unavailable")
            raise
        # A result is returned only after its trace is complete.
        await shielded(self._finish(recorder, self._succeeded(recorder, began)))
        await anyio.lowlevel.checkpoint()

    async def _start(self, actor: Actor, operation: str, trace_id: str, started_at: datetime) -> None:
        async with self._database.transaction() as session:
            await self._repository.start(
                session,
                trace_id,
                actor,
                operation,
                started_at,
                lease_expires_at=started_at + self.REQUEST_LEASE,
            )

    async def page(
        self, actor: Actor, status: str | None, operation: str | None, start: int, num: int
    ) -> TracesPage:
        async with self._database.transaction() as session:
            rows, total = await self._repository.page(session, actor, status, operation, start, num)
        return TracesPage(
            traces=rows,
            total=total,
            next_start=start + len(rows) if start - 1 + len(rows) < total else -1,
            checked_at=self._clock.now(),
            scope=self._scope.describe(actor),
        )

    async def detail(self, actor: Actor, trace_id: str) -> TraceDetail | None:
        async with self._database.transaction() as session:
            # The summary and steps describe one consistent progress point while
            # parallel request writers hold the same per-trace lock.
            stored = await self._repository.owned(session, actor, trace_id, lock=True)
            steps = [] if stored is None else await self._repository.steps(session, trace_id)
        if stored is None:
            return None
        notes = [
            "Steps record Console reads against configured targets. Native database and agent reads use "
            "logical labels; HTTP fields remain unset when no HTTP exchange is recorded. Request parameters, "
            "search text, investigated usernames, credentials, and response bodies are never stored."
        ]
        if stored.omitted_steps:
            notes.append(
                f"{_plural(stored.omitted_steps, 'further Portal request')} ran but "
                f"{'was' if stored.omitted_steps == 1 else 'were'} not itemized "
                f"(limit {self.MAX_REQUEST_STEPS} steps per trace)."
            )
        if stored.summary.job_id:
            notes.append("This trace records a background job; its stored result is shown with the job.")
        if stored.error_class:
            notes.append(f"Recovery: {GUIDANCE[ErrorClass(stored.error_class)][1]}")
        return TraceDetail(trace=stored.summary, steps=steps, notes=notes, scope=self._scope.describe(actor))

    def _succeeded(self, recorder: RequestRecorder, began: float) -> TraceOutcome:
        failed = recorder.failures
        summary = f"Completed with {_plural(recorder.requests, 'Portal request')}."
        if failed:
            classes = ", ".join(sorted({step.error_class for step in failed if step.error_class}))
            summary += (
                f" {len(failed)} failed ({classes}); results that depend on them are partial or unknown."
            )
        return TraceOutcome("succeeded", summary, duration_ms=self._elapsed(began))

    def _failed(self, error: BaseException, recorder: RequestRecorder, began: float) -> TraceOutcome:
        error_class = classify_operation(error)
        if error_class == ErrorClass.INTERRUPTED:
            return TraceOutcome("interrupted", INTERRUPTED_SUMMARY, error_class, self._elapsed(began))
        detail = next(
            (step.message for step in reversed(recorder.failures) if step.error_class == error_class),
            GUIDANCE[error_class][0],
        )
        return TraceOutcome("failed", f"Failed ({error_class}). {detail}", error_class, self._elapsed(began))

    def _elapsed(self, began: float) -> int:
        return round((self._clock.monotonic() - began) * 1000)

    async def _finish(self, recorder: RequestRecorder, outcome: TraceOutcome) -> None:
        """Steps were written as they ran; this only closes any step left open and the trace."""
        async with self._database.transaction() as session:
            await self._repository.close_open_steps(
                session, recorder.trace_id, "interrupted", ErrorClass.INTERRUPTED, self._clock.now()
            )
            finished = await self._repository.finish(
                session, recorder.trace_id, outcome, self._clock.now(), recorder.omitted
            )
        if not finished:
            log.warning("Trace outcome not recorded: the trace had already been closed")
