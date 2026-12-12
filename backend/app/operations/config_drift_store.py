"""Durable configuration fingerprints for drift checks.

A snapshot stores one SHA-256 digest per configuration key, never a value: secrets are
excluded entirely, list settings contribute only their length, and scalar settings are
hashed, so a stored snapshot cannot reveal a token, a password, a database URL, or any
other configured value. At most ten snapshots per operator are retained.
"""

import json
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.operations.records import Actor, new_id
from app.storage.schema import config_snapshots

MAX_SNAPSHOTS_PER_ACTOR = 10


@dataclass(frozen=True)
class ConfigSnapshotRecord:
    id: str
    actor: Actor
    created_at: datetime
    fingerprint: dict[str, str]


class ConfigSnapshotRepository:
    async def record(
        self, session: AsyncSession, actor: Actor, created_at: datetime, fingerprint: dict[str, str]
    ) -> ConfigSnapshotRecord:
        record = ConfigSnapshotRecord(new_id(), actor, created_at, fingerprint)
        await session.execute(
            insert(config_snapshots).values(
                id=record.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                created_at=created_at,
                fingerprint=json.dumps(fingerprint, sort_keys=True),
            )
        )
        # Keep only the newest snapshots of this operator; the oldest go first.
        stale = (
            select(config_snapshots.c.id)
            .where(_owner(actor))
            .order_by(config_snapshots.c.created_at.desc(), config_snapshots.c.id.desc())
            .offset(MAX_SNAPSHOTS_PER_ACTOR)
        )
        await session.execute(delete(config_snapshots).where(config_snapshots.c.id.in_(stale)))
        return record

    async def latest(self, session: AsyncSession, actor: Actor) -> ConfigSnapshotRecord | None:
        row = (
            await session.execute(
                select(config_snapshots)
                .where(_owner(actor))
                .order_by(config_snapshots.c.created_at.desc(), config_snapshots.c.id.desc())
                .limit(1)
            )
        ).first()
        if row is None:
            return None
        return ConfigSnapshotRecord(
            id=row.id,
            actor=Actor(row.portal, row.actor),
            created_at=row.created_at,
            fingerprint=json.loads(row.fingerprint),
        )

    async def count(self, session: AsyncSession, actor: Actor) -> int:
        return (
            await session.execute(select(func.count()).select_from(config_snapshots).where(_owner(actor)))
        ).scalar_one()


def _owner(actor: Actor):
    return and_(config_snapshots.c.portal == actor.portal, config_snapshots.c.actor_key == actor.key)
