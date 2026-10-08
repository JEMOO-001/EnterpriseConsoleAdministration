from datetime import timedelta

from app.core.clock import Clock
from app.operations.job_store import JobRepository, ScheduleRepository, lock_admission
from app.operations.models import Job, JobsPage, Schedule, ScheduleChange, ScheduleRequest, SchedulesPage
from app.operations.policy import (
    MAX_ATTEMPTS,
    MAX_SCHEDULES,
    MAX_SCHEDULES_PER_ACTOR,
    OperationsError,
    admission,
    not_found,
)
from app.operations.records import Actor, JobRecord, RecordScope, ScheduleRecord, new_id
from app.operations.worker import Worker
from app.storage.database import Database

RETRYABLE = ("failed", "interrupted", "cancelled")


class JobService:
    """An operator's own jobs: queue, cancel, retry as a new attempt, and list with results."""

    def __init__(
        self, database: Database, jobs: JobRepository, worker: Worker, clock: Clock, scope: RecordScope
    ):
        self._database = database
        self._jobs = jobs
        self._worker = worker
        self._clock = clock
        self._scope = scope

    async def page(self, actor: Actor, start: int, num: int) -> JobsPage:
        async with self._database.transaction() as session:
            rows, total = await self._jobs.page(session, actor, start, num)
        return JobsPage(
            jobs=[row.public() for row in rows],
            total=total,
            next_start=start + len(rows) if start - 1 + len(rows) < total else -1,
            checked_at=self._clock.now(),
            scope=self._scope.describe(actor),
        )

    async def create(self, actor: Actor, kind: str) -> Job:
        now = self._clock.now()
        job = JobRecord(id=new_id(), kind=kind, actor=actor, status="pending", created_at=now, updated_at=now)
        await self._enqueue(actor, job)
        return job.public()

    async def retry(self, actor: Actor, job_id: str) -> Job:
        """A new job and trace; the earlier attempt keeps its own history."""
        now = self._clock.now()
        async with self._database.transaction() as session:
            previous = await self._jobs.owned(session, actor, job_id)
        if previous is None:
            raise not_found()
        if previous.status not in RETRYABLE:
            raise OperationsError(
                409, "JOB_NOT_RETRYABLE", "Only failed, interrupted, or cancelled jobs can be retried."
            )
        if previous.attempt >= MAX_ATTEMPTS:
            raise OperationsError(
                409, "RETRY_LIMIT", f"This job has reached its limit of {MAX_ATTEMPTS} attempts."
            )
        job = JobRecord(
            id=new_id(),
            kind=previous.kind,
            actor=actor,
            status="pending",
            created_at=now,
            updated_at=now,
            attempt=previous.attempt + 1,
            retry_of=previous.id,
            message=f"Queued as attempt {previous.attempt + 1}.",
        )
        await self._enqueue(actor, job)
        return job.public()

    async def cancel(self, actor: Actor, job_id: str) -> Job:
        """Queued jobs are cancelled atomically; running jobs are asked to stop at their next wait."""
        now = self._clock.now()
        async with self._database.transaction() as session:
            job = await self._jobs.owned(session, actor, job_id)
            if job is None:
                raise not_found()
            if job.status == "pending" and not await self._jobs.cancel_pending(session, job.id, now):
                # A worker claimed it in the meantime.
                job = await self._jobs.get(session, job.id)
            if job.status == "running":
                await self._jobs.request_cancel(session, job.id, now)
            elif job.status not in ("pending", "cancelled"):
                raise OperationsError(409, "JOB_FINISHED", "This job has already finished.")
        self._worker.cancel_running(job.id)
        async with self._database.transaction() as session:
            return (await self._jobs.get(session, job.id)).public()

    async def _enqueue(self, actor: Actor, job: JobRecord) -> None:
        if job.kind not in self._worker.kinds:
            raise OperationsError(422, "INVALID_INPUT", "This job kind is not available.")
        self._worker.authorize(actor, job.kind)
        async with self._database.transaction() as session:
            # Holds the shared admission gate until this insert commits.
            refusal = await admission(session, self._jobs, actor)
            if refusal is not None:
                raise OperationsError(429, refusal.code, refusal.message)
            await self._jobs.insert(session, job)
        self._worker.wake()


class ScheduleService:
    """An operator's recurring public collections: create, pause, resume, and change the interval."""

    def __init__(
        self,
        database: Database,
        schedules: ScheduleRepository,
        worker: Worker,
        clock: Clock,
        scope: RecordScope,
    ):
        self._database = database
        self._schedules = schedules
        self._worker = worker
        self._clock = clock
        self._scope = scope

    async def page(self, actor: Actor) -> SchedulesPage:
        async with self._database.transaction() as session:
            rows = await self._schedules.list_for(session, actor)
        return SchedulesPage(
            schedules=[row.public() for row in rows],
            checked_at=self._clock.now(),
            scope=self._scope.describe(actor),
        )

    async def create(self, actor: Actor, request: ScheduleRequest) -> Schedule:
        if request.kind not in self._worker.kinds:
            raise OperationsError(422, "INVALID_INPUT", "This job kind is not available.")
        self._worker.authorize(actor, request.kind)
        now = self._clock.now()
        schedule = ScheduleRecord(
            id=new_id(),
            kind=request.kind,
            actor=actor,
            interval_seconds=request.interval_seconds,
            enabled=request.enabled,
            created_at=now,
            updated_at=now,
            # The first run follows one full interval; "run now" is a separate job.
            next_run_at=now + timedelta(seconds=request.interval_seconds) if request.enabled else None,
        )
        async with self._database.transaction() as session:
            await lock_admission(session)
            if await self._schedules.count_for(session, actor) >= MAX_SCHEDULES_PER_ACTOR:
                raise OperationsError(
                    429,
                    "SCHEDULE_LIMIT",
                    f"You already have {MAX_SCHEDULES_PER_ACTOR} schedules. Change an existing one.",
                )
            if await self._schedules.count(session) >= MAX_SCHEDULES:
                raise OperationsError(429, "SCHEDULE_LIMIT", "The Console schedule limit has been reached.")
            await self._schedules.insert(session, schedule)
        return schedule.public()

    async def change(self, actor: Actor, schedule_id: str, change: ScheduleChange) -> Schedule:
        now = self._clock.now()
        async with self._database.transaction() as session:
            schedule = await self._schedules.owned(session, actor, schedule_id)
            if schedule is None:
                raise not_found()
            interval = change.interval_seconds or schedule.interval_seconds
            enabled = schedule.enabled if change.enabled is None else change.enabled
            if enabled:
                self._worker.authorize(actor, schedule.kind)
            next_run_at = schedule.next_run_at
            if not enabled:
                next_run_at = None
            elif not schedule.enabled or interval != schedule.interval_seconds:
                next_run_at = now + timedelta(seconds=interval)
            if not await self._schedules.change(session, schedule, interval, enabled, next_run_at, now):
                raise OperationsError(
                    409, "SCHEDULE_CHANGED", "The schedule changed meanwhile. Reload it and try again."
                )
            updated = await self._schedules.owned(session, actor, schedule_id)
        return updated.public()
