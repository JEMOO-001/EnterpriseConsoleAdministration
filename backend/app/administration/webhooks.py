"""Durable Console-side webhook definitions and dry-run delivery records.

Ownership is the verified Portal plus the exact signed-in username, exactly like
other operation records: another operator's ID answers the same as an unknown one.
Nothing here contacts the configured URL. A test builds the payload that would be
sent for one event, stores it as a dry-run record, and returns it for inspection.
"""

import json

from sqlalchemy import and_, delete, func, insert, select

from app.administration.models import (
    MAX_DELIVERIES_PER_WEBHOOK,
    MAX_WEBHOOKS_PER_OWNER,
    Webhook,
    WebhookCreate,
    WebhookDelivery,
    secret_digest,
)
from app.core.clock import Clock
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database
from app.storage.schema import webhook_deliveries as deliveries
from app.storage.schema import webhooks

MAX_PAYLOAD_BYTES = 4096
DRY_RUN_NOTE = (
    "Dry run only: no request was sent to the webhook URL and no Portal change was made. "
    "The stored delivery records the payload that would be sent for this event."
)


def _owner(actor: Actor):
    return and_(webhooks.c.portal == actor.portal, webhooks.c.actor_key == actor.key)


def _delivery_owner(actor: Actor):
    return and_(deliveries.c.portal == actor.portal, deliveries.c.actor_key == actor.key)


def _row_to_webhook(row) -> Webhook:
    return Webhook(
        id=row.id,
        name=row.name,
        url=row.url,
        events=json.loads(row.events),
        has_secret=row.secret_digest is not None,
        active=row.active,
        created_at=row.created_at,
    )


def _row_to_delivery(row) -> WebhookDelivery:
    return WebhookDelivery(
        id=row.id,
        webhook_id=row.webhook_id,
        event=row.event,
        status="dry_run_not_sent",
        payload=json.loads(row.payload),
        created_at=row.created_at,
    )


class WebhookStore:
    """Owner-scoped webhook definitions with bounded dry-run delivery history."""

    def __init__(self, database: Database, clock: Clock | None = None):
        self._database = database
        self._clock = clock or Clock()

    async def create(self, actor: Actor, body: WebhookCreate) -> Webhook:
        async with self._database.transaction() as session:
            count = (
                await session.execute(select(func.count()).select_from(webhooks).where(_owner(actor)))
            ).scalar_one()
            if count >= MAX_WEBHOOKS_PER_OWNER:
                raise OperationsError(
                    409,
                    "WEBHOOK_CAPACITY",
                    "This operator already has 20 webhooks. Delete one before adding another.",
                )
            record = Webhook(
                id=new_id(),
                name=body.name,
                url=body.url,
                events=list(body.events),
                has_secret=body.secret is not None,
                active=True,
                created_at=self._clock.now(),
            )
            await session.execute(
                insert(webhooks).values(
                    id=record.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    name=record.name,
                    url=record.url,
                    events=json.dumps(record.events),
                    secret_digest=secret_digest(body.secret),
                    active=True,
                    created_at=record.created_at,
                )
            )
            return record

    async def list_for(self, actor: Actor) -> list[Webhook]:
        async with self._database.transaction() as session:
            rows = (
                await session.execute(
                    select(webhooks)
                    .where(_owner(actor))
                    .order_by(webhooks.c.created_at.desc(), webhooks.c.id.desc())
                )
            ).all()
            return [_row_to_webhook(row) for row in rows]

    async def get(self, actor: Actor, webhook_id: str) -> Webhook | None:
        async with self._database.transaction() as session:
            row = (
                await session.execute(select(webhooks).where(_owner(actor), webhooks.c.id == webhook_id))
            ).first()
            return _row_to_webhook(row) if row else None

    async def delete(self, actor: Actor, webhook_id: str) -> bool:
        async with self._database.transaction() as session:
            row = (
                await session.execute(select(webhooks.c.id).where(_owner(actor), webhooks.c.id == webhook_id))
            ).first()
            if row is None:
                return False
            await session.execute(delete(deliveries).where(deliveries.c.webhook_id == webhook_id))
            await session.execute(delete(webhooks).where(webhooks.c.id == webhook_id))
            return True

    async def test(self, actor: Actor, webhook_id: str, event: str) -> tuple[Webhook, WebhookDelivery]:
        """Record one intended delivery without sending anything."""
        async with self._database.transaction() as session:
            row = (
                await session.execute(select(webhooks).where(_owner(actor), webhooks.c.id == webhook_id))
            ).first()
            if row is None:
                raise not_found()
            webhook = _row_to_webhook(row)
            now = self._clock.now()
            payload = {
                "event": event,
                "webhook_id": webhook.id,
                "portal": actor.portal,
                "actor": actor.username,
                "checked_at": now.isoformat(),
                "detail": "Dry-run test payload. No Portal change was made and no request was sent.",
            }
            encoded = json.dumps(payload, sort_keys=True)
            if len(encoded.encode()) > MAX_PAYLOAD_BYTES:
                raise OperationsError(
                    503, "WEBHOOK_PAYLOAD_LIMIT", "The dry-run payload exceeded its storage size bound."
                )
            # Bounded retention per webhook: the oldest dry-run records go first.
            retained = (
                select(deliveries.c.id)
                .where(deliveries.c.webhook_id == webhook_id)
                .order_by(deliveries.c.created_at.desc(), deliveries.c.id.desc())
                .limit(MAX_DELIVERIES_PER_WEBHOOK - 1)
            )
            await session.execute(
                delete(deliveries).where(
                    deliveries.c.webhook_id == webhook_id, deliveries.c.id.not_in(retained)
                )
            )
            delivery = WebhookDelivery(
                id=new_id(),
                webhook_id=webhook.id,
                event=event,  # type: ignore[arg-type]
                status="dry_run_not_sent",
                payload=payload,
                created_at=now,
            )
            await session.execute(
                insert(deliveries).values(
                    id=delivery.id,
                    webhook_id=webhook.id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    event=event,
                    status="dry_run_not_sent",
                    payload=encoded,
                    created_at=now,
                )
            )
            return webhook, delivery

    async def deliveries_for(self, actor: Actor, webhook_id: str) -> list[WebhookDelivery]:
        """Dry-run records for one owned webhook, newest first; unknown/foreign IDs read empty."""
        async with self._database.transaction() as session:
            rows = (
                await session.execute(
                    select(deliveries)
                    .where(_delivery_owner(actor), deliveries.c.webhook_id == webhook_id)
                    .order_by(deliveries.c.created_at.desc(), deliveries.c.id.desc())
                )
            ).all()
            return [_row_to_delivery(row) for row in rows]
