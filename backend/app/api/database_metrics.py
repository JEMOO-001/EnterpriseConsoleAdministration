"""Protected database reads; browser input can only select a configured source alias."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.operations import ActorOps, Reader
from app.auth.errors import ConsoleAuthError, invalid_input
from app.monitoring.hosts.database_models import (
    DatabaseCatalogRequest,
    DatabaseMetricRequest,
    DatabaseMetricResult,
    DatabaseSourceCatalog,
)
from app.monitoring.hosts.database_service import DatabaseReadDenied

router = APIRouter(prefix="/api/monitoring", tags=["database metrics"])
INPUT_ERROR = "Select a configured database metric source and try again."


@router.get("/database-sources", response_model=DatabaseSourceCatalog)
async def sources(
    request: Request,
    lease: Reader,
    operations: ActorOps,
    query: Annotated[DatabaseCatalogRequest, Query()],
) -> DatabaseSourceCatalog:
    runtime = request.app.state.database_metrics
    operator = operations.actor(lease)
    actor = runtime.actor(operator.portal, operator.username)
    return runtime.catalog(actor, confirm=lease.confirm)


@router.get("/database-metrics", response_model=DatabaseMetricResult)
async def metrics(
    request: Request,
    lease: Reader,
    operations: ActorOps,
    query: Annotated[DatabaseMetricRequest, Query()],
) -> DatabaseMetricResult:
    if len(request.query_params.getlist("source")) != 1:
        raise invalid_input(INPUT_ERROR)
    runtime = request.app.state.database_metrics
    operator = operations.actor(lease)
    actor = runtime.actor(operator.portal, operator.username)
    try:
        return await runtime.read(query.source, actor, confirm=lease.confirm)
    except DatabaseReadDenied:
        raise ConsoleAuthError(403, DatabaseReadDenied.code, DatabaseReadDenied.message) from None
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
