"""Owned maintenance state and immutable audit; writes require shared admission."""

from sqlalchemy import func, insert, select, update

from app.alerts.models import MaintenanceState, MaintenanceWindow
from app.alerts.ownership import owned
from app.operations.policy import OperationsError
from app.storage.schema import alert_maintenance_events, alert_maintenance_heads, alert_previews


class MaintenanceRepository:
    def __init__(self, ticket_kind="maintenance"):
        self.ticket_kind = ticket_kind

    async def state(self, session, actor, probe):
        row = (
            await session.execute(
                select(alert_maintenance_heads).where(
                    owned(alert_maintenance_heads, actor), alert_maintenance_heads.c.probe == probe
                )
            )
        ).first()
        if row is None:
            return MaintenanceState()
        count = (
            await session.execute(
                select(func.count())
                .select_from(alert_maintenance_events)
                .where(
                    owned(alert_maintenance_events, actor),
                    alert_maintenance_events.c.probe == probe,
                    alert_maintenance_events.c.action == "schedule",
                )
            )
        ).scalar_one()
        return MaintenanceState(
            revision=row.revision,
            scheduled_windows=count,
            changed_at=row.changed_at,
            window=MaintenanceWindow.model_validate_json(row.window),
        )

    async def available(self, session, state):
        global_count = (
            await session.execute(
                select(func.count())
                .select_from(alert_maintenance_events)
                .where(alert_maintenance_events.c.action == "schedule")
            )
        ).scalar_one()
        heads = (
            await session.execute(select(func.count()).select_from(alert_maintenance_heads))
        ).scalar_one()
        return state.scheduled_windows < 100 and global_count < 10000 and (state.revision > 0 or heads < 1000)

    async def save(self, session, actor, result, previous):
        values = dict(
            revision=result.maintenance_revision,
            changed_at=result.changed_at,
            window=result.window.model_dump_json(),
        )
        if previous:
            changed = await session.execute(
                update(alert_maintenance_heads)
                .where(
                    owned(alert_maintenance_heads, actor),
                    alert_maintenance_heads.c.probe == result.probe,
                    alert_maintenance_heads.c.revision == previous,
                )
                .values(**values)
            )
            if changed.rowcount != 1:
                raise OperationsError(
                    409, "MAINTENANCE_CHANGED", "Load maintenance status and preview again."
                )
        else:
            await session.execute(
                insert(alert_maintenance_heads).values(
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    probe=result.probe,
                    **values,
                )
            )
        await session.execute(
            insert(alert_maintenance_events).values(
                id=result.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                probe=result.probe,
                revision=result.maintenance_revision,
                action=result.action,
                changed_at=result.changed_at,
                payload=result.model_dump_json(),
            )
        )
        await session.execute(
            update(alert_previews)
            .where(
                owned(alert_previews, actor),
                alert_previews.c.id == result.id,
                alert_previews.c.kind == self.ticket_kind,
            )
            .values(result=result.model_dump_json())
        )

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(alert_maintenance_events.c.payload).where(
                    owned(alert_maintenance_events, actor), alert_maintenance_events.c.id == identifier
                )
            )
        ).scalar_one_or_none()
