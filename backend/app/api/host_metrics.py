"""Protected host reads accept one configured alias and no backend credentials."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.operations import ActorOps, Reader
from app.auth.errors import ConsoleAuthError, invalid_input
from app.monitoring.hosts.host_models import (
    HostCatalogRequest,
    HostMetricRequest,
    HostMetricResult,
    HostSourceCatalog,
)
from app.monitoring.hosts.host_runtime import HostReadDenied

router = APIRouter(prefix="/api/monitoring", tags=["host metrics"])
INPUT_ERROR = "Select a configured host telemetry source and try again."


@router.get("/host-sources", response_model=HostSourceCatalog)
async def sources(
    request: Request, lease: Reader, operations: ActorOps, query: Annotated[HostCatalogRequest, Query()]
) -> HostSourceCatalog:
    runtime = request.app.state.host_metrics
    operator = operations.actor(lease)
    return runtime.catalog(runtime.actor(operator.portal, operator.username), confirm=lease.confirm)


@router.get("/host-metrics", response_model=HostMetricResult)
async def metrics(
    request: Request, lease: Reader, operations: ActorOps, query: Annotated[HostMetricRequest, Query()]
) -> HostMetricResult:
    if len(request.query_params.getlist("source")) != 1:
        raise invalid_input(INPUT_ERROR)
    runtime = request.app.state.host_metrics
    operator = operations.actor(lease)
    try:
        return await runtime.read(
            query.source, runtime.actor(operator.portal, operator.username), confirm=lease.confirm
        )
    except HostReadDenied:
        raise ConsoleAuthError(403, HostReadDenied.code, HostReadDenied.message) from None
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
