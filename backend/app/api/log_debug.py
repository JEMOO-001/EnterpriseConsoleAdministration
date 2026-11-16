"""Explicit governed logging actions; no restoration, replay or settlement endpoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Request

from app.api.operations import Changer, LogDebugOps, Reader, record_id, request_body
from app.auth.errors import invalid_input
from app.auth.store import SessionLease
from app.monitoring.logs.log_debug_api_models import (
    LogDebugActionStatus,
    LogDebugEmptyRequest,
    LogDebugPreviewRequest,
    LogDebugPreviewResponse,
)
from app.monitoring.logs.log_debug_service import LogDebugService
from app.operations.catalog import Operation
from app.operations.runtime import Operations

router = APIRouter(prefix="/api/monitoring/log-debug", tags=["monitoring"])
INPUT_ERROR = "Choose a configured logging source or use the unchanged saved action."


def _no_query(request: Request) -> None:
    if request.query_params:
        raise invalid_input(INPUT_ERROR)


@asynccontextmanager
async def _action(
    request: Request, lease: SessionLease, operations: Operations, operation: Operation
) -> AsyncIterator[LogDebugService]:
    # Use the very same verified mutation lease for the trace and every native client.
    async with operations.traces.record_request(operations.actor(lease), operation) as recorder:
        request.state.console_trace_id = recorder.trace_id
        _no_query(request)
        yield operations.log_debug.for_session(lease, recorder)
    lease.confirm()


@router.post("/previews", response_model=LogDebugPreviewResponse, status_code=201)
async def preview(request: Request, lease: Changer, operations: LogDebugOps) -> LogDebugPreviewResponse:
    async with _action(request, lease, operations, Operation.LOG_DEBUG_PREVIEW) as service:
        body = await request_body(request, LogDebugPreviewRequest)
        result = await service.preview(body.source)
    return result


@router.post("/{action_id}/apply", response_model=LogDebugActionStatus)
async def apply(
    action_id: str, request: Request, lease: Changer, operations: LogDebugOps
) -> LogDebugActionStatus:
    async with _action(request, lease, operations, Operation.LOG_DEBUG_APPLY) as service:
        action_id = record_id(action_id)
        await request_body(request, LogDebugEmptyRequest)
        result = await service.apply(action_id)
    return result


@router.get("/{action_id}", response_model=LogDebugActionStatus)
async def status(
    action_id: str, request: Request, lease: Reader, operations: LogDebugOps
) -> LogDebugActionStatus:
    _no_query(request)
    result = await operations.log_debug.for_session(lease).status(record_id(action_id))
    lease.confirm()
    return result


@router.post("/{action_id}/recheck", response_model=LogDebugActionStatus)
async def recheck(
    action_id: str, request: Request, lease: Changer, operations: LogDebugOps
) -> LogDebugActionStatus:
    async with _action(request, lease, operations, Operation.LOG_DEBUG_RECHECK) as service:
        action_id = record_id(action_id)
        await request_body(request, LogDebugEmptyRequest)
        result = await service.recheck(action_id)
    return result
