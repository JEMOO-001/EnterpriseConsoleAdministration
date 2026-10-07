from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_health_service
from app.health.models import HealthOverview, SystemHealth
from app.health.service import HealthService

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/system/self-health", response_model=SystemHealth)
async def self_health() -> SystemHealth:
    return SystemHealth()


@router.get("/health/overview", response_model=HealthOverview)
async def overview(
    service: Annotated[HealthService, Depends(get_health_service)], refresh: bool = False
) -> HealthOverview:
    return await service.overview(refresh=refresh)
