"""One authenticated transient native logging-settings read, with no write controls."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.dependencies import SignedInServices
from app.api.operations import Reader
from app.auth.errors import invalid_input
from app.monitoring.logs.log_settings_models import LogSettingsRequest, LogSettingsSnapshot
from app.operations.catalog import Operation

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])
INPUT_ERROR = "Choose exactly one configured Portal or Server source to read current logging settings."


@router.get("/log-settings", response_model=LogSettingsSnapshot, name=Operation.MONITORING_LOG_SETTINGS)
async def log_settings(
    request: Request,
    services: SignedInServices,
    lease: Reader,
    query: Annotated[LogSettingsRequest, Query()],
) -> LogSettingsSnapshot:
    if len(request.query_params.getlist("source")) != 1:
        raise invalid_input(INPUT_ERROR)
    try:
        result = await services.monitoring.log_settings(query.source)
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    lease.confirm()
    return result
