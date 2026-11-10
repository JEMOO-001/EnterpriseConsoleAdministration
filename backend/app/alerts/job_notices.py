"""Explicit atomic private job notices. No native client, scheduler or external transport."""

from datetime import timedelta
from hashlib import sha256

from pydantic import ValidationError

from app.alerts.job_failure_store import JobFailureRepository
from app.alerts.job_failures import project
from app.alerts.job_notice_models import (
    NOTICE_GLOBAL_LIMIT,
    NOTICE_OWNER_LIMIT,
    POLICIES,
    JobNoticeHistory,
    JobNoticePreview,
    JobNoticeResult,
    JobPolicyState,
)
from app.alerts.job_notice_store import JobNoticeRepository
from app.alerts.maintenance_store import MaintenanceRepository
from app.alerts.notice_archive_store import NoticeArchiveRepository
from app.alerts.service import refused
from app.alerts.store import AlertRepository
from app.operations.job_store import lock_admission
from app.operations.policy import not_found
from app.operations.records import new_id
from app.storage.database import shielded


def correlated(row):
    preview = JobNoticePreview.model_validate_json(row.payload, strict=True)
    if (
        preview.state != "applied"
        or preview.id != row.id
        or preview.job.id != row.job_id
        or preview.job.kind != row.kind
        or preview.result.evaluated_at != row.evaluated_at
    ):
        raise ValueError("The saved notice is not exactly correlated.")
    return preview


def window_id(maintenance, now):
    window = maintenance.window
    return (
        window.id
        if window and window.cancelled_at is None and window.starts_at <= now < window.ends_at
        else None
    )


def witness(preview, row, maintenance):
    return sha256(
        repr((preview.model_dump_json(), tuple(row), maintenance.model_dump_json())).encode()
    ).hexdigest()


class JobNoticeService:
    def __init__(self, database, clock):
        self.database, self.clock = database, clock
        self.repository = JobNoticeRepository()
        self.sources, self.tickets = JobFailureRepository(), AlertRepository()
        self.windows = MaintenanceRepository()

    @property
    def maintenance(self):
        from app.alerts.job_notice_maintenance import maintenance_service

        return maintenance_service(self)

    async def policy_in(self, session, actor, kind):
        count, revision = await self.repository.counts(session, actor, kind)
        latest = await self.repository.latest(session, actor, kind)
        try:
            archive_counts = await NoticeArchiveRepository().counts(session, actor, "job")
            last = correlated(latest).result if latest else None
            return JobPolicyState(
                kind=kind,
                probe=POLICIES[kind],
                revision=revision,
                notice_count=count,
                recent_notice_count=archive_counts.recent_count,
                archived_notice_count=archive_counts.archived_count,
                last_evaluation=last,
                maintenance=await self.windows.state(session, actor, POLICIES[kind]),
                checked_at=self.clock.now(),
            )
        except (ValueError, TypeError, ValidationError):
            raise refused(
                "JOB_NOTICE_UNVERIFIED",
                "The saved policy could not be verified. Existing outcomes remain unknown.",
            ) from None

    async def policy(self, actor, kind, confirm):
        async with self.database.transaction() as session:
            result = await self.policy_in(session, actor, kind)
            confirm()
        confirm()
        return result

    async def source(self, session, actor, identifier, now):
        row = await self.sources.record(session, actor, identifier)
        if row is None:
            return None
        try:
            return row, project(row, now)
        except (ValueError, TypeError, ValidationError):
            raise refused(
                "JOB_SOURCE_UNVERIFIED", "The current saved job evidence could not be verified."
            ) from None

    async def capacity(self, session, actor, job):
        if await self.repository.for_job(session, actor, job.id):
            raise refused(
                "JOB_NOTICE_EXISTS",
                "A notice already exists for this job. Read saved notices without resending.",
            )
        try:
            counts = await NoticeArchiveRepository().counts(session, actor, "job")
        except (ValueError, TypeError):
            raise refused() from None
        if (
            counts.recent_count >= NOTICE_OWNER_LIMIT
            or await self.repository.available(session) >= NOTICE_GLOBAL_LIMIT
        ):
            raise refused(
                "JOB_NOTICE_CAPACITY", "Notice capacity is reached. Existing outcomes are preserved."
            )

    def current_window(self, state, now):
        if state.changed_at is not None and now < state.changed_at:
            raise refused()
        return window_id(state, now)

    async def preview(self, actor, session_ref, body, confirm):
        return await shielded(self._preview(actor, session_ref, body, confirm))

    async def _preview(self, actor, session_ref, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            now = self.clock.now()
            source = await self.source(session, actor, body.job_id, now)
            if source is None:
                raise not_found()
            row, job = source
            await self.capacity(session, actor, job)
            state = await self.windows.state(session, actor, POLICIES[job.kind])
            if state.revision != body.maintenance_revision:
                raise refused()
            active = self.current_window(state, now)
            preview = JobNoticePreview(
                id=new_id(),
                job=job,
                maintenance_revision=state.revision,
                maintenance_window_id=active,
                suppressed=active is not None,
                created_at=now,
                expires_at=now + timedelta(minutes=2),
            )
            private_witness = witness(preview, row, state)
            accepted = await self.tickets.create_ticket(
                session,
                dict(
                    id=preview.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    session_ref=session_ref,
                    kind="job_notice",
                    created_at=now,
                    expires_at=preview.expires_at,
                    witness=private_witness,
                    payload=preview.model_dump_json(),
                    result=None,
                ),
                now,
            )
            if not accepted:
                raise refused(
                    "PREVIEW_CAPACITY",
                    "Pending preview capacity is reached. Wait for unused previews to expire.",
                )
            final = self.clock.now()
            current = await self.source(session, actor, job.id, final)
            confirm()
            if (
                current is None
                or not now <= final < preview.expires_at
                or self.current_window(state, final) != active
                or witness(preview, current[0], state) != private_witness
            ):
                raise refused()
        confirm()
        return preview

    @property
    def attempts(self):
        from app.alerts.job_attempts import JobAttemptService

        return JobAttemptService(self.database, self.clock)

    async def apply(self, actor, session_ref, identifier, confirm):
        return await shielded(self._requested_apply(actor, session_ref, identifier, confirm))

    async def _requested_apply(self, actor, session_ref, identifier, confirm):
        await self.attempts.register(actor, session_ref, identifier, confirm)
        return await self._apply(actor, session_ref, identifier, confirm)

    async def _apply(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.tickets.ticket(session, actor, identifier, "job_notice")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            try:
                preview = JobNoticePreview.model_validate_json(ticket.payload, strict=True)
            except (ValueError, TypeError, ValidationError):
                raise refused() from None
            if (
                ticket.result
                or preview.id != ticket.id
                or preview.state != "preview"
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
                or not ticket.created_at <= now < ticket.expires_at
            ):
                raise refused()
            await self.attempts.require_request(session, actor, preview, now)
            source = await self.source(session, actor, preview.job.id, now)
            if source is None:
                raise refused()
            row, job = source
            state = await self.windows.state(session, actor, POLICIES[job.kind])
            if (
                job != preview.job
                or self.current_window(state, now) != preview.maintenance_window_id
                or witness(preview, row, state) != ticket.witness
            ):
                raise refused()
            await self.capacity(session, actor, job)
            result = JobNoticeResult(
                id=preview.id,
                job=job,
                evaluated_at=now,
                maintenance_revision=state.revision,
                maintenance_window_id=preview.maintenance_window_id,
                suppressed=preview.suppressed,
                inbox=not preview.suppressed,
            )
            await self.repository.save(session, actor, preview, result)
            final = self.clock.now()
            current = await self.source(session, actor, job.id, final)
            confirm()
            if (
                current is None
                or not now <= final < preview.expires_at
                or self.current_window(state, final) != preview.maintenance_window_id
                or witness(preview, current[0], state) != ticket.witness
            ):
                raise refused()
        confirm()
        return result

    async def receipt(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            ticket = await self.tickets.ticket(session, actor, identifier, "job_notice")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            try:
                preview = JobNoticePreview.model_validate_json(ticket.payload, strict=True)
                if (
                    preview.id != ticket.id
                    or preview.created_at != ticket.created_at
                    or preview.expires_at != ticket.expires_at
                    or preview.state != "preview"
                ):
                    raise ValueError()
                state = (
                    "applied"
                    if ticket.result
                    else "expired"
                    if not ticket.created_at <= self.clock.now() < ticket.expires_at
                    else "preview"
                )
                preview = JobNoticePreview.model_validate(
                    {
                        **preview.model_dump(),
                        "state": state,
                        "result": JobNoticeResult.model_validate_json(ticket.result, strict=True)
                        if ticket.result
                        else None,
                    }
                )
            except (ValueError, TypeError, ValidationError):
                raise refused(
                    "JOB_NOTICE_UNVERIFIED",
                    "The receipt could not be verified. Keep the earlier outcome unknown.",
                ) from None
            confirm()
        confirm()
        return preview

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.record(session, actor, identifier)
            if row is None:
                raise not_found()
            try:
                preview = correlated(row)
            except (ValueError, TypeError, ValidationError):
                raise refused(
                    "JOB_NOTICE_UNVERIFIED",
                    "The saved notice could not be verified. Keep the earlier outcome unknown.",
                ) from None
            confirm()
        confirm()
        return preview

    async def history(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.page(session, actor, start)
            records, limited = [], False
            for row in rows[:20]:
                try:
                    records.append(correlated(row))
                except (ValueError, TypeError, ValidationError):
                    limited = True
            confirm()
        confirm()
        return JobNoticeHistory(
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
