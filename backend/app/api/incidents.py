"""Owned incident assertions and timeline only; no native side effect."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.alerts.models import ApplyRequest
from app.api.operations import AlertsOps, Changer, Reader, record_id, request_body
from app.auth.errors import invalid_input
from app.incidents.models import (
    IncidentDetail,
    IncidentPreview,
    IncidentRecord,
    IncidentRequest,
    IncidentsPage,
    OpeningsPage,
)
from app.incidents.request_models import REQUEST_OWNER_LIMIT, IncidentRequestPage, IncidentRequestRecord

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


def page_query(request, start, maximum):
    if (
        set(request.query_params) - {"start"}
        or len(request.query_params.getlist("start")) > 1
        or start % 20
        or start > maximum
    ):
        raise invalid_input("Choose a valid private incident page.")


def no_query(request):
    if request.query_params:
        raise invalid_input("This incident request does not accept query fields.")


@router.get("", response_model=IncidentsPage)
async def page(
    request: Request, lease: Reader, operations: AlertsOps, start: Annotated[int, Query(ge=0, le=100)] = 0
):
    page_query(request, start, 100)
    result = await operations.alerts.incidents.page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/openings", response_model=OpeningsPage)
async def openings(
    request: Request, lease: Reader, operations: AlertsOps, start: Annotated[int, Query(ge=0, le=2200)] = 0
):
    page_query(request, start, 2200)
    result = await operations.alerts.incidents.openings(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/requests", response_model=IncidentRequestPage)
async def requests(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=REQUEST_OWNER_LIMIT)] = 0,
):
    page_query(request, start, REQUEST_OWNER_LIMIT)
    result = await operations.alerts.incidents.requests.page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/requests/{identifier}", response_model=IncidentRequestRecord)
async def recorded_request(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.incidents.requests.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/preview", response_model=IncidentPreview, status_code=201)
async def preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, IncidentRequest)
    result = await operations.alerts.incidents.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/apply", response_model=IncidentRecord)
async def apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.incidents.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/previews/{identifier}", response_model=IncidentPreview)
async def receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.incidents.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/records/{identifier}", response_model=IncidentRecord)
async def record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.incidents.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/{identifier}", response_model=IncidentDetail)
async def detail(
    identifier: str,
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=100)] = 0,
):
    page_query(request, start, 100)
    result = await operations.alerts.incidents.detail(
        operations.actor(lease), record_id(identifier), start, lease.confirm
    )
    lease.confirm()
    return result
