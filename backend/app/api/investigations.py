"""One item's unified investigation timeline: owned Console records plus Portal-wide context."""

from datetime import datetime

from fastapi import APIRouter, Query, Request

from app.api.operations import DatabaseOps, Reader, record_id
from app.auth.errors import invalid_input
from app.core.clock import Clock
from app.monitoring.investigation_timeline import InvestigationTimelineService
from app.monitoring.investigation_timeline_models import (
    InvestigationTimeline,
    completed_timeline_window,
)
from app.operations.catalog import Operation

router = APIRouter(prefix="/api/investigations", tags=["investigations"])
INPUT_ERROR = "Choose a 32-character item ID and a completed UTC window of at most 7 days."


@router.get(
    "/{item_id}/timeline",
    response_model=InvestigationTimeline,
    name=Operation.INVESTIGATION_TIMELINE,
)
async def item_timeline(
    request: Request,
    item_id: str,
    lease: Reader,
    operations: DatabaseOps,
    since: datetime = Query(),  # noqa: B008  # FastAPI declares query params by calling Query() in the default
    until: datetime = Query(),  # noqa: B008  # FastAPI declares query params by calling Query() in the default
) -> InvestigationTimeline:
    if len(request.query_params.getlist("since")) != 1 or len(request.query_params.getlist("until")) != 1:
        raise invalid_input(INPUT_ERROR)
    item_id = record_id(item_id)
    now = Clock().now()
    try:
        since, until = completed_timeline_window(since, until, now)
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    result = await InvestigationTimelineService(operations.database).timeline(
        operations.actor(lease), item_id, since, until
    )
    lease.confirm()
    return result
