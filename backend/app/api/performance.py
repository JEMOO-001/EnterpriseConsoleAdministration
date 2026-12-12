"""Private retained diagnosis and explicit fixed, signed-in performance reads."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.dependencies import SignedInServices
from app.api.operations import PerformanceOps, Reader, record_id
from app.auth.errors import invalid_input
from app.operations.catalog import Operation
from app.performance.models import PerformanceDiagnosis
from app.performance.probe_models import ServerProbeRequest, ServiceProbeOption, ServiceProbeRequest
from app.performance.probes import PerformanceProbeResult
from app.performance.service_lifecycle_models import ServiceLifecycleReport

router = APIRouter(prefix="/api/performance", tags=["performance"])
INPUT_ERROR = "Check the configured performance selection and try again."


@router.get(
    "/probes/portal-information",
    response_model=PerformanceProbeResult,
    name=Operation.PERFORMANCE_INFORMATION,
)
async def portal_information_probe(services: SignedInServices) -> PerformanceProbeResult:
    if services.performance is None:
        raise RuntimeError("Signed-in performance probe services are required.")
    return await services.performance.run("portal-information")


@router.get("/probes/portal-search", response_model=PerformanceProbeResult, name=Operation.PERFORMANCE_SEARCH)
async def portal_search_probe(services: SignedInServices) -> PerformanceProbeResult:
    if services.performance is None:
        raise RuntimeError("Signed-in performance probe services are required.")
    return await services.performance.run("portal-search")


@router.get(
    "/probes/server-information",
    response_model=PerformanceProbeResult,
    name=Operation.PERFORMANCE_SERVER_INFORMATION,
)
async def server_information_probe(
    services: SignedInServices, query: Annotated[ServerProbeRequest, Query()]
) -> PerformanceProbeResult:
    if services.server_performance is None:
        raise RuntimeError("Signed-in Server performance probe services are required.")
    return await services.server_performance.run(query.source)


@router.get("/service-probes", response_model=list[ServiceProbeOption])
def service_probe_catalog(request: Request, lease: Reader) -> list[ServiceProbeOption]:
    lease.confirm()
    result = request.app.state.connections.service_probe_options()
    lease.confirm()
    return result


@router.get(
    "/probes/service-empty-count",
    response_model=PerformanceProbeResult,
    name=Operation.PERFORMANCE_SERVICE_EMPTY_COUNT,
)
async def service_query_probe(
    request: Request, services: SignedInServices, query: Annotated[ServiceProbeRequest, Query()]
) -> PerformanceProbeResult:
    if len(request.query_params.getlist("probe")) != 1:
        raise invalid_input(INPUT_ERROR)
    if services.service_performance is None:
        raise RuntimeError("Signed-in service query probe services are required.")
    return await services.service_performance.run(query.probe)


@router.get(
    "/service-lifecycle",
    response_model=ServiceLifecycleReport,
    name=Operation.PERFORMANCE_SERVICE_LIFECYCLE,
)
async def service_lifecycle(
    request: Request,
    services: SignedInServices,
    lease: Reader,
    query: Annotated[ServiceProbeRequest, Query()],
) -> ServiceLifecycleReport:
    if set(request.query_params) != {"probe"} or len(request.query_params.getlist("probe")) != 1:
        raise invalid_input(INPUT_ERROR)
    if services.service_lifecycle is None:
        raise RuntimeError("Signed-in service lifecycle inspection is required.")
    result = await services.service_lifecycle.read(query.probe)
    lease.confirm()
    return result


@router.get("/{trace_id}", response_model=PerformanceDiagnosis)
async def performance(trace_id: str, lease: Reader, operations: PerformanceOps) -> PerformanceDiagnosis:
    result = await operations.performance.read(
        operations.actor(lease), record_id(trace_id), confirm=lease.confirm
    )
    lease.confirm()
    return result
