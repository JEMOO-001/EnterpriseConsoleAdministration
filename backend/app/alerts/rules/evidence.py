"""Strict minimal evidence projection; no raw job body is copied into alert history."""

from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StrictBool, StrictStr, ValidationError

from app.alerts.models import Evidence, Observation, Probe
from app.clients.portal import PORTAL_PROBES
from app.health.models import HealthStatus, overall_status
from app.operations.records import Actor

WINDOW = timedelta(minutes=30)
SCOPE = "Public Portal endpoint reachability from the Console host, collected by a Console job"
PATHS = {probe.id: probe.path for probe in PORTAL_PROBES}


class SavedCheck(BaseModel):
    id: Probe
    endpoint: StrictStr
    status: Literal["healthy", "degraded", "down", "unknown"]
    checked_at: AwareDatetime


class SavedHealth(BaseModel):
    trace_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$", strict=True)]
    portal_url: StrictStr
    read_only: StrictBool
    scope: Literal[SCOPE]
    checked_at: AwareDatetime
    status: HealthStatus
    checks: list[SavedCheck] = Field(min_length=2, max_length=2)


def project(row, actor: Actor, probe: Probe, now: datetime) -> Observation:
    observation = Observation(job_id=row.id, finished_at=row.finished_at)
    # Cancelled/interrupted work has no complete collection witness. Failed jobs can
    # still hold a valid target check when the other fixed probe is Unknown.
    if row.status not in ("succeeded", "failed") or row.started_at is None:
        return observation
    try:
        if not row.result or len(row.result.encode("utf-8")) > 16 * 1024:
            return observation
        body = SavedHealth.model_validate_json(row.result)
        if (
            body.trace_id != row.trace_id
            or Actor.of(body.portal_url, actor.username) != actor
            or not body.read_only
            or {check.id for check in body.checks} != set(PATHS)
            or body.status != overall_status(body.checks)
            or not row.created_at <= row.started_at <= body.checked_at <= row.finished_at <= now
        ):
            return observation
        for check in body.checks:
            if (
                check.endpoint != f"{body.portal_url}/{PATHS[check.id]}"
                or not row.started_at <= check.checked_at <= body.checked_at
            ):
                return observation
        target = next(check for check in body.checks if check.id == probe)
        if not now - WINDOW <= target.checked_at <= now:
            return observation
        return observation.model_copy(
            update={"trace_id": body.trace_id, "observed_at": target.checked_at, "state": target.status}
        )
    except (ValidationError, ValueError, UnicodeError):
        return observation


def evidence(rows, actor: Actor, probe: Probe, now: datetime) -> Evidence:
    observations = [project(row, actor, probe, now) for row in rows]
    decision = "unknown"
    # Latest completion order is deliberately not silently re-sorted by result time.
    # Overlapping jobs that report checks out of order remain insufficient evidence.
    for count, expected, result in ((3, "down", "down"), (2, "healthy", "healthy")):
        chosen = observations[:count]
        if (
            len(chosen) == count
            and all(item.state == expected and item.observed_at is not None for item in chosen)
            and len({item.trace_id for item in chosen}) == count
            and all(a.observed_at > b.observed_at for a, b in zip(chosen, chosen[1:], strict=False))
        ):
            decision = result
            break
    return Evidence(anchor_id=rows[0].id, observations=observations, decision=decision)
