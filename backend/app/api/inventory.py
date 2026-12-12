"""Signed-in bounded discovery and private latest snapshots; no destination parameter."""

from fastapi import APIRouter

from app.api.dependencies import SignedInServices
from app.api.operations import InventoryOps, Reader
from app.inventory.models import InventoryCollectorStatus, InventoryReport
from app.inventory.snapshots import SnapshotService
from app.operations.catalog import Operation
from app.operations.policy import OperationsError
from app.operations.records import Actor

router = APIRouter(prefix="/api/inventory", tags=["inventory"])


@router.get("", response_model=InventoryReport, name=Operation.INVENTORY_COLLECT)
async def collect(services: SignedInServices, operations: InventoryOps) -> InventoryReport:
    report = await services.inventory.collect()
    return await SnapshotService(operations.database).save(Actor.of(report.portal_url, report.actor), report)


@router.get("/latest", response_model=InventoryReport | None)
async def latest(lease: Reader, operations: InventoryOps) -> InventoryReport | None:
    report = await SnapshotService(operations.database).latest(operations.actor(lease))
    lease.confirm()
    return report


@router.get("/collector-status", response_model=InventoryCollectorStatus)
async def collector_status(lease: Reader, operations: InventoryOps) -> InventoryCollectorStatus:
    try:
        operations.worker.authorize(operations.actor(lease), "enterprise_inventory")
        result = InventoryCollectorStatus(
            available=True,
            message="A separate backend collector credential is configured for your account. Portal verifies its identity at the start of each run.",
        )
    except OperationsError as error:
        result = InventoryCollectorStatus(available=False, message=error.message)
    lease.confirm()
    return result
