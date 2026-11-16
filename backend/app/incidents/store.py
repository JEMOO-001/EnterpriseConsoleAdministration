"""Owned SQL and bounded source projection; incident writes hold shared admission."""

import json
import re

from pydantic import ValidationError
from sqlalchemy import func, insert, select, update

from app.alerts.models import Evaluation
from app.alerts.rules.store import owned
from app.incidents.models import IncidentSummary, Member
from app.operations.policy import OperationsError
from app.storage.schema import alert_events, alert_heads, alert_previews, incident_events, incident_heads


def identifiers(row):
    try:
        values = json.loads(row.member_ids)
        if (
            type(values) is not list
            or not 1 <= len(values) <= 10
            or len(set(values)) != len(values)
            or any(type(value) is not str or not re.fullmatch("[0-9a-f]{32}", value) for value in values)
        ):
            raise ValueError()
        return values
    except (ValueError, TypeError):
        raise OperationsError(
            503, "INCIDENT_UNAVAILABLE", "The saved incident membership cannot be verified."
        ) from None


def opening(row):
    event = Evaluation.model_validate_json(row.payload)
    if event.outcome != "opened":
        return None
    if event.deduplicated:
        # A verified dependent duplicate is not its own opening; the root alert
        # it points at is the opening. It is skipped, not treated as incoherent.
        return None
    if (
        event.id != row.id
        or event.probe != row.probe
        or event.active_alert != row.id
        or event.alert_id != row.id
    ):
        raise ValueError("Incoherent saved opening.")
    return event


class IncidentRepository:
    async def head(self, session, actor, identifier):
        return (
            await session.execute(
                select(incident_heads).where(owned(incident_heads, actor), incident_heads.c.id == identifier)
            )
        ).first()

    async def capacity(self, session, actor):
        total = (await session.execute(select(func.count()).select_from(incident_heads))).scalar_one()
        personal = (
            await session.execute(
                select(func.count()).select_from(incident_heads).where(owned(incident_heads, actor))
            )
        ).scalar_one()
        return total < 1000 and personal < 100

    async def members(self, session, actor, ids):
        rows = (
            await session.execute(
                select(alert_events).where(owned(alert_events, actor), alert_events.c.id.in_(ids))
            )
        ).all()
        by_id = {row.id: row for row in rows}
        heads = (await session.execute(select(alert_heads).where(owned(alert_heads, actor)))).all()
        policies = {row.probe: row for row in heads}
        members, snapshots, times = [], [], []
        for identifier in ids:
            row = by_id.get(identifier)
            policy = None
            member = Member(id=identifier, verified_opening=False)
            if row is not None:
                try:
                    event = opening(row)
                    if event:
                        policy = policies.get(event.probe)
                        member = Member(
                            id=identifier,
                            verified_opening=True,
                            probe=event.probe,
                            opened_at=event.evaluated_at,
                            anchor_id=event.evidence.anchor_id,
                        )
                        times.append(event.evaluated_at)
                        if policy:
                            try:
                                last = Evaluation.model_validate_json(policy.last_evaluation)
                                times.append(last.evaluated_at)
                                if (
                                    last.probe == event.probe
                                    and last.revision <= policy.revision
                                    and last.active_alert == policy.active_alert
                                    and last.active_since == policy.active_since
                                ):
                                    member = Member.model_validate(
                                        {
                                            **member.model_dump(),
                                            "current_state": "active"
                                            if policy.active_alert == identifier
                                            else "not_current",
                                            "policy_revision": policy.revision,
                                        }
                                    )
                            except (ValidationError, ValueError):
                                # A limited current head must not erase the verified historical opening.
                                pass
                except (ValidationError, ValueError):
                    member = Member(id=identifier, verified_opening=False)
            members.append(member)
            snapshots.append((identifier, row.payload if row else None, tuple(policy) if policy else None))
        return members, snapshots, max(times) if times else None

    async def opening_rows(self, session, actor, start):
        return (
            await session.execute(
                select(alert_events)
                .where(owned(alert_events, actor))
                .order_by(alert_events.c.evaluated_at.desc(), alert_events.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()

    async def page(self, session, actor, start):
        return (
            await session.execute(
                select(incident_heads)
                .where(owned(incident_heads, actor))
                .order_by(incident_heads.c.updated_at.desc(), incident_heads.c.id.desc())
                .offset(start)
                .limit(21)
            )
        ).all()

    async def timeline(self, session, actor, identifier, start):
        return (
            (
                await session.execute(
                    select(incident_events.c.payload)
                    .where(owned(incident_events, actor), incident_events.c.incident_id == identifier)
                    .order_by(incident_events.c.revision.desc())
                    .offset(start)
                    .limit(21)
                )
            )
            .scalars()
            .all()
        )

    async def record(self, session, actor, identifier):
        return (
            await session.execute(
                select(incident_events.c.payload).where(
                    owned(incident_events, actor), incident_events.c.id == identifier
                )
            )
        ).scalar_one_or_none()

    async def save(self, session, actor, record, previous):
        values = dict(revision=record.revision, status=record.status, updated_at=record.changed_at)
        if previous is None:
            await session.execute(
                insert(incident_heads).values(
                    id=record.incident_id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    title=record.title,
                    member_ids=json.dumps([member.id for member in record.members]),
                    created_at=record.changed_at,
                    **values,
                )
            )
        else:
            result = await session.execute(
                update(incident_heads)
                .where(
                    owned(incident_heads, actor),
                    incident_heads.c.id == record.incident_id,
                    incident_heads.c.revision == previous.revision,
                    incident_heads.c.status == "open",
                )
                .values(**values)
            )
            if result.rowcount != 1:
                raise OperationsError(409, "INCIDENT_CHANGED", "Load the incident and preview again.")
        await session.execute(
            insert(incident_events).values(
                id=record.id,
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                incident_id=record.incident_id,
                revision=record.revision,
                changed_at=record.changed_at,
                payload=record.model_dump_json(),
            )
        )
        await session.execute(
            update(alert_previews)
            .where(
                owned(alert_previews, actor),
                alert_previews.c.id == record.id,
                alert_previews.c.kind == "incident",
            )
            .values(result=record.model_dump_json())
        )

    @staticmethod
    def summary(row):
        return IncidentSummary(
            id=row.id,
            title=row.title,
            revision=row.revision,
            status=row.status,
            member_count=len(identifiers(row)),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
