"""Private recorded logging events; no native read or mutation authority."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.operations import DatabaseOps, Reader
from app.auth.errors import invalid_input
from app.core.clock import Clock
from app.monitoring.logs.logging_change_models import (
    LoggingChangeHistory,
    LoggingChangeRequest,
    completed_change_hour,
)
from app.monitoring.logs.logging_change_storage import LoggingChangeStorage

router = APIRouter(prefix="/api/monitoring/history", tags=["monitoring"])
INPUT_ERROR = "Choose one completed aligned UTC hour within the last 90 days for recorded Console changes."


@router.get("/logging-changes", response_model=LoggingChangeHistory)
async def logging_changes(
    request: Request,
    lease: Reader,
    operations: DatabaseOps,
    query: Annotated[LoggingChangeRequest, Query()],
) -> LoggingChangeHistory:
    if len(request.query_params.getlist("hour_start")) != 1:
        raise invalid_input(INPUT_ERROR)
    try:
        query = completed_change_hour(query, Clock().now())
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    try:
        result = await LoggingChangeStorage(operations.database).read(
            operations.actor(lease), query, confirm=lease.confirm
        )
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    lease.confirm()
    return result
