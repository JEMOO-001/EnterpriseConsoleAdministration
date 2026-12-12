"""Fresh native visibility before any actor-private retained usage lookup."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.dependencies import SignedInServices
from app.api.operations import DatabaseOps, Reader
from app.auth.errors import invalid_input
from app.core.clock import Clock
from app.monitoring.context import UsageLogContextService
from app.monitoring.context_models import UsageLogContextReport, UsageLogContextRequest
from app.monitoring.metrics.resource_table import UsageResourceHourService
from app.monitoring.metrics.resource_table_models import UsageResourceHourReport, UsageResourceHourRequest
from app.monitoring.models import UsageRequest
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.comparison import completed_request
from app.monitoring.usage.comparison_models import UsageComparisonReport, UsageComparisonRequest
from app.monitoring.usage.comparison_storage import UsageComparisonStorage
from app.monitoring.usage.history_models import UsageHistoryCatalog, UsageHistoryReport, UsageHistoryRequest
from app.monitoring.usage.history_storage import UsageHistoryStorage
from app.monitoring.usage.usage_models import UsageReportResult
from app.operations.catalog import Operation
from app.operations.policy import OperationsError

router = APIRouter(prefix="/api/monitoring/history", tags=["monitoring"])
INPUT_ERROR = (
    "Choose a current visible usage series and an aligned UTC history window or completed comparison hour."
)


def _single_comparison_parameters(request: Request) -> None:
    # Query models validate names and values; repeated scalar fields must never be silently chosen.
    if any(len(request.query_params.getlist(field)) > 1 for field in request.query_params):
        raise invalid_input(INPUT_ERROR)


async def visible_report(services, lease, operations, query: UsageRequest) -> UsageReportResult:
    # History is full-site evidence. A machine filter must not share the same canonical key.
    if query.machine:
        raise invalid_input(INPUT_ERROR)
    try:
        report = await services.monitoring.report(query)
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    lease.confirm()
    if (
        report.report is None
        or report.report.report_ref != query.report_ref
        or not report.series
        or report.history_source_ref is None
    ):
        raise OperationsError(
            503,
            "HISTORY_SOURCE_NOT_VISIBLE",
            "The current native report could not establish visible series. Retained history was not read.",
        )
    await CollectionStorage(operations.database).save(operations.actor(lease), report, confirm=lease.confirm)
    return report


@router.get("/log-context", response_model=UsageLogContextReport, name=Operation.MONITORING_REPORT)
async def log_context(
    request: Request,
    services: SignedInServices,
    lease: Reader,
    operations: DatabaseOps,
    query: Annotated[UsageLogContextRequest, Query()],
) -> UsageLogContextReport:
    _single_comparison_parameters(request)
    try:
        result = await UsageLogContextService(
            services.monitoring, operations.database, operations.actor(lease), lease.confirm
        ).read(query)
    except ValueError:
        raise invalid_input(
            "Choose a visible Server series and a completed aligned UTC hour within the last 90 days."
        ) from None
    lease.confirm()
    return result


@router.get("/resource-hour", response_model=UsageResourceHourReport, name=Operation.MONITORING_REPORT)
async def resource_hour(
    request: Request,
    services: SignedInServices,
    lease: Reader,
    operations: DatabaseOps,
    query: Annotated[UsageResourceHourRequest, Query()],
) -> UsageResourceHourReport:
    _single_comparison_parameters(request)
    try:
        result = await UsageResourceHourService(
            services.monitoring, operations.database, operations.actor(lease), lease.confirm
        ).read(query)
    except ValueError:
        raise invalid_input(
            "Choose an existing Server report and a completed aligned UTC hour within the last 90 days."
        ) from None
    lease.confirm()
    return result


@router.get("/series", response_model=UsageHistoryCatalog, name=Operation.MONITORING_REPORT)
async def history_series(
    services: SignedInServices,
    lease: Reader,
    operations: DatabaseOps,
    query: Annotated[UsageRequest, Query()],
) -> UsageHistoryCatalog:
    report = await visible_report(services, lease, operations, query)
    return await UsageHistoryStorage(
        operations.database, history_source_ref=report.history_source_ref
    ).catalog(operations.actor(lease), report, confirm=lease.confirm)


@router.get("/comparison", response_model=UsageComparisonReport, name=Operation.MONITORING_REPORT)
async def comparison(
    request: Request,
    services: SignedInServices,
    lease: Reader,
    operations: DatabaseOps,
    query: Annotated[UsageComparisonRequest, Query()],
) -> UsageComparisonReport:
    _single_comparison_parameters(request)
    lease.confirm()
    try:
        query = completed_request(query, Clock().now())
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    report = await visible_report(
        services, lease, operations, UsageRequest(source=query.source, report_ref=query.report_ref)
    )
    if not any(
        item.resource_ref == query.resource_ref
        and item.metric == "RequestAvgResponseTime"
        and item.unit == "seconds"
        for item in report.series
    ):
        raise OperationsError(
            404,
            "HISTORY_SERIES_NOT_VISIBLE",
            "The selected average-response series is not currently visible in the native report.",
        )
    result = await UsageComparisonStorage(
        operations.database, history_source_ref=report.history_source_ref
    ).compare(operations.actor(lease), query, source_checked_at=report.checked_at, confirm=lease.confirm)
    lease.confirm()
    return result


@router.get("", response_model=UsageHistoryReport, name=Operation.MONITORING_REPORT)
async def history(
    services: SignedInServices,
    lease: Reader,
    operations: DatabaseOps,
    query: Annotated[UsageHistoryRequest, Query()],
) -> UsageHistoryReport:
    report = await visible_report(
        services, lease, operations, UsageRequest(source=query.source, report_ref=query.report_ref)
    )
    if not any(
        item.resource_ref == query.resource_ref and item.metric == query.metric for item in report.series
    ):
        raise OperationsError(
            404,
            "HISTORY_SERIES_NOT_VISIBLE",
            "The selected series is not currently visible in the native report.",
        )
    result = await UsageHistoryStorage(
        operations.database, history_source_ref=report.history_source_ref
    ).query(operations.actor(lease), query, confirm=lease.confirm)
    lease.confirm()
    return result.model_copy(update={"source_checked_at": report.checked_at})
