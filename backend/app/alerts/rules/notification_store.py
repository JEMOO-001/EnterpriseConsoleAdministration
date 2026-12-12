"""Durable recorded notification deliveries; bounded per owner and globally."""

from sqlalchemy import delete, func, insert, select

from app.alerts.ownership import owned
from app.storage.schema import alert_notification_deliveries

OWNER_LIMIT = 100
GLOBAL_LIMIT = 10_000


class NotificationRepository:
    async def save(self, session, actor, delivery):
        await session.execute(
            insert(alert_notification_deliveries).values(
                id=delivery.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                evaluation_id=delivery.evaluation_id,
                probe=delivery.probe,
                outcome=delivery.outcome,
                alert_id=delivery.alert_id,
                dedupe_key=delivery.dedupe_key,
                adapter=delivery.adapter,
                status=delivery.status,
                recorded_at=delivery.recorded_at,
                payload=delivery.model_dump_json(),
            )
        )
        await self._prune(session, actor)

    async def _prune(self, session, actor):
        table = alert_notification_deliveries
        scopes = (
            ((table.c.portal == actor.portal) & (table.c.actor_key == actor.key), OWNER_LIMIT),
            (None, GLOBAL_LIMIT),
        )
        for scope, limit in scopes:
            query = select(table.c.id)
            if scope is not None:
                query = query.where(scope)
            stale = query.order_by(table.c.recorded_at.desc(), table.c.id.desc()).offset(limit)
            await session.execute(delete(table).where(table.c.id.in_(stale)))

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(alert_notification_deliveries)
                .where(owned(alert_notification_deliveries, actor))
                .order_by(
                    alert_notification_deliveries.c.recorded_at.desc(),
                    alert_notification_deliveries.c.id.desc(),
                )
                .offset(start)
                .limit(21)
            )
        ).all()

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(alert_notification_deliveries).where(
                    owned(alert_notification_deliveries, actor),
                    alert_notification_deliveries.c.id == identifier,
                )
            )
        ).first()

    async def count(self, session, actor):
        return (
            await session.execute(
                select(func.count())
                .select_from(alert_notification_deliveries)
                .where(owned(alert_notification_deliveries, actor))
            )
        ).scalar_one()
