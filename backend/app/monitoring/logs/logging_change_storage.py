"""Bounded scalar-only event history; saved reads never mutate logging obligations."""

from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import select

from app.core.clock import Clock
from app.monitoring.logs.log_debug_status import AUXILIARY, STAGES
from app.monitoring.logs.log_debug_store import _actor
from app.monitoring.logs.logging_change_models import (
    LoggingChangeEvent,
    LoggingChangeHistory,
    LoggingChangeRequest,
    completed_change_hour,
)
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.schema import log_debug_actions as actions
from app.storage.schema import log_debug_events as events


def _utc(value: datetime) -> bool:
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() == timedelta(0)


def _invalid_evidence() -> OperationsError:
    return OperationsError(
        503,
        "LOGGING_CHANGE_HISTORY_INVALID",
        "Recorded logging change evidence could not be validated and was withheld.",
    )


class LoggingChangeStorage:
    def __init__(self, database: Database, *, clock: Clock | None = None):
        self._database, self._clock = database, clock or Clock()

    def _admit(
        self, query: LoggingChangeRequest, previous: datetime, confirm: Callable[[], None]
    ) -> datetime:
        confirm()
        now = self._clock.now()
        try:
            if not _utc(previous) or not _utc(now) or now < previous:
                raise ValueError("The change history read clock changed.")
            completed_change_hour(query, now)
        except ValueError:
            raise OperationsError(
                409,
                "LOGGING_CHANGE_CLOCK_CHANGED",
                "The change hour or UTC clock changed while reading. Choose a retained completed hour again.",
            ) from None
        return now

    @staticmethod
    def _project(row, query: LoggingChangeRequest, now: datetime) -> LoggingChangeEvent:
        try:
            if (
                row.action_id != row.joined_action_id
                or row.stage not in STAGES
                or type(row.action_version) is not int
                or row.action_version < 1
                or not all(
                    _utc(value) for value in (row.created_at, row.action_created_at, row.action_updated_at)
                )
                or not row.action_created_at <= row.action_updated_at <= now
                or not row.action_created_at <= row.created_at <= now
                or row.stage not in AUXILIARY
                and row.created_at > row.action_updated_at
                or not query.hour_start <= row.created_at < query.hour_start + timedelta(hours=1)
            ):
                raise ValueError("Invalid recorded logging event metadata.")
            return LoggingChangeEvent(
                id=row.id,
                action_id=row.action_id,
                source=row.source,
                stage=row.stage,
                recorded_at=row.created_at,
            )
        except (ValidationError, ValueError, TypeError, AttributeError, OverflowError):
            raise _invalid_evidence() from None

    async def read(
        self, actor: Actor, query: LoggingChangeRequest, *, confirm: Callable[[], None]
    ) -> LoggingChangeHistory:
        confirm()
        now = self._clock.now()
        query = completed_change_hour(query, now)
        if _actor(actor) != actor:
            raise ValueError("A canonical verified operator is required.")
        async with self._database.transaction() as session:
            now = self._admit(query, now, confirm)
            rows = (
                await session.execute(
                    select(
                        events.c.id,
                        events.c.action_id,
                        events.c.stage,
                        events.c.created_at,
                        actions.c.id.label("joined_action_id"),
                        actions.c.source,
                        actions.c.created_at.label("action_created_at"),
                        actions.c.updated_at.label("action_updated_at"),
                        actions.c.version.label("action_version"),
                    )
                    .select_from(events.join(actions, events.c.action_id == actions.c.id))
                    .where(
                        actions.c.portal == actor.portal,
                        actions.c.actor_key == actor.key,
                        actions.c.actor == actor.username,
                        actions.c.actor_key == actions.c.actor,
                        events.c.created_at >= query.hour_start,
                        events.c.created_at < query.hour_start + timedelta(hours=1),
                    )
                    .order_by(events.c.created_at, events.c.id)
                    .limit(201)
                )
            ).all()
            now = self._admit(query, now, confirm)
        now = self._admit(query, now, confirm)
        # Validate the extra row too: truncation is observed evidence, not a promise
        # that unread action state, native settings or complete history were checked.
        projected = [self._project(row, query, now) for row in rows]
        checked_at = self._admit(query, now, confirm)
        result = LoggingChangeHistory(
            hour_start=query.hour_start,
            hour_end=query.hour_start + timedelta(hours=1),
            checked_at=checked_at,
            events=projected[:200],
            truncated=len(projected) > 200,
        )
        confirm()
        return result
