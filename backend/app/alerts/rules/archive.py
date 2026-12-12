"""Explicit private archive preview/apply/receipt, without a native client or deletion."""

from datetime import timedelta
from hashlib import sha256

from app.alerts.models import MAX_POLICY_REVISION
from app.alerts.rules.archive_binding import original_matches, result_matches, result_valid
from app.alerts.rules.archive_models import ArchivePreview, ArchiveResult
from app.alerts.rules.archive_store import ArchiveRepository
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import new_id
from app.storage.database import shielded


def changed():
    return OperationsError(
        409, "ARCHIVE_CHANGED", "The archive or policy changed. Load status and preview again."
    )


def witness(state, rows):
    return sha256(
        repr((state.model_dump_json(), [(row.id, row.payload) for row in rows])).encode()
    ).hexdigest()


class AlertArchiveService:
    def __init__(self, database, clock, repository):
        self.database = database
        self.clock = clock
        self.repository = repository
        self.archive_repository = ArchiveRepository()

    @property
    def requests(self):
        from app.alerts.notices.archive_requests import ArchiveRequestService

        return ArchiveRequestService(self)

    def original(self, ticket):
        try:
            preview = ArchivePreview.model_validate_json(ticket.payload, strict=True)
            if (
                not original_matches(preview)
                or preview.id != ticket.id
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
            ):
                raise changed()
            return preview
        except (ValueError, TypeError):
            raise changed() from None

    async def preview(self, actor, session_ref, body, confirm):
        return await shielded(self._preview(actor, session_ref, body, confirm))

    async def _preview(self, actor, session_ref, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            state = await self.repository.state_for(session, actor, body.probe)
            now = self.clock.now()
            last_archive = await self.repository.last_archived_at(session, actor, body.probe)
            if (last_archive is not None and now < last_archive) or (
                state.maintenance.changed_at is not None and now < state.maintenance.changed_at
            ):
                raise changed()
            if state.revision != body.revision or state.revision >= MAX_POLICY_REVISION - 1:
                raise changed()
            if state.last_evaluation and now < state.last_evaluation.evaluated_at:
                raise changed()
            rows = await self.archive_repository.candidates(session, actor, state)
            if not rows:
                raise OperationsError(
                    409,
                    "ARCHIVE_CAPACITY",
                    "No eligible history can be archived within the current bounds. Existing duties are preserved.",
                )
            result = ArchivePreview(
                id=new_id(),
                probe=body.probe,
                revision=state.revision,
                created_at=now,
                expires_at=now + timedelta(minutes=2),
                event_ids=[row.id for row in rows],
                retained_evaluations=state.retained_evaluations,
                archived_evaluations=state.archived_evaluations,
                active_alert=state.active_alert,
                latest_event_id=state.last_evaluation.id,
            )
            accepted = await self.repository.create_ticket(
                session,
                dict(
                    id=result.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    session_ref=session_ref,
                    kind="archive",
                    created_at=now,
                    expires_at=result.expires_at,
                    witness=witness(state, rows),
                    payload=result.model_dump_json(),
                    result=None,
                ),
                now,
            )
            if not accepted:
                raise OperationsError(
                    409,
                    "PREVIEW_CAPACITY",
                    "The preview capacity is reached. Wait for old receipts to expire.",
                )
            confirm()
            if not result.created_at <= self.clock.now() < result.expires_at:
                raise changed()
        confirm()
        return result

    async def receipt(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            ticket = await self.repository.ticket(session, actor, identifier, "archive")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview = self.original(ticket)
            if ticket.result:
                try:
                    result = ArchiveResult.model_validate_json(ticket.result, strict=True)
                except (ValueError, TypeError):
                    raise changed() from None
                if not result_matches(preview, result):
                    raise changed()
                preview = preview.model_copy(update={"state": "applied", "result": result})
            elif not ticket.created_at <= self.clock.now() < ticket.expires_at:
                preview = preview.model_copy(update={"state": "expired"})
            confirm()
        confirm()
        return preview

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            payload = await self.archive_repository.record(session, actor, identifier)
            if payload is None:
                raise not_found()
            try:
                result = ArchiveResult.model_validate_json(payload, strict=True)
            except (ValueError, TypeError):
                raise changed() from None
            if result.id != identifier or not result_valid(result):
                raise changed()
            confirm()
        confirm()
        return result

    async def apply(self, actor, session_ref, identifier, confirm):
        return await shielded(self._requested_apply(actor, session_ref, identifier, confirm))

    async def _requested_apply(self, actor, session_ref, identifier, confirm):
        await self.requests.register(actor, session_ref, identifier, confirm)
        return await self._apply(actor, session_ref, identifier, confirm)

    async def _apply(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.repository.ticket(session, actor, identifier, "archive")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            preview = self.original(ticket)
            if ticket.result or not ticket.created_at <= now < ticket.expires_at:
                raise changed()
            await self.requests.require_claim(session, actor, preview, now)
            state = await self.repository.state_for(session, actor, preview.probe)
            last_archive = await self.repository.last_archived_at(session, actor, preview.probe)
            rows = await self.archive_repository.candidates(session, actor, state)
            if (
                (last_archive is not None and now < last_archive)
                or (state.maintenance.changed_at is not None and now < state.maintenance.changed_at)
                or state.revision != preview.revision
                or state.revision >= MAX_POLICY_REVISION - 1
                or not rows
                or witness(state, rows) != ticket.witness
                or [row.id for row in rows] != preview.event_ids
                or preview.retained_evaluations != state.retained_evaluations
                or preview.archived_evaluations != state.archived_evaluations
                or preview.active_alert != state.active_alert
                or state.last_evaluation is None
                or preview.latest_event_id != state.last_evaluation.id
                or (state.last_evaluation and now < state.last_evaluation.evaluated_at)
            ):
                raise changed()
            result = ArchiveResult(
                id=preview.id,
                probe=preview.probe,
                revision=state.revision + 1,
                archived_at=now,
                event_ids=preview.event_ids,
                moved_count=len(rows),
                retained_evaluations=state.retained_evaluations - len(rows),
                archived_evaluations=state.archived_evaluations + len(rows),
            )
            await self.archive_repository.save(session, actor, result, state.revision, ticket.id)
            confirm()
            if not now <= self.clock.now() < preview.expires_at:
                raise changed()
        confirm()
        return result
