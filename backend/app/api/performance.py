"""Owned timing diagnosis without extending sessions, tracing reads or contacting peers."""

from fastapi import APIRouter

from app.api.operations import Ops, Reader, record_id
from app.performance.models import PerformanceDiagnosis

router = APIRouter(prefix="/api/performance", tags=["performance"])


@router.get("/{trace_id}", response_model=PerformanceDiagnosis)
async def performance(trace_id: str, lease: Reader, operations: Ops) -> PerformanceDiagnosis:
    result = await operations.performance.read(
        operations.actor(lease), record_id(trace_id), confirm=lease.confirm
    )
    lease.confirm()
    return result
