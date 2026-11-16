"""Owned quiet-hours rules; writes require shared admission and name the revision read."""

from pydantic import ValidationError
from sqlalchemy import delete, insert, select, update

from app.alerts.models import QuietHoursRule
from app.alerts.ownership import owned
from app.operations.policy import OperationsError
from app.storage.schema import alert_quiet_hours


def changed():
    return OperationsError(
        409, "QUIET_HOURS_CHANGED", "The quiet-hours rule changed. Load status and preview again."
    )


class QuietHoursRepository:
    async def read(self, session, actor, probe):
        row = (
            await session.execute(
                select(alert_quiet_hours).where(
                    owned(alert_quiet_hours, actor), alert_quiet_hours.c.probe == probe
                )
            )
        ).first()
        if row is None:
            return None
        try:
            return QuietHoursRule.model_validate_json(row.payload)
        except ValidationError:
            raise changed() from None

    async def save(self, session, actor, result, previous_revision):
        rule = result.rule
        if rule is None:
            done = (
                await session.execute(
                    delete(alert_quiet_hours).where(
                        owned(alert_quiet_hours, actor),
                        alert_quiet_hours.c.probe == result.probe,
                        alert_quiet_hours.c.revision == previous_revision,
                    )
                )
            ).rowcount
            if not done:
                raise changed()
            return
        values = dict(
            revision=rule.revision,
            updated_at=rule.updated_at,
            payload=rule.model_dump_json(),
        )
        if previous_revision == 0:
            await session.execute(
                insert(alert_quiet_hours).values(
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    probe=result.probe,
                    **values,
                )
            )
            return
        done = (
            await session.execute(
                update(alert_quiet_hours)
                .where(
                    owned(alert_quiet_hours, actor),
                    alert_quiet_hours.c.probe == result.probe,
                    alert_quiet_hours.c.revision == previous_revision,
                )
                .values(**values)
            )
        ).rowcount
        if not done:
            raise changed()
