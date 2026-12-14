"""The Console activity record: a read-only list of recent changes, newest first."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app.api.operations import Reader
from app.storage.database import StorageUnavailable

router = APIRouter(prefix="/api/activity", tags=["activity"])
NO_STORE = {"Cache-Control": "no-store"}


class ActivityEvent(BaseModel):
    id: str
    occurred_at: str
    actor: str
    area: str
    action: str
    target: str
    outcome: str
    detail: str


class ActivityPage(BaseModel):
    events: list[ActivityEvent]
    limited: bool


@router.get("", response_model=ActivityPage)
async def activity(
    request: Request,
    lease: Reader,
    area: Annotated[str | None, Query(pattern="^(people|groups|roles|settings)$")] = None,
) -> ActivityPage:
    """Every operator of this Console sees the same record, so a colleague can see what changed."""
    log = getattr(request.app.state, "audit_log", None)
    if log is None:
        raise HTTPException(503, "The activity record is not available.")
    try:
        events, limited = await log.recent(area)
    except StorageUnavailable:
        raise HTTPException(503, "The activity record is not available.") from None
    return ActivityPage(
        events=[
            ActivityEvent(
                id=event.id,
                occurred_at=event.occurred_at.isoformat(),
                actor=event.actor,
                area=event.area,
                action=event.action,
                target=event.target,
                outcome=event.outcome,
                detail=event.detail,
            )
            for event in events
        ],
        limited=limited,
    )
