"""Only SQL and bounded minimal projection persistence; all writes hold admission."""

from datetime import datetime, timedelta

from sqlalchemy import and_, delete, func, insert, or_, select, update

from app.alerts.models import Evaluation, RuleState
from app.operations.job_store import TERMINAL
from app.storage.schema import alert_archives, alert_events, alert_heads, alert_previews, jobs


def owned(table, actor):
    return and_(table.c.portal == actor.portal, table.c.actor_key == actor.key)


class AlertRepository:
    async def head(self, session, actor, probe):
        return (
            await session.execute(
                select(alert_heads).where(owned(alert_heads, actor), alert_heads.c.probe == probe)
            )
        ).first()

    async def state_for(self, session, actor, probe):
        from app.alerts.maintenance_store import MaintenanceRepository

        state = self.state(
            probe, await self.head(session, actor, probe), await self.counts(session, actor, probe)
        )
        maintenance = await MaintenanceRepository().state(session, actor, probe)
        return state.model_copy(update={"maintenance": maintenance})

    async def latest(self, session, actor):
        return (
            await session.execute(
                select(jobs)
                .where(
                    owned(jobs, actor),
                    jobs.c.kind == "portal_health",
                    jobs.c.status.in_(TERMINAL),
                    jobs.c.finished_at.is_not(None),
                )
                .order_by(jobs.c.finished_at.desc(), jobs.c.id.desc())
                .limit(3)
                .with_for_update()
            )
        ).all()

    async def ticket(self, session, actor, identifier, kind="evaluation"):
        return (
            await session.execute(
                select(alert_previews).where(
                    owned(alert_previews, actor),
                    alert_previews.c.id == identifier,
                    alert_previews.c.kind == kind,
                )
            )
        ).first()

    async def create_ticket(self, session, values, now: datetime):
        # Receipts survive a day; expiry does not discard committed evaluation history.
        await session.execute(
            delete(alert_previews).where(
                or_(
                    alert_previews.c.created_at < now - timedelta(days=1),
                    and_(alert_previews.c.result.is_(None), alert_previews.c.expires_at <= now),
                )
            )
        )
        # Admission limits live pending intents. Applied receipts remain bounded by the
        # retained evaluation/archive duties and must not consume every future preview slot.
        count = (
            await session.execute(
                select(func.count()).select_from(alert_previews).where(alert_previews.c.result.is_(None))
            )
        ).scalar_one()
        owner_count = (
            await session.execute(
                select(func.count())
                .select_from(alert_previews)
                .where(
                    alert_previews.c.portal == values["portal"],
                    alert_previews.c.actor_key == values["actor_key"],
                    alert_previews.c.result.is_(None),
                )
            )
        ).scalar_one()
        if count >= 1000 or owner_count >= 8:
            return False
        await session.execute(insert(alert_previews).values(**values))
        return True

    async def save(self, session, actor, previous, event: Evaluation, ticket_id, active_evidence):
        ticket = await self.ticket(session, actor, ticket_id)
        if ticket is None:
            raise ValueError("The owned evaluation proposal is required for durable outcome correlation.")
        owner = {"portal": actor.portal, "actor_key": actor.key, "actor": actor.username}
        values = dict(
            revision=event.revision,
            active_alert=event.active_alert,
            active_since=event.active_since,
            active_evidence=active_evidence.model_dump_json() if active_evidence else None,
            last_evaluation=event.model_dump_json(),
        )
        if previous:
            await session.execute(
                update(alert_heads)
                .where(owned(alert_heads, actor), alert_heads.c.probe == event.probe)
                .values(**values)
            )
        else:
            await session.execute(insert(alert_heads).values(**owner, probe=event.probe, **values))
        await session.execute(
            insert(alert_events).values(
                id=event.id,
                **owner,
                probe=event.probe,
                revision=event.revision,
                evaluated_at=event.evaluated_at,
                payload=event.model_dump_json(),
                preview_id=ticket.id,
                preview_payload=ticket.payload,
            )
        )
        await session.execute(
            update(alert_previews)
            .where(alert_previews.c.id == ticket_id)
            .values(result=event.model_dump_json())
        )

    async def outcome_record(self, session, actor, identifier):
        return (
            await session.execute(
                select(alert_events).where(
                    owned(alert_events, actor), alert_events.c.preview_id == identifier
                )
            )
        ).first()

    async def outcome_page(self, session, actor, start):
        return (
            await session.execute(
                select(alert_events)
                .where(owned(alert_events, actor))
                .order_by(alert_events.c.evaluated_at.desc(), alert_events.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()

    async def head_count(self, session):
        return (await session.execute(select(func.count()).select_from(alert_heads))).scalar_one()

    async def last_archived_at(self, session, actor, probe):
        return (
            await session.execute(
                select(func.max(alert_archives.c.archived_at)).where(
                    owned(alert_archives, actor),
                    alert_archives.c.probe == probe,
                )
            )
        ).scalar_one()

    async def counts(self, session, actor, probe):
        return (
            await session.execute(
                select(
                    func.count().filter(alert_events.c.archive_id.is_(None)),
                    func.count().filter(alert_events.c.archive_id.is_not(None)),
                ).where(owned(alert_events, actor), alert_events.c.probe == probe)
            )
        ).one()

    async def history(self, session, actor, start, view="recent"):
        return (
            (
                await session.execute(
                    select(alert_events.c.payload)
                    .where(
                        owned(alert_events, actor),
                        alert_events.c.archive_id.is_(None)
                        if view == "recent"
                        else alert_events.c.archive_id.is_not(None),
                    )
                    .order_by(alert_events.c.evaluated_at.desc(), alert_events.c.id.desc())
                    .offset(start)
                    .limit(21)
                )
            )
            .scalars()
            .all()
        )

    @staticmethod
    def state(probe, row, counts=(0, 0)):
        if row is None:
            return RuleState(probe=probe)
        from app.alerts.models import Evidence

        return RuleState(
            probe=probe,
            revision=row.revision,
            retained_evaluations=counts[0],
            archived_evaluations=counts[1],
            active_alert=row.active_alert,
            active_since=row.active_since,
            active_evidence=Evidence.model_validate_json(row.active_evidence)
            if row.active_evidence
            else None,
            last_evaluation=Evaluation.model_validate_json(row.last_evaluation),
        )
