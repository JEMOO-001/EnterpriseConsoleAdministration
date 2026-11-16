"""Explicit governed Data Store validation; no recheck, replay, rollback or settlement endpoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Request

from app.api.operations import Changer, DataValidationOps, Reader, record_id, request_body
from app.auth.errors import invalid_input
from app.auth.store import SessionLease
from app.inventory.data_validation_models import (
    DataValidationEmptyRequest,
    DataValidationHistory,
    DataValidationOptions,
    DataValidationPreview,
    DataValidationPreviewRequest,
    DataValidationStatus,
)
from app.inventory.data_validation_service import DataValidationService
from app.operations.catalog import Operation
from app.operations.runtime import Operations

router = APIRouter(prefix="/api/inventory/data-validation", tags=["inventory"])
INPUT_ERROR = "Choose a granted configured Server or Data Store selector, or use the unchanged saved action."


def _no_query(request: Request) -> None:
    if request.query_params:
        raise invalid_input(INPUT_ERROR)


@asynccontextmanager
async def _action(
    request: Request, lease: SessionLease, operations: Operations, operation: Operation
) -> AsyncIterator[tuple[DataValidationService, str]]:
    # The very same verified mutation lease owns the trace and every native client.
    async with operations.traces.record_request(operations.actor(lease), operation) as recorder:
        request.state.console_trace_id = recorder.trace_id
        _no_query(request)
        yield operations.data_validation.for_session(lease, recorder), recorder.trace_id
    lease.confirm()


@router.get("/options", response_model=DataValidationOptions)
async def options(request: Request, lease: Reader, operations: DataValidationOps) -> DataValidationOptions:
    _no_query(request)
    result = operations.data_validation.for_session(lease).options()
    lease.confirm()
    return result


@router.get("", response_model=DataValidationHistory)
async def history(request: Request, lease: Reader, operations: DataValidationOps) -> DataValidationHistory:
    _no_query(request)
    result = await operations.data_validation.for_session(lease).history()
    lease.confirm()
    return result


@router.post("/previews", response_model=DataValidationPreview, status_code=201)
async def preview(request: Request, lease: Changer, operations: DataValidationOps) -> DataValidationPreview:
    async with _action(request, lease, operations, Operation.DATA_VALIDATION_PREVIEW) as (service, trace):
        body = await request_body(request, DataValidationPreviewRequest)
        result = await service.preview(body, trace)
    return result


@router.post("/{action_id}/apply", response_model=DataValidationStatus)
async def apply(
    action_id: str, request: Request, lease: Changer, operations: DataValidationOps
) -> DataValidationStatus:
    async with _action(request, lease, operations, Operation.DATA_VALIDATION_APPLY) as (service, trace):
        action_id = record_id(action_id)
        await request_body(request, DataValidationEmptyRequest)
        result = await service.apply(action_id, trace)
    return result


@router.get("/{action_id}", response_model=DataValidationStatus)
async def status(
    action_id: str, request: Request, lease: Reader, operations: DataValidationOps
) -> DataValidationStatus:
    _no_query(request)
    result = await operations.data_validation.for_session(lease).status(record_id(action_id))
    lease.confirm()
    return result
