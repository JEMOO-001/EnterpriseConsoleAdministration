"""Append-only activity record for changes made through the Console.

One row per attempted change, written after the outcome is known. Rows hold names and
short outcome labels only: never passwords, tokens, CSV bodies or raw Portal responses.
The log is shared by every operator of this Console, not scoped to one account, so a
colleague can see what was changed while they were away.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import insert, select

from app.operations.records import new_id
from app.storage.database import Database, shielded
from app.storage.schema import console_audit_events as events

log = logging.getLogger("enterprise_console.audit")

Area = Literal["people", "groups", "roles", "settings"]
Outcome = Literal["done", "partial", "failed"]
PAGE_SIZE = 100
_AREAS = ("people", "groups", "roles", "settings")
_OUTCOMES = ("done", "partial", "failed")


def _clip(value: str, limit: int) -> str:
    # Single line, no control characters, bounded: this text is shown back to other operators.
    cleaned = " ".join(str(value).split())
    cleaned = "".join(ch for ch in cleaned if ch.isprintable())
    return cleaned[:limit]


@dataclass(frozen=True, slots=True)
class AuditEvent:
    id: str
    occurred_at: datetime
    portal: str
    actor: str
    area: str
    action: str
    target: str
    outcome: str
    detail: str


class AuditLog:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def record(
        self,
        *,
        portal: str,
        actor: str,
        area: Area,
        action: str,
        target: str = "",
        outcome: Outcome,
        detail: str = "",
    ) -> None:
        """Save one event. Never raises: a full or broken store must not hide a finished change."""
        if area not in _AREAS or outcome not in _OUTCOMES:
            raise ValueError("Unknown audit area or outcome.")
        values = {
            "id": new_id(),
            "occurred_at": datetime.now(UTC),
            "portal": _clip(portal, 512),
            "actor": _clip(actor, 128),
            "area": area,
            "action": _clip(action, 48),
            "target": _clip(target, 256),
            "outcome": outcome,
            "detail": _clip(detail, 400),
        }

        async def write() -> None:
            async with self._database.transaction() as session:
                await session.execute(insert(events).values(**values))

        try:
            await shielded(write())
        except Exception:
            # Name only the area and action so the failure itself leaks nothing.
            log.error("Activity record not saved (%s %s).", area, values["action"])

    async def recent(self, area: str | None = None) -> tuple[tuple[AuditEvent, ...], bool]:
        query = select(events).order_by(events.c.occurred_at.desc(), events.c.id.desc())
        if area is not None:
            if area not in _AREAS:
                raise ValueError("Unknown audit area.")
            query = query.where(events.c.area == area)
        async with self._database.transaction() as session:
            rows = (await session.execute(query.limit(PAGE_SIZE + 1))).all()
        limited = len(rows) > PAGE_SIZE
        return tuple(AuditEvent(**dict(row._mapping)) for row in rows[:PAGE_SIZE]), limited
