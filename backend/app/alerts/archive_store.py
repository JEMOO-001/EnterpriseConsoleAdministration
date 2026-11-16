"""Bounded archive SQL; caller holds the shared admission lock for every write."""

from sqlalchemy import func, insert, select, update

from app.alerts.models import ARCHIVED_GLOBALLY, ARCHIVED_PER_POLICY
from app.alerts.ownership import owned
from app.operations.policy import OperationsError
from app.storage.schema import alert_archives, alert_events, alert_heads, alert_previews


class ArchiveRepository:
    async def candidates(self, session, actor, state):
        global_count = (
            await session.execute(
                select(func.count()).select_from(alert_events).where(alert_events.c.archive_id.is_not(None))
            )
        ).scalar_one()
        limit = min(100, ARCHIVED_PER_POLICY - state.archived_evaluations, ARCHIVED_GLOBALLY - global_count)
        if limit <= 0 or state.last_evaluation is None:
            return []
        protected = [state.last_evaluation.id]
        if state.active_alert:
            protected.append(state.active_alert)
        return (
            await session.execute(
                select(alert_events)
                .where(
                    owned(alert_events, actor),
                    alert_events.c.probe == state.probe,
                    alert_events.c.archive_id.is_(None),
                    alert_events.c.id.not_in(protected),
                )
                .order_by(alert_events.c.revision)
                .limit(limit)
                .with_for_update()
            )
        ).all()

    async def save(self, session, actor, result, previous_revision, ticket_id):
        changed = await session.execute(
            update(alert_events)
            .where(
                owned(alert_events, actor),
                alert_events.c.probe == result.probe,
                alert_events.c.archive_id.is_(None),
                alert_events.c.id.in_(result.event_ids),
            )
            .values(archive_id=result.id)
        )
        if changed.rowcount != result.moved_count:
            raise OperationsError(409, "ARCHIVE_CHANGED", "The archive selection changed. Preview again.")
        changed = await session.execute(
            update(alert_heads)
            .where(
                owned(alert_heads, actor),
                alert_heads.c.probe == result.probe,
                alert_heads.c.revision == previous_revision,
            )
            .values(revision=result.revision)
        )
        if changed.rowcount != 1:
            raise OperationsError(409, "ARCHIVE_CHANGED", "The policy changed. Load status again.")
        await session.execute(
            insert(alert_archives).values(
                id=result.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                probe=result.probe,
                revision=result.revision,
                archived_at=result.archived_at,
                payload=result.model_dump_json(),
            )
        )
        await session.execute(
            update(alert_previews)
            .where(
                owned(alert_previews, actor),
                alert_previews.c.id == ticket_id,
                alert_previews.c.kind == "archive",
            )
            .values(result=result.model_dump_json())
        )

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(alert_archives.c.payload).where(
                    owned(alert_archives, actor),
                    alert_archives.c.id == identifier,
                )
            )
        ).scalar_one_or_none()
