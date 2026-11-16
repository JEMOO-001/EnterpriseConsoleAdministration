"""Bounded operator quiet hours: recurring UTC suppression, never a health override.

A quiet-hours rule only suppresses new inbox entries while it is active; it never
rewrites alert history, never clears an active alert, and never sends anything.
Times are UTC HH:MM and days are UTC weekdays (Monday 0 .. Sunday 6).
"""

from datetime import datetime, timedelta
from hashlib import sha256

from pydantic import ValidationError
from sqlalchemy import update

from app.alerts.models import QuietHoursRule
from app.alerts.ownership import owned
from app.alerts.rules.quiet_hours_models import QuietHoursPreview, QuietHoursResult
from app.alerts.rules.quiet_hours_store import QuietHoursRepository, changed
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import new_id
from app.storage.database import shielded
from app.storage.schema import alert_previews


def _minutes(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def is_quiet(rule: QuietHoursRule | None, now: datetime) -> bool:
    """True when UTC `now` falls inside the recurring rule (overnight spans included)."""
    if rule is None:
        return False
    minute = now.hour * 60 + now.minute
    start, end = _minutes(rule.starts_at), _minutes(rule.ends_at)
    weekday = now.weekday()
    if start < end:
        return weekday in rule.days and start <= minute < end
    # Overnight: the evening part belongs to a listed day, the early part to the next.
    return (weekday in rule.days and minute >= start) or ((weekday - 1) % 7 in rule.days and minute < end)


def witness(current, action, rule):
    # Private ticket witness only; never returned, logged or copied into alert history.
    return sha256(
        repr(
            (
                current.model_dump_json() if current else "none",
                action,
                rule.model_dump_json() if rule else "none",
            )
        ).encode()
    ).hexdigest()


class QuietHoursService:
    def __init__(self, database, clock, repository=None):
        self.database, self.clock = database, clock
        self.repository = repository or QuietHoursRepository()

    async def read(self, actor, probe, confirm):
        async with self.database.transaction() as session:
            rule = await self.repository.read(session, actor, probe)
            if rule is None:
                raise not_found()
            confirm()
        confirm()
        return rule

    async def preview(self, actor, session_ref, body, confirm):
        return await shielded(self._preview(actor, session_ref, body, confirm))

    async def _preview(self, actor, session_ref, body, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            now = self.clock.now()
            current = await self.repository.read(session, actor, body.probe)
            current_revision = current.revision if current else 0
            if body.revision != current_revision:
                raise changed()
            if body.action == "set":
                rule = QuietHoursRule(
                    id=current.id if current else new_id(),
                    probe=body.probe,
                    days=body.days,
                    starts_at=body.starts_at,
                    ends_at=body.ends_at,
                    revision=current_revision + 1,
                    updated_at=now,
                )
            else:
                if current is None:
                    raise changed()
                rule = None
            result = QuietHoursPreview(
                id=new_id(),
                probe=body.probe,
                revision=current_revision,
                action=body.action,
                created_at=now,
                expires_at=now + timedelta(minutes=2),
                rule=rule,
            )
            accepted = await self._create_ticket(session, actor, session_ref, result, now, current, rule)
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

    async def _create_ticket(self, session, actor, session_ref, result, now, current, rule):
        from app.alerts.rules.store import AlertRepository

        return await AlertRepository().create_ticket(
            session,
            dict(
                id=result.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                session_ref=session_ref,
                kind="quiet_hours",
                created_at=now,
                expires_at=result.expires_at,
                witness=witness(current, result.action, rule),
                payload=result.model_dump_json(),
                result=None,
            ),
            now,
        )

    async def apply(self, actor, session_ref, identifier, confirm):
        return await shielded(self._apply(actor, session_ref, identifier, confirm))

    async def _apply(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            await lock_admission(session)
            from app.alerts.rules.store import AlertRepository

            repository = AlertRepository()
            ticket = await repository.ticket(session, actor, identifier, "quiet_hours")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            now = self.clock.now()
            try:
                preview = QuietHoursPreview.model_validate_json(ticket.payload, strict=True)
            except ValidationError:
                raise changed() from None
            if (
                ticket.result
                or preview.id != ticket.id
                or preview.state != "preview"
                or preview.result is not None
                or preview.created_at != ticket.created_at
                or preview.expires_at != ticket.expires_at
                or preview.expires_at - preview.created_at != timedelta(minutes=2)
                or not ticket.created_at <= now < ticket.expires_at
            ):
                raise changed()
            current = await self.repository.read(session, actor, preview.probe)
            current_revision = current.revision if current else 0
            if (
                current_revision != preview.revision
                or witness(current, preview.action, preview.rule) != ticket.witness
            ):
                raise changed()
            result = QuietHoursResult(
                id=preview.id,
                probe=preview.probe,
                revision=preview.revision + 1,
                action=preview.action,
                changed_at=now,
                rule=preview.rule,
            )
            await self.repository.save(session, actor, result, preview.revision)
            await session.execute(
                update(alert_previews)
                .where(
                    owned(alert_previews, actor),
                    alert_previews.c.id == preview.id,
                    alert_previews.c.kind == "quiet_hours",
                )
                .values(result=result.model_dump_json())
            )
            confirm()
            final = self.clock.now()
            if not now <= final < preview.expires_at:
                raise changed()
        confirm()
        return result

    async def receipt(self, actor, session_ref, identifier, confirm):
        async with self.database.transaction() as session:
            from app.alerts.rules.store import AlertRepository

            ticket = await AlertRepository().ticket(session, actor, identifier, "quiet_hours")
            if ticket is None or ticket.session_ref != session_ref:
                raise not_found()
            try:
                preview = QuietHoursPreview.model_validate_json(ticket.payload, strict=True)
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
                    result = QuietHoursResult.model_validate_json(ticket.result, strict=True)
                    if (
                        result.id != preview.id
                        or result.probe != preview.probe
                        or result.revision != preview.revision + 1
                        or result.action != preview.action
                        or result.rule != preview.rule
                    ):
                        raise changed()
                    preview = preview.model_copy(update={"state": "applied", "result": result})
                elif not ticket.created_at <= self.clock.now() < ticket.expires_at:
                    preview = preview.model_copy(update={"state": "expired"})
            except ValidationError:
                raise changed() from None
            confirm()
        confirm()
        return preview
