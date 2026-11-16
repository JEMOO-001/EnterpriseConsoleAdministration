"""Bounded operator maintenance: private local configuration, never a health override."""

from datetime import timedelta
from hashlib import sha256

from pydantic import ValidationError

from app.alerts.models import MaintenanceWindow
from app.alerts.rules.maintenance_binding import maintenance_result_matches
from app.alerts.rules.maintenance_models import MaintenancePreview, MaintenanceResult
from app.alerts.rules.maintenance_store import MaintenanceRepository
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import new_id
from app.storage.database import shielded


def changed():
    return OperationsError(
        409, "MAINTENANCE_CHANGED", "The policy or maintenance changed. Load status and preview again."
    )


def witness(state, action, window):
    return sha256(repr((state.model_dump_json(), action, window.model_dump_json())).encode()).hexdigest()


class MaintenanceService:
    def __init__(
        self,
        database,
        clock,
        repository,
        *,
        preview_model=MaintenancePreview,
        result_model=MaintenanceResult,
        ticket_kind="maintenance",
        request_record_model=None,
        request_page_model=None,
    ):
        self.database, self.clock, self.repository = database, clock, repository
        self.preview_model, self.result_model, self.ticket_kind = preview_model, result_model, ticket_kind
        self.maintenance_repository = MaintenanceRepository(ticket_kind)
        self.request_record_model, self.request_page_model = request_record_model, request_page_model

    async def validate(self, session, actor, state, action, window, now):
        last_archive = await self.repository.last_archived_at(session, actor, state.probe)
        if (
            (last_archive is not None and now < last_archive)
            or (state.last_evaluation and now < state.last_evaluation.evaluated_at)
            or (state.maintenance.changed_at is not None and now < state.maintenance.changed_at)
        ):
            raise changed()
        previous = state.maintenance.window
        if action == "cancel":
            if (
                previous is None
                or previous.id != window.id
                or previous.cancelled_at is not None
                or now >= previous.ends_at
                or previous != window
            ):
                raise changed()
        else:
            if (
                previous and previous.cancelled_at is None and now < previous.ends_at
            ) or not await self.maintenance_repository.available(session, state.maintenance):
                raise OperationsError(
                    409,
                    "MAINTENANCE_CAPACITY",
                    "An existing window or maintenance capacity prevents another schedule. Existing duties are preserved.",
                )

    async def preview(self, actor, session_ref, body, confirm):
        return await shielded(self._preview(actor, session_ref, body, confirm))

    async def _preview(self, actor, session_ref, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            now = self.clock.now()
            state = await self.repository.state_for(session, actor, body.probe)
            if state.revision != body.revision or state.maintenance.revision != body.maintenance_revision:
                raise changed()
            identifier = new_id()
            if body.action == "schedule":
                if not now <= body.starts_at <= now + timedelta(days=7) or not timedelta(
                    seconds=60
                ) <= body.ends_at - body.starts_at <= timedelta(days=1):
                    raise OperationsError(
                        422,
                        "MAINTENANCE_INPUT",
                        "Use a UTC window within seven days, lasting one minute to one day.",
                    )
                window = MaintenanceWindow(
                    id=identifier, starts_at=body.starts_at, ends_at=body.ends_at, reason=body.reason
                )
            else:
                window = state.maintenance.window
                if window is None or window.id != body.window_id:
                    raise changed()
            await self.validate(session, actor, state, body.action, window, now)
            result = self.preview_model(
                id=identifier,
                probe=body.probe,
                revision=state.revision,
                maintenance_revision=state.maintenance.revision,
                action=body.action,
                created_at=now,
                expires_at=now + timedelta(minutes=2),
                window=window,
            )
            accepted = await self.repository.create_ticket(
                session,
                dict(
                    id=result.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    session_ref=session_ref,
                    kind=self.ticket_kind,
                    created_at=now,
                    expires_at=result.expires_at,
                    witness=witness(state, body.action, window),
                    payload=result.model_dump_json(),
                    result=None,
                ),
                now,
            )
            if not accepted:
                raise OperationsError(
                    409,
                    "PREVIEW_CAPACITY",
                    "Pending preview capacity is reached. Wait for unused previews to expire.",
                )
            confirm()
            if not result.created_at <= self.clock.now() < result.expires_at:
                raise changed()
        confirm()
        return result

    @property
    def requests(self):
        from app.alerts.notices.maintenance_requests import MaintenanceRequestService

        return MaintenanceRequestService(
            self, record_model=self.request_record_model, page_model=self.request_page_model
        )

    async def apply(self, actor, session_ref, identifier, confirm):
        return await shielded(self._requested_apply(actor, session_ref, identifier, confirm))

    async def _requested_apply(self, actor, session_ref, identifier, confirm):
        await self.requests.register(actor, session_ref, identifier, confirm)
        return await self._apply(actor, session_ref, identifier, confirm)

    async def _apply(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            ticket = await self.repository.ticket(session, actor, identifier, self.ticket_kind)
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            preview = self.preview_model.model_validate_json(ticket.payload)
            state = await self.repository.state_for(session, actor, preview.probe)
            if (
                ticket.result
                or preview.id != ticket.id
                or preview.state != "preview"
                or preview.result is not None
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
                or preview.expires_at - preview.created_at != timedelta(minutes=2)
                or not ticket.created_at <= now < ticket.expires_at
                or state.revision != preview.revision
                or state.maintenance.revision != preview.maintenance_revision
                or witness(state, preview.action, preview.window) != ticket.witness
                or now >= preview.window.ends_at
            ):
                raise changed()
            await self.requests.require_claim(session, actor, preview, now)
            await self.validate(session, actor, state, preview.action, preview.window, now)
            window = preview.window
            if preview.action == "cancel":
                window = window.model_copy(update={"cancelled_at": now})
            result = self.result_model(
                id=preview.id,
                probe=preview.probe,
                revision=preview.revision,
                maintenance_revision=preview.maintenance_revision + 1,
                action=preview.action,
                changed_at=now,
                window=window,
            )
            await self.maintenance_repository.save(session, actor, result, preview.maintenance_revision)
            confirm()
            final = self.clock.now()
            if not now <= final < preview.expires_at or final >= preview.window.ends_at:
                raise changed()
        confirm()
        return result

    async def receipt(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            ticket = await self.repository.ticket(session, actor, identifier, self.ticket_kind)
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            try:
                preview = self.preview_model.model_validate_json(ticket.payload, strict=True)
                if (
                    preview.id != ticket.id
                    or preview.created_at != ticket.created_at
                    or preview.expires_at != ticket.expires_at
                    or preview.expires_at - preview.created_at != timedelta(minutes=2)
                    or preview.state != "preview"
                    or preview.result is not None
                ):
                    raise changed()
                if ticket.result:
                    result = self.result_model.model_validate_json(ticket.result, strict=True)
                    if not maintenance_result_matches(preview, result):
                        raise changed()
                    preview = self.preview_model.model_validate(
                        {
                            **preview.model_dump(),
                            "state": "applied",
                            "result": result,
                        }
                    )
                elif not ticket.created_at <= self.clock.now() < ticket.expires_at:
                    preview = preview.model_copy(update={"state": "expired"})
            except ValidationError:
                raise changed() from None
            confirm()
        confirm()
        return preview

    async def record(self, actor, identifier, confirm):
        async with self.database.transaction() as session:
            payload = await self.maintenance_repository.record(session, actor, identifier)
            if payload is None:
                raise not_found()
            try:
                result = self.result_model.model_validate_json(payload)
            except ValidationError:
                raise not_found() from None
            confirm()
        confirm()
        return result
