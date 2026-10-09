"""Private retained diagnosis and explicit fixed, signed-in Portal performance reads."""

from fastapi import APIRouter

from app.api.dependencies import SignedInServices
from app.api.operations import Ops, Reader, record_id
from app.operations.catalog import Operation
from app.performance.models import PerformanceDiagnosis
from app.performance.probes import PerformanceProbeResult

router = APIRouter(prefix="/api/performance", tags=["performance"])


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


@router.get("/{trace_id}", response_model=PerformanceDiagnosis)
async def performance(trace_id: str, lease: Reader, operations: Ops) -> PerformanceDiagnosis:
    result = await operations.performance.read(
        operations.actor(lease), record_id(trace_id), confirm=lease.confirm
    )
    lease.confirm()
    return result
