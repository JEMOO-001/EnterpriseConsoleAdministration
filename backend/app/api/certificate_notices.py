"""Private saved certificate validity notices. No arbitrary destination/native action."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.alerts.models import ApplyRequest
from app.alerts.notices.certificate_notice_models import (
    CertificateMaintenancePreview,
    CertificateMaintenanceRequest,
    CertificateMaintenanceRequestPage,
    CertificateMaintenanceRequestRecord,
    CertificateMaintenanceResult,
    CertificateNoticeAttempt,
    CertificateNoticeAttempts,
    CertificateNoticeHistory,
    CertificateNoticePreview,
    CertificateNoticeRequest,
    CertificateNoticeResult,
    CertificatePolicyState,
)
from app.alerts.notices.notice_limits import NOTICE_LAST_START
from app.api.alerts import no_query
from app.api.operations import AlertsOps, Changer, Reader, record_id, request_body
from app.auth.errors import invalid_input

router = APIRouter(prefix="/api/alerts/certificate-notices", tags=["certificate-notices"])
INPUT_ERROR = "Choose exact saved evidence, current private policy and an explicitly confirmed preview."


def page_query(request, start):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)


@router.get("/policy", response_model=CertificatePolicyState)
async def policy(request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.certificate_notices.policy(operations.actor(lease), lease.confirm)
    lease.confirm()
    return result


@router.get("/history", response_model=CertificateNoticeHistory)
async def history(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=NOTICE_LAST_START)] = 0,
):
    page_query(request, start)
    result = await operations.alerts.certificate_notices.history(
        operations.actor(lease), start, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/requests", response_model=CertificateNoticeAttempts)
async def requests(
    request: Request, lease: Reader, operations: AlertsOps, start: Annotated[int, Query(ge=0, le=120)] = 0
):
    page_query(request, start)
    result = await operations.alerts.certificate_notices.requests.page(
        operations.actor(lease), start, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/requests/{identifier}", response_model=CertificateNoticeAttempt)
async def request_record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.certificate_notices.requests.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/preview", response_model=CertificateNoticePreview, status_code=201)
async def preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, CertificateNoticeRequest)
    result = await operations.alerts.certificate_notices.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/apply", response_model=CertificateNoticeResult)
async def apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.certificate_notices.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/previews/{identifier}", response_model=CertificateNoticePreview)
async def receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.certificate_notices.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/records/{identifier}", response_model=CertificateNoticePreview)
async def record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.certificate_notices.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/maintenance/preview", response_model=CertificateMaintenancePreview, status_code=201)
async def maintenance_preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, CertificateMaintenanceRequest)
    result = await operations.alerts.certificate_notices.maintenance.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/maintenance/apply", response_model=CertificateMaintenanceResult)
async def maintenance_apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.certificate_notices.maintenance.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/previews/{identifier}", response_model=CertificateMaintenancePreview)
async def maintenance_receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.certificate_notices.maintenance.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/records/{identifier}", response_model=CertificateMaintenanceResult)
async def maintenance_record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.certificate_notices.maintenance.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/requests", response_model=CertificateMaintenanceRequestPage)
async def maintenance_requests(
    request: Request, lease: Reader, operations: AlertsOps, start: Annotated[int, Query(ge=0, le=1500)] = 0
):
    page_query(request, start)
    result = await operations.alerts.certificate_maintenance_requests_page(
        operations.actor(lease), start, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/requests/{identifier}", response_model=CertificateMaintenanceRequestRecord)
async def maintenance_request(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.certificate_maintenance_request_record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result
