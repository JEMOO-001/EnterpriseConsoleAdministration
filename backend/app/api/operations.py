"""Operation history, jobs, and schedules of the verified signed-in operator.

Reads need a signed-in session and are not session activity; changes also need the configured
origin and the session's CSRF token. Every record is looked up together with its owner, so an
unknown ID and another operator's ID get the same 404. A response is withheld (401) when the
session ends while storage is answering. Reading history never records a trace.
"""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal, TypeVar

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from app.api.auth import get_auth
from app.api.dependencies import get_operations
from app.auth.access import NOT_PERMITTED
from app.auth.errors import ConsoleAuthError, invalid_input
from app.auth.store import SessionLease
from app.clients.sharing import PortalAuthenticationError
from app.operations.catalog import Operation
from app.operations.explorer import explore_operations
from app.operations.models import (
    ConfigDriftReport,
    ConfigSnapshot,
    Job,
    JobRequest,
    JobsPage,
    OperationsCatalog,
    ReadinessReport,
    Schedule,
    ScheduleChange,
    ScheduleRequest,
    SchedulesPage,
    TraceDetail,
    TracesPage,
)
from app.operations.policy import OperationsError, not_found
from app.operations.protocols import (
    ActorOperations,
    AdminOperations,
    AlertsOperations,
    CohortOperations,
    DatabaseOperations,
    DataValidationOperations,
    HealthOperations,
    InventoryOperations,
    LogDebugOperations,
    MetricOperations,
    MonitoringOperations,
    PerformanceOperations,
    ReferencesOperations,
    SharingOperations,
    UsageOperations,
)
from app.storage.database import StorageUnavailable

router = APIRouter(prefix="/api", tags=["operations"])
INPUT_ERROR = "Check the status, operation, and page position filters and try again."
RECORD_ID = re.compile(r"[0-9a-f]{32}")
Model = TypeVar("Model", bound=BaseModel)

StatusFilter = Literal["", "running", "succeeded", "failed", "cancelled", "interrupted"]
OperationFilter = Literal[("",) + tuple(operation.value for operation in Operation)]
Start = Annotated[int, Query(ge=1, le=10000)]
Num = Annotated[int, Query(ge=1, le=50)]


def reader(request: Request) -> SessionLease:
    browser = request.app.state.browser
    browser.check_read(request)
    return get_auth(request).operator(browser.session_id(request), activity=False)


def changer(request: Request) -> SessionLease:
    browser = request.app.state.browser
    browser.check_mutation(request)
    auth = get_auth(request)
    record = auth.verify(browser.session_id(request), request.headers.get("x-csrf-token"))
    return auth.operator_of(record, activity=True)


def admin_only(request: Request) -> None:
    """Refuse a signed-in person whose Portal role is not an administrative one.

    Anyone without a valid session is left to the route's own checks, so their answers (and error
    codes) are unchanged; this only adds the Portal-role ceiling for signed-in people.
    """
    browser = request.app.state.browser
    try:
        lease = get_auth(request).operator(browser.session_id(request), activity=False)
    except (PortalAuthenticationError, ConsoleAuthError):
        return
    if not lease.access.admin:
        raise ConsoleAuthError(403, "NOT_PERMITTED", NOT_PERMITTED)


# The session is resolved before any input is examined.
Reader = Annotated[SessionLease, Depends(reader)]
Changer = Annotated[SessionLease, Depends(changer)]
# One alias per feature area (see app/operations/protocols.py). A router imports
# only the alias it serves, so a handler can only reach that feature's services
# plus the verified actor — never the whole Operations assembly. `Ops` itself
# is the operations router's own (admin) view.
Ops = Annotated[AdminOperations, Depends(get_operations)]
ActorOps = Annotated[ActorOperations, Depends(get_operations)]
AlertsOps = Annotated[AlertsOperations, Depends(get_operations)]
CohortOps = Annotated[CohortOperations, Depends(get_operations)]
DataValidationOps = Annotated[DataValidationOperations, Depends(get_operations)]
DatabaseOps = Annotated[DatabaseOperations, Depends(get_operations)]
HealthOps = Annotated[HealthOperations, Depends(get_operations)]
InventoryOps = Annotated[InventoryOperations, Depends(get_operations)]
LogDebugOps = Annotated[LogDebugOperations, Depends(get_operations)]
MetricOps = Annotated[MetricOperations, Depends(get_operations)]
MonitoringOps = Annotated[MonitoringOperations, Depends(get_operations)]
PerformanceOps = Annotated[PerformanceOperations, Depends(get_operations)]
ReferencesOps = Annotated[ReferencesOperations, Depends(get_operations)]
SharingOps = Annotated[SharingOperations, Depends(get_operations)]
UsageOps = Annotated[UsageOperations, Depends(get_operations)]


def record_id(value: str) -> str:
    if not RECORD_ID.fullmatch(value):
        raise not_found()
    return value


async def request_body(request: Request, model: type[Model]) -> Model:
    payload = await request.app.state.browser.read_json(request)
    try:
        return model.model_validate(payload)
    except ValidationError:
        raise invalid_input("The request body does not match the expected fields and value ranges.") from None


@router.get("/operations/catalog", response_model=OperationsCatalog)
async def operations_catalog(request: Request, lease: Reader, operations: Ops) -> OperationsCatalog:
    """Read-only export of the registered operation catalog, built from this app's own routes."""
    catalog = OperationsCatalog(
        operations=explore_operations(request.app),
        checked_at=datetime.now(UTC),
        scope=(f"Operation catalog for signed-in Portal user {lease.username} on {operations.portal_url}."),
    )
    lease.confirm()
    return catalog


@router.get("/operations/readiness", response_model=ReadinessReport)
async def operations_readiness(lease: Reader, operations: Ops) -> ReadinessReport:
    """Deployment readiness from existing evidence; Unknown is preserved where it is missing."""
    report = await operations.readiness.report(operations.actor(lease))
    lease.confirm()
    return report


@router.post("/operations/config-snapshots", response_model=ConfigSnapshot, status_code=201)
async def create_config_snapshot(lease: Changer, operations: Ops) -> ConfigSnapshot:
    """Record a hash-only fingerprint of the current configuration for later drift checks."""
    snapshot = await operations.config_drift.record(operations.actor(lease))
    lease.confirm()
    return snapshot


@router.get("/operations/config-drift", response_model=ConfigDriftReport)
async def config_drift(lease: Reader, operations: Ops) -> ConfigDriftReport:
    """Changed configuration keys since the latest snapshot; values and secrets are never shown."""
    report = await operations.config_drift.report(operations.actor(lease))
    lease.confirm()
    return report


@router.get("/traces", response_model=TracesPage)
async def traces(
    lease: Reader,
    operations: Ops,
    status: StatusFilter = "",
    operation: OperationFilter = "",
    start: Start = 1,
    num: Num = 20,
    target: str = "",
) -> TracesPage:
    if target and not RECORD_ID.fullmatch(target):
        raise invalid_input(INPUT_ERROR)
    page = await operations.traces.page(
        operations.actor(lease), status or None, operation or None, start, num, target or None
    )
    lease.confirm()
    return page


@router.get("/traces/{trace_id}", response_model=TraceDetail)
async def trace(trace_id: str, lease: Reader, operations: Ops) -> TraceDetail:
    detail = await operations.traces.detail(operations.actor(lease), record_id(trace_id))
    lease.confirm()
    if detail is None:
        raise not_found()
    return detail


@router.get("/jobs", response_model=JobsPage)
async def jobs(lease: Reader, operations: Ops, start: Start = 1, num: Num = 20) -> JobsPage:
    page = await operations.jobs.page(operations.actor(lease), start, num)
    lease.confirm()
    return page


@router.post("/jobs", response_model=Job, status_code=201)
async def create_job(request: Request, lease: Changer, operations: Ops) -> Job:
    body = await request_body(request, JobRequest)
    job = await operations.jobs.create(operations.actor(lease), body.kind)
    lease.confirm()
    return job


@router.post("/jobs/{job_id}/cancel", response_model=Job)
async def cancel_job(job_id: str, lease: Changer, operations: Ops) -> Job:
    job = await operations.jobs.cancel(operations.actor(lease), record_id(job_id))
    lease.confirm()
    return job


@router.post("/jobs/{job_id}/retry", response_model=Job, status_code=201)
async def retry_job(job_id: str, lease: Changer, operations: Ops) -> Job:
    job = await operations.jobs.retry(operations.actor(lease), record_id(job_id))
    lease.confirm()
    return job


@router.get("/schedules", response_model=SchedulesPage)
async def schedules(lease: Reader, operations: Ops) -> SchedulesPage:
    page = await operations.schedules.page(operations.actor(lease))
    lease.confirm()
    return page


@router.post("/schedules", response_model=Schedule, status_code=201)
async def create_schedule(request: Request, lease: Changer, operations: Ops) -> Schedule:
    body = await request_body(request, ScheduleRequest)
    schedule = await operations.schedules.create(operations.actor(lease), body)
    lease.confirm()
    return schedule


@router.patch("/schedules/{schedule_id}", response_model=Schedule)
async def change_schedule(schedule_id: str, request: Request, lease: Changer, operations: Ops) -> Schedule:
    schedule_id = record_id(schedule_id)
    body = await request_body(request, ScheduleChange)
    schedule = await operations.schedules.change(operations.actor(lease), schedule_id, body)
    lease.confirm()
    return schedule


def register_operations_errors(app: FastAPI) -> None:
    @app.exception_handler(OperationsError)
    async def operations_error(request: Request, exc: OperationsError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code})

    @app.exception_handler(StorageUnavailable)
    async def storage_unavailable(request: Request, exc: StorageUnavailable):
        return JSONResponse(status_code=503, content={"detail": exc.message, "code": exc.code})
