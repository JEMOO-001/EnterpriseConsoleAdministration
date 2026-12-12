"""Explicit bounded certificate validity notices over saved evidence. No native client."""

from datetime import timedelta
from hashlib import sha256

from app.alerts.notices.certificate_notice_models import (
    NOTICE_GLOBAL_LIMIT,
    NOTICE_OWNER_LIMIT,
    POLICY,
    CertificateNoticeHistory,
    CertificateNoticePreview,
    CertificateNoticeResult,
    CertificatePolicyState,
    result_matches,
)
from app.alerts.notices.certificate_notice_source import CertificateNoticeSource, changed
from app.alerts.notices.certificate_notice_store import CertificateNoticeRepository
from app.alerts.notices.notice_archive_store import NoticeArchiveRepository
from app.alerts.rules.maintenance_store import MaintenanceRepository
from app.alerts.rules.store import AlertRepository
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import new_id
from app.storage.database import shielded


def window_id(state, now):
    window = state.window
    if state.changed_at is not None and now < state.changed_at:
        raise changed()
    return (
        window.id
        if window and window.cancelled_at is None and window.starts_at <= now < window.ends_at
        else None
    )


def witness(preview, source_witness, state):
    return sha256(
        (
            preview.model_dump_json()
            + source_witness
            + state.model_dump_json(exclude={"checked_at", "recent_notice_count", "archived_notice_count"})
        ).encode()
    ).hexdigest()


class CertificateNoticeService:
    preview_model = CertificateNoticePreview

    def __init__(self, database, clock):
        self.database, self.clock = database, clock
        self.repository, self.sources = CertificateNoticeRepository(), CertificateNoticeSource()
        self.tickets, self.windows = AlertRepository(), MaintenanceRepository()

    @property
    def requests(self):
        from app.alerts.notices.certificate_notice_requests import CertificateNoticeRequests

        return CertificateNoticeRequests(self)

    @property
    def maintenance(self):
        from app.alerts.notices.certificate_notice_maintenance import maintenance_service

        return maintenance_service(self)

    @staticmethod
    def correlated(row):
        preview = CertificateNoticePreview.model_validate_json(row.payload, strict=True)
        if (
            preview.state != "applied"
            or preview.id != row.id
            or preview.result.evaluated_at != row.evaluated_at
        ):
            raise ValueError("Unverified saved notice correlation.")
        return preview

    def original(self, ticket):
        try:
            preview = CertificateNoticePreview.model_validate_json(ticket.payload, strict=True)
            if (
                preview.id != ticket.id
                or preview.state != "preview"
                or preview.result is not None
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
            ):
                raise changed()
            return preview
        except (ValueError, TypeError):
            raise changed() from None

    async def policy_in(self, session, actor):
        count, _ = await self.repository.counts(session, actor)
        latest = await self.repository.latest(session, actor)
        try:
            counts = await NoticeArchiveRepository().counts(session, actor, "certificate")
            return CertificatePolicyState(
                revision=count,
                recent_notice_count=counts.recent_count,
                archived_notice_count=counts.archived_count,
                last_evaluation=self.correlated(latest).result if latest else None,
                maintenance=await self.windows.state(session, actor, POLICY),
                checked_at=self.clock.now(),
            )
        except (ValueError, TypeError):
            raise changed() from None

    async def policy(self, actor, confirm):
        async with self.database.transaction() as session:
            result = await self.policy_in(session, actor)
            confirm()
        confirm()
        return result

    async def capacity(self, session, actor, dedupe):
        if await self.repository.duplicate(session, actor, dedupe):
            raise OperationsError(
                409,
                "CERTIFICATE_NOTICE_EXISTS",
                "A notice already records this destination, validity window and threshold. Read saved evidence.",
            )
        _, total = await self.repository.counts(session, actor)
        try:
            counts = await NoticeArchiveRepository().counts(session, actor, "certificate")
        except (ValueError, TypeError):
            raise changed() from None
        if counts.recent_count >= NOTICE_OWNER_LIMIT or total >= NOTICE_GLOBAL_LIMIT:
            raise OperationsError(
                409,
                "CERTIFICATE_NOTICE_CAPACITY",
                "Private certificate notice capacity is reached. Existing records and maintenance cancellation remain available.",
            )

    async def preview(self, actor, session_ref, body, confirm):
        return await shielded(self._preview(actor, session_ref, body, confirm))

    async def _preview(self, actor, session_ref, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            now = self.clock.now()
            selected, dedupe, source_hash = await self.sources.read(
                session, actor, body.job_id, body.target, now
            )
            state = await self.policy_in(session, actor)
            if state.revision != body.revision or state.maintenance.revision != body.maintenance_revision:
                raise changed()
            if state.last_evaluation and now < state.last_evaluation.evaluated_at:
                raise changed()
            await self.capacity(session, actor, dedupe)
            window = window_id(state.maintenance, now)
            preview = CertificateNoticePreview(
                id=new_id(),
                revision=state.revision,
                source=selected,
                maintenance_revision=state.maintenance.revision,
                maintenance_window_id=window,
                suppressed=window is not None,
                created_at=now,
                expires_at=now + timedelta(minutes=2),
            )
            accepted = await self.tickets.create_ticket(
                session,
                dict(
                    id=preview.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    session_ref=session_ref,
                    kind="cert_notice",
                    created_at=now,
                    expires_at=preview.expires_at,
                    witness=witness(preview, source_hash, state),
                    payload=preview.model_dump_json(),
                    result=None,
                ),
                now,
            )
            if not accepted:
                raise OperationsError(409, "PREVIEW_CAPACITY", "Pending preview capacity is reached.")
            confirm()
            final = self.clock.now()
            if not now <= final < preview.expires_at or window_id(state.maintenance, final) != window:
                raise changed()
        confirm()
        return preview

    async def apply(self, actor, session_ref, identifier, confirm):
        return await shielded(self._requested_apply(actor, session_ref, identifier, confirm))

    async def _requested_apply(self, actor, session_ref, identifier, confirm):
        await self.requests.register(actor, session_ref, identifier, confirm)
        return await self._apply(actor, session_ref, identifier, confirm)

    async def _apply(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.tickets.ticket(session, actor, identifier, "cert_notice")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview, now = self.original(ticket), self.clock.now()
            if ticket.result or not preview.created_at <= now < preview.expires_at:
                raise changed()
            await self.requests.require_claim(session, actor, preview, now)
            selected, dedupe, source_hash = await self.sources.read(
                session, actor, preview.source.job_id, preview.source.evidence.target, now
            )
            state = await self.policy_in(session, actor)
            if (
                state.revision != preview.revision
                or selected != preview.source
                or state.maintenance.revision != preview.maintenance_revision
                or window_id(state.maintenance, now) != preview.maintenance_window_id
                or witness(preview, source_hash, state) != ticket.witness
            ):
                raise changed()
            await self.capacity(session, actor, dedupe)
            result = CertificateNoticeResult(
                id=preview.id,
                revision=preview.revision + 1,
                source=selected,
                evaluated_at=now,
                maintenance_revision=preview.maintenance_revision,
                maintenance_window_id=preview.maintenance_window_id,
                suppressed=preview.suppressed,
                inbox=not preview.suppressed,
            )
            await self.repository.save(session, actor, preview, result, dedupe)
            confirm()
            final = self.clock.now()
            if (
                not now <= final < preview.expires_at
                or window_id(state.maintenance, final) != preview.maintenance_window_id
            ):
                raise changed()
            final_source, _, final_hash = await self.sources.read(
                session, actor, preview.source.job_id, preview.source.evidence.target, final
            )
            final_window = await self.windows.state(session, actor, POLICY)
            if final_source != selected or final_hash != source_hash or final_window != state.maintenance:
                raise changed()
            confirm()
        confirm()
        return result

    async def receipt(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            ticket = await self.tickets.ticket(session, actor, identifier, "cert_notice")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview = self.original(ticket)
            if ticket.result:
                try:
                    result = CertificateNoticeResult.model_validate_json(ticket.result, strict=True)
                    if not result_matches(preview, result):
                        raise changed()
                    preview = preview.model_copy(update={"state": "applied", "result": result})
                except (ValueError, TypeError):
                    raise changed() from None
            elif not ticket.created_at <= self.clock.now() < ticket.expires_at:
                preview = preview.model_copy(update={"state": "expired"})
            confirm()
        confirm()
        return preview

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            row = await self.repository.record(session, actor, identifier)
            if row is None:
                raise not_found()
            try:
                result = self.correlated(row)
            except (ValueError, TypeError):
                raise changed() from None
            confirm()
        confirm()
        return result

    async def history(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.page(session, actor, start)
            records, limited = [], False
            for row in rows[:20]:
                try:
                    records.append(self.correlated(row))
                except (ValueError, TypeError):
                    limited = True
            confirm()
        confirm()
        return CertificateNoticeHistory(
            records=records,
            start=start,
            next_start=start + 20 if len(rows) > 20 else -1,
            limited=limited,
            checked_at=self.clock.now(),
        )
