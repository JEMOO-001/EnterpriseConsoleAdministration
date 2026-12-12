"""Actor-private capture history under current exact metric-source grants."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.operations import MetricOps, Reader
from app.auth.errors import invalid_input
from app.core.clock import Clock
from app.monitoring.metrics.metric_history_models import (
    MetricCaptureHistory,
    MetricCaptureHistoryRequest,
    completed_capture_hour,
)
from app.monitoring.metrics.metric_history_storage import MetricCaptureHistoryStorage
from app.operations.policy import OperationsError

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])
INPUT_ERROR = (
    "Choose a granted metric source and a completed aligned UTC capture hour within the last 14 days."
)


@router.get("/metric-history", response_model=MetricCaptureHistory)
async def metric_history(
    request: Request,
    lease: Reader,
    operations: MetricOps,
    query: Annotated[MetricCaptureHistoryRequest, Query()],
) -> MetricCaptureHistory:
    if any(
        len(request.query_params.getlist(field)) != 1 for field in MetricCaptureHistoryRequest.model_fields
    ):
        raise invalid_input(INPUT_ERROR)
    try:
        query = completed_capture_hour(query, Clock().now())
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    actor = operations.actor(lease)
    fingerprint = operations.metric_sources.fingerprint(actor, query, confirm=lease.confirm)

    def confirm() -> None:
        if operations.metric_sources.fingerprint(actor, query, confirm=lease.confirm) != fingerprint:
            raise OperationsError(
                403, "METRIC_SOURCE_CHANGED", "The configured metric source changed during the retained read."
            )

    try:
        result = await MetricCaptureHistoryStorage(operations.database).read(
            actor, query, source_fingerprint=fingerprint, confirm=confirm
        )
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    confirm()
    return result
