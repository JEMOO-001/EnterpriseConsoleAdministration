"""Current explicitly configured resource relations under separate source grants."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.dependencies import SignedInServices
from app.api.operations import Reader, UsageOps
from app.auth.errors import invalid_input
from app.monitoring.usage.usage_association_models import UsageAssociationReport, UsageAssociationRequest
from app.monitoring.usage.usage_associations import UsageAssociationService
from app.operations.catalog import Operation

router = APIRouter(prefix="/api/monitoring/history", tags=["monitoring"])
INPUT_ERROR = "Choose one current visible Server report and average-response resource."


@router.get("/associations", response_model=UsageAssociationReport, name=Operation.MONITORING_REPORT)
async def associations(
    request: Request,
    services: SignedInServices,
    lease: Reader,
    operations: UsageOps,
    query: Annotated[UsageAssociationRequest, Query()],
) -> UsageAssociationReport:
    if set(request.query_params) != set(UsageAssociationRequest.model_fields) or any(
        len(request.query_params.getlist(field)) != 1 for field in UsageAssociationRequest.model_fields
    ):
        raise invalid_input(INPUT_ERROR)
    try:
        result = await UsageAssociationService(
            request.app.state.usage_association_settings,
            services.monitoring,
            operations.metric_sources,
            operations.actor(lease),
            lease.confirm,
        ).read(query)
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    lease.confirm()
    return result
