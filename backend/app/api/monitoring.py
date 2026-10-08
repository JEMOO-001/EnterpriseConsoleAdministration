"""Protected source selection and bounded native reads, never arbitrary destinations."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.dependencies import SignedInServices
from app.api.operations import Ops, Reader
from app.auth.errors import invalid_input
from app.monitoring.collector_models import MonitoringCollectorStatus
from app.monitoring.metric_collector_models import LatestMetricRequest, StoredMetricCollection
from app.monitoring.metric_storage import MetricCollectionStorage
from app.monitoring.models import LogInspection, LogRequest, MonitoringSource, SourceRequest, UsageRequest
from app.monitoring.storage import CollectionKind, CollectionStorage, StoredCollection
from app.monitoring.usage_models import ReportCatalog, UsageReportResult
from app.operations.catalog import Operation
from app.operations.policy import OperationsError

router = APIRouter(prefix="/api", tags=["monitoring"])
INPUT_ERROR = "Check the configured source, time window and monitoring filters and try again."


class LatestRequest(SourceRequest):
    kind: CollectionKind


@router.get("/monitoring/metric-collector-status", response_model=MonitoringCollectorStatus)
async def metric_collector_status(lease: Reader, operations: Ops) -> MonitoringCollectorStatus:
    try:
        operations.worker.authorize(operations.actor(lease), "metric_collection")
        available, message = (
            True,
            "Fixed native metric selections, a separate backend identity and exact source read grants are configured. Every run verifies its Portal account again.",
        )
    except OperationsError:
        available, message = (
            False,
            "Native metric collection requires fixed backend selections, shared source runtimes, an unexpired owning identity and explicit per-source read grants.",
        )
    lease.confirm()
    return MonitoringCollectorStatus(available=available, message=message)


@router.get("/monitoring/metric-latest", response_model=StoredMetricCollection | None)
async def metric_latest(
    request: Request, lease: Reader, operations: Ops, query: Annotated[LatestMetricRequest, Query()]
) -> StoredMetricCollection | None:
    if len(request.query_params.getlist("source")) != 1 or len(request.query_params.getlist("kind")) != 1:
        raise invalid_input(INPUT_ERROR)
    actor = operations.actor(lease)
    fingerprint = operations.metric_sources.fingerprint(actor, query, confirm=lease.confirm)

    def confirm() -> None:
        if operations.metric_sources.fingerprint(actor, query, confirm=lease.confirm) != fingerprint:
            raise OperationsError(
                403, "METRIC_SOURCE_CHANGED", "The configured metric source changed during the retained read."
            )

    return await MetricCollectionStorage(operations.database).latest(
        actor, query.kind, query.source, source_fingerprint=fingerprint, confirm=confirm
    )


@router.get("/monitoring/collector-status", response_model=MonitoringCollectorStatus)
async def collector_status(lease: Reader, operations: Ops) -> MonitoringCollectorStatus:
    try:
        operations.worker.authorize(operations.actor(lease), "monitoring_collection")
        available, message = (
            True,
            "Fixed backend monitoring selections and a separate collector identity are configured. Each run verifies its exact Portal account again.",
        )
    except OperationsError:
        available, message = (
            False,
            "Monitoring collection requires fixed backend selections and a separate unexpired identity owned by this account.",
        )
    lease.confirm()
    return MonitoringCollectorStatus(available=available, message=message)


@router.get("/monitoring/sources", response_model=list[MonitoringSource])
async def sources(request: Request, lease: Reader) -> list[MonitoringSource]:
    result = request.app.state.connections.monitoring_sources()
    lease.confirm()
    return result


@router.get("/logs", response_model=LogInspection, name=Operation.LOGS_QUERY)
async def logs(
    services: SignedInServices, lease: Reader, operations: Ops, query: Annotated[LogRequest, Query()]
) -> LogInspection:
    try:
        result = await services.monitoring.logs(query)
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    saved = await CollectionStorage(operations.database).save(
        operations.actor(lease), result, confirm=lease.confirm
    )
    result.retained_id = saved.id
    return result


@router.get("/monitoring/reports", response_model=ReportCatalog, name=Operation.MONITORING_REPORTS)
async def reports(services: SignedInServices, query: Annotated[SourceRequest, Query()]) -> ReportCatalog:
    try:
        return await services.monitoring.catalog(query.source)
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None


@router.get("/monitoring/report", response_model=UsageReportResult, name=Operation.MONITORING_REPORT)
async def report(
    services: SignedInServices, lease: Reader, operations: Ops, query: Annotated[UsageRequest, Query()]
) -> UsageReportResult:
    try:
        result = await services.monitoring.report(query)
    except ValueError:
        raise invalid_input(INPUT_ERROR) from None
    saved = await CollectionStorage(operations.database).save(
        operations.actor(lease),
        result,
        confirm=lease.confirm,
        persist_usage_history=not query.machine,
    )
    result.retained_id = saved.id
    return result


@router.get("/monitoring/latest", response_model=StoredCollection | None)
async def latest(
    lease: Reader, operations: Ops, query: Annotated[LatestRequest, Query()]
) -> StoredCollection | None:
    return await CollectionStorage(operations.database).latest(
        operations.actor(lease), query.kind, query.source, confirm=lease.confirm
    )
