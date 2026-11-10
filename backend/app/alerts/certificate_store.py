"""Exact owned storage reads; neither collection nor latest-snapshot fallback."""

from sqlalchemy import case, func, select

from app.storage.schema import inventory_snapshots, jobs


def bounded(column, size):
    # Bound database text before it reaches JSON parsing; UTF-8 bytes are checked separately.
    return case((func.length(column) <= size, column), else_=None)


class CertificateEvidenceRepository:
    async def job(self, session, actor, identifier):
        return (
            await session.execute(
                select(
                    jobs.c.id,
                    jobs.c.created_at,
                    jobs.c.started_at,
                    jobs.c.finished_at,
                    bounded(jobs.c.result, 2048).label("result"),
                ).where(
                    jobs.c.id == identifier,
                    jobs.c.portal == actor.portal,
                    jobs.c.actor_key == actor.key,
                    jobs.c.actor == actor.username,
                    jobs.c.kind == "enterprise_inventory",
                    jobs.c.status == "succeeded",
                )
            )
        ).first()

    async def snapshot(self, session, actor, identifier):
        return (
            await session.execute(
                select(
                    inventory_snapshots.c.id,
                    inventory_snapshots.c.checked_at,
                    bounded(inventory_snapshots.c.report, 512 * 1024).label("report"),
                ).where(
                    inventory_snapshots.c.id == identifier,
                    inventory_snapshots.c.portal == actor.portal,
                    inventory_snapshots.c.actor_key == actor.key,
                    inventory_snapshots.c.actor == actor.username,
                )
            )
        ).first()
