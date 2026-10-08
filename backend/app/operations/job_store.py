from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Row, and_, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.operations.catalog import ErrorClass
from app.operations.records import Actor, JobRecord, ScheduleRecord, new_id
from app.storage.schema import ADMISSION_GATE, admission_gates, jobs, retention_runs, schedules

ACTIVE = ("pending", "running")
TERMINAL = ("succeeded", "failed", "cancelled", "interrupted")


def _actor(row: Row) -> Actor:
    return Actor(row.portal, row.actor)


def _job(row: Row) -> JobRecord:
    return JobRecord(
        id=row.id,
        kind=row.kind,
        actor=_actor(row),
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        attempt=row.attempt,
        message=row.message,
        started_at=row.started_at,
        finished_at=row.finished_at,
        trace_id=row.trace_id,
        schedule_id=row.schedule_id,
        scheduled_for=row.scheduled_for,
        retry_of=row.retry_of,
        cancel_requested=row.cancel_requested,
        error_class=row.error_class,
        result=row.result,
        lease_owner=row.lease_owner,
        lease_expires_at=row.lease_expires_at,
    )


def _schedule(row: Row) -> ScheduleRecord:
    return ScheduleRecord(
        id=row.id,
        kind=row.kind,
        actor=_actor(row),
        interval_seconds=row.interval_seconds,
        enabled=row.enabled,
        created_at=row.created_at,
        updated_at=row.updated_at,
        version=row.version,
        next_run_at=row.next_run_at,
        last_job_id=row.last_job_id,
        last_run_at=row.last_run_at,
    )


def _owner(table, actor: Actor):
    return and_(table.c.portal == actor.portal, table.c.actor_key == actor.key)


ADMISSION_LOCK = (
    select(admission_gates.c.name).where(admission_gates.c.name == ADMISSION_GATE).with_for_update()
)


async def lock_admission(session: AsyncSession) -> None:
    """Hold the migrated admission gate row until the transaction ends.

    PostgreSQL takes a row lock (SELECT ... FOR UPDATE); SQLite renders no FOR UPDATE, because
    every SQLite transaction here begins IMMEDIATE and already excludes other writers. Limits that
    count rows and then insert are checked only while this gate is held.
    """
    (await session.execute(ADMISSION_LOCK)).scalar_one()


@dataclass(frozen=True)
class Lease:
    held: bool
    cancel_requested: bool = False


@dataclass(frozen=True)
class ActorJobSummary:
    pending: int
    running: int
    last_success_at: datetime | None
    last_failure_at: datetime | None
    last_interrupted_at: datetime | None


class JobRepository:
    """SQL for durable jobs. Every state change is a compare-and-swap on the state it expects,
    so competing workers, cancellations, and recovery cannot overwrite a newer outcome."""

    async def insert(self, session: AsyncSession, job: JobRecord) -> None:
        await session.execute(
            insert(jobs).values(
                id=job.id,
                kind=job.kind,
                portal=job.actor.portal,
                actor_key=job.actor.key,
                actor=job.actor.username,
                status=job.status,
                created_at=job.created_at,
                updated_at=job.updated_at,
                schedule_id=job.schedule_id,
                scheduled_for=job.scheduled_for,
                attempt=job.attempt,
                retry_of=job.retry_of,
                cancel_requested=False,
                message=job.message,
            )
        )

    async def get(self, session: AsyncSession, job_id: str) -> JobRecord | None:
        row = (await session.execute(select(jobs).where(jobs.c.id == job_id))).first()
        return None if row is None else _job(row)

    async def owned(self, session: AsyncSession, actor: Actor, job_id: str) -> JobRecord | None:
        row = (await session.execute(select(jobs).where(jobs.c.id == job_id, _owner(jobs, actor)))).first()
        return None if row is None else _job(row)

    async def page(
        self, session: AsyncSession, actor: Actor, start: int, num: int
    ) -> tuple[list[JobRecord], int]:
        owned = _owner(jobs, actor)
        total = (await session.execute(select(func.count()).select_from(jobs).where(owned))).scalar_one()
        rows = await session.execute(
            select(jobs)
            .where(owned)
            .order_by(jobs.c.created_at.desc(), jobs.c.id.desc())
            .offset(start - 1)
            .limit(num)
        )
        return [_job(row) for row in rows], total

    async def active_count(self, session: AsyncSession, actor: Actor) -> int:
        query = select(func.count()).where(_owner(jobs, actor), jobs.c.status.in_(ACTIVE))
        return (await session.execute(query)).scalar_one()

    async def pending_count(self, session: AsyncSession) -> int:
        return (await session.execute(select(func.count()).where(jobs.c.status == "pending"))).scalar_one()

    async def schedule_active(self, session: AsyncSession, schedule_id: str) -> bool:
        query = select(func.count()).where(jobs.c.schedule_id == schedule_id, jobs.c.status.in_(ACTIVE))
        return (await session.execute(query)).scalar_one() > 0

    async def pending_ids(
        self, session: AsyncSession, portal: str, kinds: frozenset[str], limit: int
    ) -> list[str]:
        query = (
            select(jobs.c.id)
            .where(jobs.c.portal == portal, jobs.c.status == "pending", jobs.c.kind.in_(sorted(kinds)))
            .order_by(jobs.c.created_at, jobs.c.id)
            .limit(limit)
        )
        return list((await session.execute(query)).scalars())

    async def claim(
        self, session: AsyncSession, job_id: str, owner: str, now: datetime, lease_until: datetime
    ) -> JobRecord | None:
        result = await session.execute(
            update(jobs)
            .where(jobs.c.id == job_id, jobs.c.status == "pending")
            .values(
                status="running",
                started_at=now,
                updated_at=now,
                message="Running.",
                lease_owner=owner,
                lease_expires_at=lease_until,
                heartbeat_at=now,
            )
        )
        return await self.get(session, job_id) if result.rowcount == 1 else None

    async def attach_trace(self, session: AsyncSession, job_id: str, trace_id: str) -> None:
        await session.execute(update(jobs).where(jobs.c.id == job_id).values(trace_id=trace_id))

    async def heartbeat(
        self, session: AsyncSession, job_id: str, owner: str, now: datetime, lease_until: datetime
    ) -> Lease:
        result = await session.execute(
            update(jobs)
            .where(jobs.c.id == job_id, jobs.c.status == "running", jobs.c.lease_owner == owner)
            .values(lease_expires_at=lease_until, heartbeat_at=now)
        )
        if result.rowcount != 1:
            return Lease(held=False)
        return Lease(held=True, cancel_requested=await self.cancel_requested(session, job_id))

    async def cancel_requested(self, session: AsyncSession, job_id: str) -> bool:
        return bool(
            (await session.execute(select(jobs.c.cancel_requested).where(jobs.c.id == job_id))).scalar()
        )

    async def cancel_pending(self, session: AsyncSession, job_id: str, now: datetime) -> bool:
        result = await session.execute(
            update(jobs)
            .where(jobs.c.id == job_id, jobs.c.status == "pending")
            .values(
                status="cancelled",
                cancel_requested=True,
                finished_at=now,
                updated_at=now,
                error_class=ErrorClass.CANCELLED,
                message="Cancelled before it started.",
            )
        )
        return result.rowcount == 1

    async def request_cancel(self, session: AsyncSession, job_id: str, now: datetime) -> bool:
        result = await session.execute(
            update(jobs)
            .where(jobs.c.id == job_id, jobs.c.status == "running")
            .values(cancel_requested=True, updated_at=now, message="Cancellation requested.")
        )
        return result.rowcount == 1

    async def finish(
        self,
        session: AsyncSession,
        job_id: str,
        owner: str,
        status: str,
        now: datetime,
        message: str,
        error_class: str | None,
        result: str | None,
    ) -> bool:
        """Only the current lease owner of a running job can record its outcome."""
        outcome = await session.execute(
            update(jobs)
            .where(jobs.c.id == job_id, jobs.c.status == "running", jobs.c.lease_owner == owner)
            .values(
                status=status,
                finished_at=now,
                updated_at=now,
                message=message,
                error_class=error_class,
                result=result,
                lease_owner=None,
                lease_expires_at=None,
            )
        )
        return outcome.rowcount == 1

    async def expired(self, session: AsyncSession, portal: str, now: datetime, limit: int) -> list[JobRecord]:
        rows = await session.execute(
            select(jobs)
            .where(jobs.c.portal == portal, jobs.c.status == "running", jobs.c.lease_expires_at < now)
            .order_by(jobs.c.lease_expires_at)
            .limit(limit)
        )
        return [_job(row) for row in rows]

    async def interrupt(self, session: AsyncSession, job: JobRecord, now: datetime, message: str) -> bool:
        """Mark a job whose lease expired; a heartbeat that renewed the lease first wins."""
        result = await session.execute(
            update(jobs)
            .where(
                jobs.c.id == job.id,
                jobs.c.status == "running",
                jobs.c.lease_owner == job.lease_owner,
                jobs.c.lease_expires_at < now,
            )
            .values(
                status="interrupted",
                finished_at=now,
                updated_at=now,
                message=message,
                error_class=ErrorClass.INTERRUPTED,
                lease_owner=None,
                lease_expires_at=None,
            )
        )
        return result.rowcount == 1

    async def summary(self, session: AsyncSession, actor: Actor) -> ActorJobSummary:
        owned = _owner(jobs, actor)
        counts = dict(
            (
                await session.execute(
                    select(jobs.c.status, func.count())
                    .where(owned, jobs.c.status.in_(ACTIVE))
                    .group_by(jobs.c.status)
                )
            ).all()
        )
        latest = dict(
            (
                await session.execute(
                    select(jobs.c.status, func.max(jobs.c.finished_at))
                    .where(owned, jobs.c.status.in_(("succeeded", "failed", "interrupted")))
                    .group_by(jobs.c.status)
                )
            ).all()
        )
        return ActorJobSummary(
            pending=counts.get("pending", 0),
            running=counts.get("running", 0),
            last_success_at=latest.get("succeeded"),
            last_failure_at=latest.get("failed"),
            last_interrupted_at=latest.get("interrupted"),
        )

    async def prune(self, session: AsyncSession, portal: str, cutoff: datetime) -> int:
        victims = select(jobs.c.id).where(
            jobs.c.portal == portal, jobs.c.status.in_(TERMINAL), jobs.c.finished_at < cutoff
        )
        await session.execute(
            update(schedules).where(schedules.c.last_job_id.in_(victims)).values(last_job_id=None)
        )
        return (await session.execute(jobs.delete().where(jobs.c.id.in_(victims)))).rowcount


class ScheduleRepository:
    """SQL for recurring schedules; updates and dispatches compare the version they read."""

    async def insert(self, session: AsyncSession, schedule: ScheduleRecord) -> None:
        await session.execute(
            insert(schedules).values(
                id=schedule.id,
                kind=schedule.kind,
                portal=schedule.actor.portal,
                actor_key=schedule.actor.key,
                actor=schedule.actor.username,
                interval_seconds=schedule.interval_seconds,
                enabled=schedule.enabled,
                created_at=schedule.created_at,
                updated_at=schedule.updated_at,
                next_run_at=schedule.next_run_at,
                version=0,
            )
        )

    async def owned(self, session: AsyncSession, actor: Actor, schedule_id: str) -> ScheduleRecord | None:
        query = select(schedules).where(schedules.c.id == schedule_id, _owner(schedules, actor))
        row = (await session.execute(query)).first()
        return None if row is None else _schedule(row)

    async def list_for(self, session: AsyncSession, actor: Actor) -> list[ScheduleRecord]:
        rows = await session.execute(
            select(schedules).where(_owner(schedules, actor)).order_by(schedules.c.created_at, schedules.c.id)
        )
        return [_schedule(row) for row in rows]

    async def count_for(self, session: AsyncSession, actor: Actor) -> int:
        return (await session.execute(select(func.count()).where(_owner(schedules, actor)))).scalar_one()

    async def count(self, session: AsyncSession) -> int:
        return (await session.execute(select(func.count()).select_from(schedules))).scalar_one()

    async def change(
        self,
        session: AsyncSession,
        schedule: ScheduleRecord,
        interval_seconds: int,
        enabled: bool,
        next_run_at: datetime | None,
        now: datetime,
    ) -> bool:
        result = await session.execute(
            update(schedules)
            .where(schedules.c.id == schedule.id, schedules.c.version == schedule.version)
            .values(
                interval_seconds=interval_seconds,
                enabled=enabled,
                next_run_at=next_run_at,
                updated_at=now,
                version=schedule.version + 1,
            )
        )
        return result.rowcount == 1

    async def due(
        self, session: AsyncSession, portal: str, now: datetime, limit: int
    ) -> list[ScheduleRecord]:
        rows = await session.execute(
            select(schedules)
            .where(
                schedules.c.portal == portal,
                schedules.c.enabled.is_(True),
                schedules.c.next_run_at <= now,
            )
            .order_by(schedules.c.next_run_at)
            .limit(limit)
        )
        return [_schedule(row) for row in rows]

    async def advance(
        self, session: AsyncSession, schedule: ScheduleRecord, next_run_at: datetime, now: datetime
    ) -> bool:
        """Claim one due occurrence: only the dispatcher that read this version and due time wins."""
        result = await session.execute(
            update(schedules)
            .where(
                schedules.c.id == schedule.id,
                schedules.c.version == schedule.version,
                schedules.c.enabled.is_(True),
                schedules.c.next_run_at == schedule.next_run_at,
            )
            .values(next_run_at=next_run_at, last_run_at=now, version=schedule.version + 1)
        )
        return result.rowcount == 1

    async def record_job(self, session: AsyncSession, schedule_id: str, job_id: str) -> None:
        await session.execute(
            update(schedules).where(schedules.c.id == schedule_id).values(last_job_id=job_id)
        )


class RetentionLog:
    """Each pruning run is recorded with its policy, so deleted history is accounted for."""

    async def record(
        self, session: AsyncSession, ran_at: datetime, policy: str, traces_deleted: int, jobs_deleted: int
    ) -> None:
        await session.execute(
            insert(retention_runs).values(
                id=new_id(),
                ran_at=ran_at,
                policy=policy,
                traces_deleted=traces_deleted,
                jobs_deleted=jobs_deleted,
            )
        )
