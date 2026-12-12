"""One explicit observed query capture and its actor-private sealed evidence."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.dependencies import SignedInServices
from app.api.operations import CohortOps, Reader, record_id
from app.auth.errors import invalid_input
from app.operations.catalog import Operation
from app.performance.cohort_history_models import CohortHistory, CohortHistoryRequest
from app.performance.cohort_models import CohortReport, CohortRunResponse
from app.performance.probe_models import ServiceProbeRequest

router = APIRouter(prefix="/api/performance/cohort-probes", tags=["performance"])
INPUT_ERROR = "Choose one configured service probe or a valid private capture reference."


@router.get("/run", response_model=CohortRunResponse, name=Operation.PERFORMANCE_OBSERVED_SERVICE_QUERY)
async def run(
    request: Request,
    services: SignedInServices,
    lease: Reader,
    query: Annotated[ServiceProbeRequest, Query()],
) -> CohortRunResponse:
    if set(request.query_params) != {"probe"} or len(request.query_params.getlist("probe")) != 1:
        raise invalid_input(INPUT_ERROR)
    if services.cohort_performance is None:
        raise RuntimeError("Signed-in observed service query capture is required.")
    result = await services.cohort_performance.run(query.probe)
    lease.confirm()
    return result


@router.get("/history", response_model=CohortHistory)
async def history(
    request: Request,
    lease: Reader,
    operations: CohortOps,
    query: Annotated[CohortHistoryRequest, Query()],
) -> CohortHistory:
    message = "Choose one completed aligned UTC capture hour within retained history."
    if set(request.query_params) != {"hour_start"} or len(request.query_params.getlist("hour_start")) != 1:
        raise invalid_input(message)
    try:
        result = await operations.cohorts.history(operations.actor(lease), query, confirm=lease.confirm)
    except ValueError:
        raise invalid_input(message) from None
    lease.confirm()
    return result


@router.get("/{trace_id}", response_model=CohortReport)
async def read(trace_id: str, request: Request, lease: Reader, operations: CohortOps) -> CohortReport:
    if request.query_params:
        raise invalid_input(INPUT_ERROR)
    result = await operations.cohorts.read(
        operations.actor(lease), record_id(trace_id), confirm=lease.confirm
    )
    lease.confirm()
    return result
