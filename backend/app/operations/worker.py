"""The Console worker: executes durable jobs and dispatches due schedules.

APScheduler only provides the in-process tick that calls `pump`; jobs, schedules, leases, and
results live in operation storage, so they survive restarts and are shared by competing workers.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Literal, Protocol

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.operations.catalog import GUIDANCE, ErrorClass, classify_operation
from app.operations.job_store import JobRepository, RetentionLog, ScheduleRepository, lock_admission
from app.operations.policy import AUTOMATIC_ATTEMPTS, admission
from app.operations.records import Actor, JobRecord, TraceOutcome, new_id
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace
from app.storage.database import Database, StorageUnavailable, shielded

log = logging.getLogger("enterprise_console.worker")
Checkpoint = Callable[[], Awaitable[None]]
StopReason = Literal["cancel", "shutdown", "lease_lost"]


class JobCancelled(Exception):
    """Raised at a checkpoint when cancellation was requested through storage."""


@dataclass(frozen=True)
class JobOutcome:
    status: Literal["succeeded", "failed", "cancelled", "interrupted"]
    message: str
    error_class: str | None = None
    # Allowlisted JSON, already bounded by the handler.
    result: str | None = None


class JobHandler(Protocol):
    kind: str
    # True only for work that is safe to run again after an uncertain interruption.
    replay_safe: bool
    timeout_seconds: float

    async def run(self, job: JobRecord, trace: JobTrace, checkpoint: Checkpoint) -> JobOutcome: ...


@dataclass(frozen=True)
class WorkerTiming:
    tick_seconds: float = 5
    lease_seconds: float = 30
    heartbeat_seconds: float = 10
    shutdown_seconds: float = 10
    concurrency: int = 2
    prune_seconds: float = 3600


@dataclass(frozen=True)
class RetentionPolicy:
    days: int = 30
    traces_per_actor: int = 5000

    def describe(self) -> str:
        return (
            f"Finished traces and jobs older than {self.days} days are deleted, and at most "
            f"{self.traces_per_actor} finished traces are kept per operator."
        )


STOPPED = {
    "cancel": JobOutcome("cancelled", "Cancelled by the operator while running.", ErrorClass.CANCELLED),
    "shutdown": JobOutcome(
        "interrupted", "Interrupted: the Console stopped while this job was running.", ErrorClass.INTERRUPTED
    ),
}


class Worker:
    PUMP_JOB = "console-worker-pump"
    BATCH = 20
    FINISH_SECONDS = 5

    def __init__(
        self,
        database: Database,
        jobs: JobRepository,
        schedules: ScheduleRepository,
        traces: TraceRepository,
        retention_log: RetentionLog,
        handlers: Mapping[str, JobHandler],
        clock: Clock,
        *,
        portal: str,
        enabled: bool,
        timing: WorkerTiming = WorkerTiming(),  # noqa: B008  # frozen dataclass; the shared default is immutable
        retention: RetentionPolicy = RetentionPolicy(),  # noqa: B008  # frozen dataclass; the shared default is immutable
        retention_hooks: tuple[Callable[[AsyncSession, str, datetime], Awaitable[None]], ...] = (),
    ):
        self.instance = new_id()
        self._database = database
        self._jobs = jobs
        self._schedules = schedules
        self._traces = traces
        self._retention_log = retention_log
        self._handlers = dict(handlers)
        self._clock = clock
        self._portal = portal
        self._enabled = enabled
        self._timing = timing
        self._retention = retention
        self._retention_hooks = retention_hooks
        self._tasks: dict[str, asyncio.Task] = {}
        self._stop_reasons: dict[str, StopReason] = {}
        self._finishing: set[str] = set()
        self._scheduler: AsyncIOScheduler | None = None
        self._pump_lock = asyncio.Lock()
        self._wake_pending = False
        self._stopping = False
        self._next_prune = 0.0

    @property
    def kinds(self) -> frozenset[str]:
        return frozenset(self._handlers)

    def authorize(self, actor: Actor, kind: str) -> None:
        handler = self._handlers.get(kind)
        authorize = getattr(handler, "authorize", None)
        if authorize is not None:
            authorize(actor)

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def running(self) -> bool:
        return self._scheduler is not None and not self._stopping

    @property
    def active_jobs(self) -> frozenset[str]:
        return frozenset(self._tasks)

    async def start(self) -> None:
        """Begin automatic ticks; does nothing when disabled (tests and maintenance use `pump`)."""
        if not self._enabled or self._scheduler is not None:
            return
        self._stopping = False
        scheduler = AsyncIOScheduler(event_loop=asyncio.get_running_loop(), timezone=UTC)
        scheduler.add_job(
            self.pump,
            IntervalTrigger(seconds=self._timing.tick_seconds, timezone=UTC),
            id=self.PUMP_JOB,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=max(1, round(self._timing.tick_seconds)),
            next_run_time=datetime.now(UTC),
        )
        scheduler.start()
        self._scheduler = scheduler

    def wake(self) -> None:
        """Run a tick soon, for example after a job was queued."""
        self._wake_pending = True
        if self.running and not self._pump_lock.locked():
            self._scheduler.modify_job(self.PUMP_JOB, next_run_time=datetime.now(UTC))

    async def stop(self) -> None:
        """Stop ticking and end this process's jobs before storage closes.

        Each running job is cancelled once and records `interrupted` (its outcome write is shielded
        and deadline-bounded). Any task still running after `shutdown_seconds` is cancelled again,
        which also interrupts that write, and awaited; lease recovery then records the interruption.
        No job or heartbeat task outlives this call.
        """
        self._stopping = True
        async with self._pump_lock:
            if self._scheduler is not None:
                self._scheduler.shutdown(wait=False)
                self._scheduler = None
        tasks = list(self._tasks.values())
        for job_id in list(self._tasks):
            self._stop(job_id, "shutdown")
        if not tasks:
            return
        _, pending = await asyncio.wait(tasks, timeout=self._timing.shutdown_seconds)
        if pending:
            log.warning("Worker forcing %d job task(s) to stop", len(pending))
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

    def cancel_running(self, job_id: str) -> None:
        """Interrupt a job running in this process right away; others see the stored request."""
        self._stop(job_id, "cancel")

    def _stop(self, job_id: str, reason: StopReason) -> None:
        # Cancel a job task at most once, and never while it records its outcome: a native
        # cancellation would interrupt that shielded write.
        task = self._tasks.get(job_id)
        if task is not None and job_id not in self._stop_reasons and job_id not in self._finishing:
            self._stop_reasons[job_id] = reason
            task.cancel()

    async def pump(self) -> None:
        """One tick: recover expired leases, dispatch due schedules, then claim queued jobs."""
        async with self._pump_lock:
            while not self._stopping:
                self._wake_pending = False
                try:
                    now = self._clock.now()
                    await self._recover(now)
                    await self._dispatch(now)
                    await self._claim(now)
                    await self._prune(now)
                except StorageUnavailable:
                    log.warning("Worker tick skipped: operation storage unavailable")
                    return
                if not self._wake_pending:
                    return

    async def _recover(self, now: datetime) -> None:
        """Close work whose owner stopped: expired request traces and jobs whose lease passed.
        Finished steps keep their evidence; only replay-safe jobs get a new attempt."""
        async with self._database.transaction() as session:
            await self._traces.interrupt_expired(session, self._portal, now, self.BATCH)
            expired = await self._jobs.expired(session, self._portal, now, self.BATCH)
        for job in expired:
            async with self._database.transaction() as session:
                # The admission gate comes first in every transaction that takes it.
                await lock_admission(session)
                message = "Interrupted: the worker running this job stopped renewing its lease."
                if not await self._jobs.interrupt(session, job, now, message):
                    continue
                if job.trace_id:
                    outcome = TraceOutcome("interrupted", message, ErrorClass.INTERRUPTED)
                    await self._traces.close_open_steps(
                        session, job.trace_id, "interrupted", ErrorClass.INTERRUPTED, now
                    )
                    await self._traces.finish(session, job.trace_id, outcome, now)
                await self._requeue(session, job, now)
            log.info("Recovered an interrupted %s job", job.kind)

    async def _requeue(self, session: AsyncSession, job: JobRecord, now: datetime) -> bool:
        """Interrupted work runs again as a new attempt only when its handler is replay-safe;
        the interrupted attempt and its trace stay in history."""
        handler = self._handlers.get(job.kind)
        if handler is None or not handler.replay_safe or job.attempt >= AUTOMATIC_ATTEMPTS:
            return False
        # interrupt() already holds this job's write lock. Read the current flag,
        # not the expired snapshot: cancellation can commit while recovery waits
        # for admission, and must prevent a replacement run in this transaction.
        if await self._jobs.cancel_requested(session, job.id):
            return False
        if await admission(session, self._jobs, job.actor) is not None:
            return False
        retry = JobRecord(
            id=new_id(),
            kind=job.kind,
            actor=job.actor,
            status="pending",
            created_at=now,
            updated_at=now,
            attempt=job.attempt + 1,
            retry_of=job.id,
            schedule_id=job.schedule_id,
            message=f"Queued automatically as attempt {job.attempt + 1} after an interruption.",
        )
        await self._jobs.insert(session, retry)
        return True

    async def _dispatch(self, now: datetime) -> None:
        async with self._database.transaction() as session:
            due = await self._schedules.due(session, self._portal, now, self.BATCH)
        for schedule in due:
            if schedule.kind not in self._handlers:
                continue
            interval = timedelta(seconds=schedule.interval_seconds)
            # Missed occurrences while the Console was stopped are coalesced into one run.
            next_run = max(schedule.next_run_at + interval, now + interval)
            async with self._database.transaction() as session:
                # The admission gate comes first in every transaction that takes it.
                await lock_admission(session)
                if not await self._schedules.advance(session, schedule, next_run, now):
                    continue
                if await self._jobs.schedule_active(session, schedule.id):
                    log.info("Skipped a scheduled run: the previous run has not finished")
                    continue
                if await admission(session, self._jobs, schedule.actor) is not None:
                    log.info("Skipped a scheduled run: job limits reached")
                    continue
                job = JobRecord(
                    id=new_id(),
                    kind=schedule.kind,
                    actor=schedule.actor,
                    status="pending",
                    created_at=now,
                    updated_at=now,
                    schedule_id=schedule.id,
                    scheduled_for=schedule.next_run_at,
                    message="Queued by schedule.",
                )
                await self._jobs.insert(session, job)
                await self._schedules.record_job(session, schedule.id, job.id)

    async def _claim(self, now: datetime) -> None:
        capacity = self._timing.concurrency - len(self._tasks)
        if capacity <= 0:
            return
        async with self._database.transaction() as session:
            candidates = await self._jobs.pending_ids(session, self._portal, self.kinds, capacity * 4)
        for job_id in candidates:
            if len(self._tasks) >= self._timing.concurrency or self._stopping:
                return
            async with self._database.transaction() as session:
                lease_until = now + timedelta(seconds=self._timing.lease_seconds)
                job = await self._jobs.claim(session, job_id, self.instance, now, lease_until)
                if job is None:
                    # Another worker claimed it first.
                    continue
                trace_id = new_id()
                await self._traces.start(session, trace_id, job.actor, f"jobs.{job.kind}", now, job_id=job.id)
                await self._jobs.attach_trace(session, job.id, trace_id)
            self._spawn(replace(job, trace_id=trace_id))

    def _spawn(self, job: JobRecord) -> None:
        task = asyncio.create_task(self._execute(job), name=f"console-job-{job.id}")
        self._tasks[job.id] = task
        task.add_done_callback(lambda _, job_id=job.id: self._forget(job_id))

    def _forget(self, job_id: str) -> None:
        self._tasks.pop(job_id, None)
        self._stop_reasons.pop(job_id, None)
        self._finishing.discard(job_id)

    async def _execute(self, job: JobRecord) -> None:
        handler = self._handlers[job.kind]
        trace = JobTrace(self._database, self._traces, job.trace_id, self._clock)
        began = self._clock.monotonic()
        task = asyncio.current_task()
        # Owned by this task: always cancelled and awaited before it ends.
        heartbeat = asyncio.create_task(self._heartbeat(job.id), name=f"console-job-heartbeat-{job.id}")
        outcome: JobOutcome | None
        deadline = asyncio.timeout(handler.timeout_seconds)
        try:
            async with deadline:
                outcome = await handler.run(job, trace, partial(self._checkpoint, job.id))
        except asyncio.CancelledError:
            # This task was cancelled deliberately (operator, shutdown, or lost lease); record why.
            task.uncancel()
            outcome = STOPPED.get(self._stop_reasons.get(job.id, "shutdown"))
        except JobCancelled:
            outcome = STOPPED["cancel"]
        except StorageUnavailable:
            # Progress cannot be written; the lease expires and recovery records the interruption.
            outcome = None
        except Exception as error:
            if isinstance(error, TimeoutError) and deadline.expired():
                outcome = JobOutcome(
                    "failed",
                    f"The job exceeded its time budget of {handler.timeout_seconds:g} seconds.",
                    ErrorClass.TIMEOUT,
                )
            else:
                log.error("Console job failed: %s", type(error).__name__)
                error_class = classify_operation(error)
                outcome = JobOutcome("failed", GUIDANCE[error_class][0], error_class)
        finally:
            heartbeat.cancel()
            with suppress(asyncio.CancelledError):
                await heartbeat
        if outcome is None:
            return
        # A finishing task is never cancelled for shutdown; its write is bounded by the deadline.
        self._finishing.add(job.id)
        try:
            await shielded(self._finish(job, outcome, began), self.FINISH_SECONDS)
        except StorageUnavailable:
            log.warning("Job outcome not recorded: operation storage unavailable")

    async def _finish(self, job: JobRecord, outcome: JobOutcome, began: float) -> None:
        now = self._clock.now()
        open_steps = {"cancelled": "cancelled", "interrupted": "interrupted"}.get(outcome.status, "failed")
        requeued = False
        async with self._database.transaction() as session:
            if outcome.status == "interrupted":
                await lock_admission(session)
            finished = await self._jobs.finish(
                session,
                job.id,
                self.instance,
                outcome.status,
                now,
                outcome.message,
                outcome.error_class,
                outcome.result,
            )
            if finished:
                duration = round((self._clock.monotonic() - began) * 1000)
                trace_outcome = TraceOutcome(outcome.status, outcome.message, outcome.error_class, duration)
                await self._traces.close_open_steps(
                    session,
                    job.trace_id,
                    open_steps,
                    ErrorClass(outcome.error_class or "CONSOLE_INTERNAL"),
                    now,
                )
                await self._traces.finish(session, job.trace_id, trace_outcome, now)
                if outcome.status == "interrupted":
                    requeued = await self._requeue(session, job, now)
        if not finished:
            # Recovery or another owner already recorded a newer state; it is never overwritten.
            log.info("Job outcome not recorded: this worker no longer holds the lease")
        if requeued:
            self.wake()

    async def _heartbeat(self, job_id: str) -> None:
        """Renew the lease while the job runs. A lost lease stops the job without recording an
        outcome (its new owner or recovery already has); a stored cancellation stops it as such."""
        while True:
            await asyncio.sleep(self._timing.heartbeat_seconds)
            now = self._clock.now()
            lease_until = now + timedelta(seconds=self._timing.lease_seconds)
            try:
                async with self._database.transaction() as session:
                    lease = await self._jobs.heartbeat(session, job_id, self.instance, now, lease_until)
            except StorageUnavailable:
                # Without renewals the lease expires and recovery records the interruption.
                continue
            if not lease.held:
                self._stop(job_id, "lease_lost")
                return
            if lease.cancel_requested:
                self._stop(job_id, "cancel")
                return

    async def _checkpoint(self, job_id: str) -> None:
        async with self._database.transaction() as session:
            requested = await self._jobs.cancel_requested(session, job_id)
        if requested:
            raise JobCancelled()

    async def _prune(self, now: datetime) -> None:
        if self._clock.monotonic() < self._next_prune:
            return
        self._next_prune = self._clock.monotonic() + self._timing.prune_seconds
        cutoff = now - timedelta(days=self._retention.days)
        async with self._database.transaction() as session:
            traces_deleted = await self._traces.prune(
                session, self._portal, cutoff, self._retention.traces_per_actor
            )
            jobs_deleted = await self._jobs.prune(session, self._portal, cutoff)
            for prune in self._retention_hooks:
                await prune(session, self._portal, now)
            if traces_deleted or jobs_deleted:
                await self._retention_log.record(
                    session, now, self._retention.describe(), traces_deleted, jobs_deleted
                )
