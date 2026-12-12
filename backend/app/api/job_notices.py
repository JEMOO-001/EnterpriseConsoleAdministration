"""Private local job notifications and separately scoped maintenance; no native calls."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.alerts.models import ApplyRequest
from app.alerts.notices.job_attempt_models import ATTEMPT_LAST_START, JobAttemptHistory, JobNoticeAttempt
from app.alerts.notices.job_failure_models import JobKind
from app.alerts.notices.job_notice_models import (
    JobMaintenancePreview,
    JobMaintenanceRequest,
    JobMaintenanceResult,
    JobNoticeHistory,
    JobNoticePreview,
    JobNoticeRequest,
    JobNoticeResult,
    JobPolicyState,
)
from app.alerts.notices.maintenance_request_models import (
    REQUEST_OWNER_LIMIT as MAINTENANCE_REQUEST_OWNER_LIMIT,
)
from app.alerts.notices.maintenance_request_models import (
    MaintenanceRequestPage,
    MaintenanceRequestRecord,
)
from app.alerts.notices.notice_limits import NOTICE_LAST_START
from app.api.alerts import no_query
from app.api.operations import AlertsOps, Changer, Reader, record_id, request_body
from app.auth.errors import invalid_input

router = APIRouter(prefix="/api/alerts/job-notices", tags=["job-notices"])
INPUT_ERROR = "Choose a saved failed job, current policy and an explicitly confirmed local preview."


@router.get("/policies/{kind}", response_model=JobPolicyState)
async def policy(kind: JobKind, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.notices.policy(operations.actor(lease), kind, lease.confirm)
    lease.confirm()
    return result


@router.get("/history", response_model=JobNoticeHistory)
async def history(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=NOTICE_LAST_START)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.notices.history(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/attempts", response_model=JobAttemptHistory)
async def attempts(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=ATTEMPT_LAST_START)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.notices.attempts.history(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/attempts/{identifier}", response_model=JobNoticeAttempt)
async def attempt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.notices.attempts.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/preview", response_model=JobNoticePreview, status_code=201)
async def preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, JobNoticeRequest)
    result = await operations.alerts.notices.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/apply", response_model=JobNoticeResult)
async def apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.notices.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/previews/{identifier}", response_model=JobNoticePreview)
async def receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.notices.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/records/{identifier}", response_model=JobNoticePreview)
async def record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.notices.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/requests", response_model=MaintenanceRequestPage)
async def maintenance_requests(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=MAINTENANCE_REQUEST_OWNER_LIMIT)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.job_notice_maintenance_requests_page(
        operations.actor(lease), start, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/requests/{identifier}", response_model=MaintenanceRequestRecord)
async def maintenance_request(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.job_notice_maintenance_request_record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/maintenance/preview", response_model=JobMaintenancePreview, status_code=201)
async def maintenance_preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, JobMaintenanceRequest)
    result = await operations.alerts.notices.maintenance.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/maintenance/apply", response_model=JobMaintenanceResult)
async def maintenance_apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.notices.maintenance.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/previews/{identifier}", response_model=JobMaintenancePreview)
async def maintenance_receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.notices.maintenance.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/records/{identifier}", response_model=JobMaintenanceResult)
async def maintenance_record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.notices.maintenance.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result
