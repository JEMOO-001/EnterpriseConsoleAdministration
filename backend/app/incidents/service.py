"""Operator incident assertions, separate from underlying health and native operations."""

from datetime import timedelta
from hashlib import sha256

from pydantic import ValidationError

from app.incidents.binding import original_valid, record_valid, result_matches
from app.incidents.models import IncidentDetail, IncidentPreview, IncidentRecord, IncidentsPage, OpeningsPage
from app.incidents.store import IncidentRepository, identifiers, opening
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import new_id
from app.storage.database import shielded


def changed():
    return OperationsError(
        409, "INCIDENT_CHANGED", "The incident or its saved evidence changed. Read it and preview again."
    )


def witness(head, sources, preview):
    return sha256(
        repr(
            (tuple(head) if head else None, sources, preview.model_dump_json(exclude={"state", "result"}))
        ).encode()
    ).hexdigest()


class IncidentService:
    def __init__(self, database, clock, tickets):
        self.database, self.clock, self.tickets = database, clock, tickets
        self.repository = IncidentRepository()

    @property
    def requests(self):
        from app.incidents.requests import IncidentRequestService

        return IncidentRequestService(self)

    def original(self, ticket):
        try:
            preview = IncidentPreview.model_validate_json(ticket.payload, strict=True)
            if (
                not original_valid(preview)
                or preview.id != ticket.id
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
            ):
                raise changed()
            return preview
        except (ValueError, TypeError):
            raise changed() from None

    async def page(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.page(session, actor, start)
            result = IncidentsPage(
                incidents=[self.repository.summary(row) for row in rows[:20]],
                next_start=start + 20 if len(rows) > 20 else -1,
                checked_at=self.clock.now(),
            )
            confirm()
        return result

    async def openings(self, actor, start, confirm):
        async with self.database.transaction() as session:
            rows = await self.repository.opening_rows(session, actor, start)
            ids, limited = [], False
            now = self.clock.now()
            for row in rows[:20]:
                try:
                    event = opening(row)
                    if event:
                        if event.evaluated_at > now:
                            limited = True
                        else:
                            ids.append(row.id)
                except (ValidationError, ValueError):
                    limited = True
            members, _, _ = await self.repository.members(session, actor, ids) if ids else ([], [], None)
            limited = limited or any(not member.verified_opening for member in members)
            result = OpeningsPage(
                members=[member for member in members if member.verified_opening],
                limited=limited,
                next_start=start + 20 if len(rows) > 20 else -1,
                checked_at=now,
            )
            confirm()
        return result

    async def detail(self, actor, identifier, start, confirm):
        async with self.database.transaction() as session:
            head = await self.repository.head(session, actor, identifier)
            if head is None:
                raise not_found()
            members, _, _ = await self.repository.members(session, actor, identifiers(head))
            rows = await self.repository.timeline(session, actor, identifier, start)
            result = IncidentDetail(
                incident=self.repository.summary(head),
                members=members,
                events=[IncidentRecord.model_validate_json(row) for row in rows[:20]],
                next_start=start + 20 if len(rows) > 20 else -1,
                checked_at=self.clock.now(),
            )
            confirm()
        return result

    async def selection(self, session, actor, action, identifier, revision, ids, now):
        head = None if action == "create" else await self.repository.head(session, actor, identifier)
        if action == "create":
            if not await self.repository.capacity(session, actor):
                raise OperationsError(
                    409,
                    "INCIDENT_CAPACITY",
                    "Incident creation capacity is reached. Existing records remain available.",
                )
        elif head is None:
            raise not_found()
        elif (
            head.revision != revision
            or head.status != "open"
            or now < head.updated_at
            or head.revision >= 101
            or (head.revision >= 100 and action != "resolve")
        ):
            raise changed()
        members, sources, newest = await self.repository.members(session, actor, ids)
        if action == "create" and any(not member.verified_opening for member in members):
            raise not_found()
        if newest is not None and now < newest:
            raise changed()
        return head, members, sources

    async def preview(self, actor, session_ref, body, confirm):
        return await shielded(self._preview(actor, session_ref, body, confirm))

    async def _preview(self, actor, session_ref, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            now, identifier = self.clock.now(), new_id()
            if body.action == "create":
                target, ids = identifier, sorted(body.member_ids)
            else:
                current = await self.repository.head(session, actor, body.incident_id)
                if current is None:
                    raise not_found()
                target, ids = current.id, identifiers(current)
            head, members, sources = await self.selection(
                session, actor, body.action, target, body.revision, ids, now
            )
            title = body.title if head is None else head.title
            preview = IncidentPreview(
                id=identifier,
                incident_id=target,
                revision=body.revision,
                action=body.action,
                proposed_status="resolved" if body.action == "resolve" else "open",
                title=title,
                note=body.note,
                members=members,
                created_at=now,
                expires_at=now + timedelta(minutes=2),
            )
            if not await self.tickets.create_ticket(
                session,
                dict(
                    id=identifier,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    session_ref=session_ref,
                    kind="incident",
                    created_at=now,
                    expires_at=preview.expires_at,
                    witness=witness(head, sources, preview),
                    payload=preview.model_dump_json(),
                    result=None,
                ),
                now,
            ):
                raise OperationsError(
                    409,
                    "PREVIEW_CAPACITY",
                    "Pending preview capacity is reached. Wait for unused previews to expire.",
                )
            confirm()
            if not preview.created_at <= self.clock.now() < preview.expires_at:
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
            ticket = await self.tickets.ticket(session, actor, identifier, "incident")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview, now = self.original(ticket), self.clock.now()
            if ticket.result or not ticket.created_at <= now < ticket.expires_at:
                raise changed()
            await self.requests.require_claim(session, actor, preview, now)
            ids = [member.id for member in preview.members]
            head, members, sources = await self.selection(
                session, actor, preview.action, preview.incident_id, preview.revision, ids, now
            )
            if (
                witness(head, sources, preview) != ticket.witness
                or members != preview.members
                or (
                    preview.action == "create"
                    and (preview.revision != 0 or preview.incident_id != preview.id)
                )
                or preview.proposed_status != ("resolved" if preview.action == "resolve" else "open")
                or (head is not None and identifiers(head) != ids)
            ):
                raise changed()
            record = IncidentRecord(
                id=preview.id,
                incident_id=preview.incident_id,
                revision=preview.revision + 1,
                action=preview.action,
                status=preview.proposed_status,
                title=preview.title,
                note=preview.note,
                members=members,
                changed_at=now,
            )
            await self.repository.save(session, actor, record, head)
            confirm()
            if not now <= self.clock.now() < preview.expires_at:
                raise changed()
        confirm()
        return record

    async def receipt(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            ticket = await self.tickets.ticket(session, actor, identifier, "incident")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            preview = self.original(ticket)
            if ticket.result:
                try:
                    result = IncidentRecord.model_validate_json(ticket.result, strict=True)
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
            payload = await self.repository.record(session, actor, identifier)
            if payload is None:
                raise not_found()
            try:
                result = IncidentRecord.model_validate_json(payload, strict=True)
            except (ValueError, TypeError):
                raise changed() from None
            if result.id != identifier or not record_valid(result):
                raise changed()
            confirm()
        confirm()
        return result
