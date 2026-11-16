"""Storage-only private alert evaluation; no collection or external delivery."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.alerts.models import (
    HISTORY_PAGE_SIZE,
    RECENT_HISTORY_LAST_START,
    AlertsStatus,
    ApplyRequest,
    Evaluation,
    History,
    Preview,
    PreviewRequest,
    Probe,
    QuietHoursRule,
)
from app.alerts.notices.archive_request_models import REQUEST_OWNER_LIMIT as ARCHIVE_REQUEST_OWNER_LIMIT
from app.alerts.notices.archive_request_models import ArchiveRequestPage, ArchiveRequestRecord
from app.alerts.notices.evaluation_request_models import (
    REQUEST_OWNER_LIMIT,
    EvaluationRequest,
    EvaluationRequestPage,
)
from app.alerts.notices.job_failure_models import FAILURE_START_MAX, JobFailurePage
from app.alerts.notices.maintenance_request_models import (
    REQUEST_OWNER_LIMIT as MAINTENANCE_REQUEST_OWNER_LIMIT,
)
from app.alerts.notices.maintenance_request_models import (
    MaintenanceRequestPage,
    MaintenanceRequestRecord,
)
from app.alerts.rules.archive_models import ArchivePreview, ArchiveRequest, ArchiveResult
from app.alerts.rules.certificate_models import LAST_START as CERTIFICATE_LAST_START
from app.alerts.rules.certificate_models import CertificateEvidencePage
from app.alerts.rules.maintenance_models import MaintenancePreview, MaintenanceRequest, MaintenanceResult
from app.alerts.rules.notifications import (
    NOTIFICATION_START_MAX,
    Delivery,
    NotificationDeliveryPage,
)
from app.alerts.rules.quiet_hours_models import QuietHoursPreview, QuietHoursRequest, QuietHoursResult
from app.alerts.rules.recovery_models import OUTCOME_START_MAX, SavedOutcome, SavedOutcomePage
from app.api.operations import AlertsOps, Changer, Reader, record_id, request_body
from app.auth.errors import invalid_input

router = APIRouter(prefix="/api/alerts", tags=["alerts"])
INPUT_ERROR = "Use a current private preview and explicit confirmation."


def no_query(request: Request):
    if request.query_params:
        raise invalid_input(INPUT_ERROR)


@router.get("", response_model=AlertsStatus)
async def status(request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.status(operations.actor(lease), lease.confirm)
    lease.confirm()
    return result


@router.get("/history", response_model=History)
async def history(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=2000)] = 0,
    view: Literal["recent", "archived"] = "recent",
):
    if (
        set(request.query_params) - {"start", "view"}
        or len(request.query_params.getlist("start")) > 1
        or len(request.query_params.getlist("view")) > 1
        or start % HISTORY_PAGE_SIZE
        or (view == "recent" and start > RECENT_HISTORY_LAST_START)
    ):
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.history(operations.actor(lease), start, lease.confirm, view)
    lease.confirm()
    return result


@router.get("/certificate-evidence/{identifier}", response_model=CertificateEvidencePage)
async def certificate_evidence(
    identifier: str,
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=CERTIFICATE_LAST_START)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.certificates.read(
        operations.actor(lease), record_id(identifier), start, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/job-failures", response_model=JobFailurePage)
async def job_failures(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=FAILURE_START_MAX)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.job_failures.page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/requests", response_model=EvaluationRequestPage)
async def requests(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=REQUEST_OWNER_LIMIT)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.evaluation_requests_page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/requests/{identifier}", response_model=EvaluationRequest)
async def evaluation_request(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.evaluation_request_record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/records", response_model=SavedOutcomePage)
async def outcome_page(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=OUTCOME_START_MAX)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.outcomes.page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/records/{identifier}", response_model=SavedOutcome)
async def outcome_record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.outcomes.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/preview", response_model=Preview, status_code=201)
async def preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, PreviewRequest)
    result = await operations.alerts.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/previews/{identifier}", response_model=Preview)
async def receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/evaluate", response_model=Evaluation)
async def evaluate(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/notifications", response_model=NotificationDeliveryPage)
async def notifications(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=NOTIFICATION_START_MAX)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.notifications.page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/notifications/{identifier}", response_model=Delivery)
async def notification_record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.notifications.record_for(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/quiet-hours/preview", response_model=QuietHoursPreview, status_code=201)
async def quiet_hours_preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, QuietHoursRequest)
    result = await operations.alerts.quiet_hours.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/quiet-hours/apply", response_model=QuietHoursResult)
async def quiet_hours_apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.quiet_hours.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/quiet-hours/previews/{identifier}", response_model=QuietHoursPreview)
async def quiet_hours_receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.quiet_hours.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/quiet-hours/{probe}", response_model=QuietHoursRule)
async def quiet_hours_rule(probe: Probe, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.quiet_hours.read(operations.actor(lease), probe, lease.confirm)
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
    result = await operations.alerts.maintenance_requests_page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/maintenance/requests/{identifier}", response_model=MaintenanceRequestRecord)
async def maintenance_request(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.maintenance_request_record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/maintenance/preview", response_model=MaintenancePreview, status_code=201)
async def maintenance_preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, MaintenanceRequest)
    result = await operations.alerts.maintenance.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/maintenance/apply", response_model=MaintenanceResult)
async def maintenance_apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.maintenance.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/previews/{identifier}", response_model=MaintenancePreview)
async def maintenance_receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.maintenance.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/maintenance/records/{identifier}", response_model=MaintenanceResult)
async def maintenance_record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.maintenance.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/archive/requests", response_model=ArchiveRequestPage)
async def archive_requests(
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=ARCHIVE_REQUEST_OWNER_LIMIT)] = 0,
):
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1 or start % 20:
        raise invalid_input(INPUT_ERROR)
    result = await operations.alerts.archive_requests_page(operations.actor(lease), start, lease.confirm)
    lease.confirm()
    return result


@router.get("/archive/requests/{identifier}", response_model=ArchiveRequestRecord)
async def archive_request(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.archive_request_record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.post("/archive/preview", response_model=ArchivePreview, status_code=201)
async def archive_preview(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ArchiveRequest)
    result = await operations.alerts.archives.preview(
        operations.actor(lease), lease.session_reference(), body, lease.confirm
    )
    lease.confirm()
    return result


@router.post("/archive/apply", response_model=ArchiveResult)
async def archive_apply(request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    result = await operations.alerts.archives.apply(
        operations.actor(lease), lease.session_reference(), body.preview_id, lease.confirm
    )
    lease.confirm()
    return result


@router.get("/archive/previews/{identifier}", response_model=ArchivePreview)
async def archive_receipt(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.archives.receipt(
        operations.actor(lease), lease.session_reference(), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result


@router.get("/archive/records/{identifier}", response_model=ArchiveResult)
async def archive_record(identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    result = await operations.alerts.archives.record(
        operations.actor(lease), record_id(identifier), lease.confirm
    )
    lease.confirm()
    return result
