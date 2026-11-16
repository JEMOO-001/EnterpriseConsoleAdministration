from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.auth import get_auth
from app.api.dependencies import get_health_service, get_operations
from app.auth.errors import ConsoleAuthError
from app.health.models import HealthOverview, SystemHealth
from app.health.service import HealthService
from app.operations.models import SelfHealth
from app.operations.runtime import Operations

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/system/self-health", response_model=SelfHealth | SystemHealth)
async def self_health(
    request: Request, operations: Annotated[Operations, Depends(get_operations)]
) -> SelfHealth | SystemHealth:
    """Storage and worker detail for a signed-in operator. Without a signed-in session this
    reports process liveness only; an ended session is a 401 like other private views."""
    browser = request.app.state.browser
    browser.check_read(request)
    try:
        lease = get_auth(request).operator(browser.session_id(request), activity=False)
    except ConsoleAuthError as refusal:
        if refusal.code != "SIGN_IN_REQUIRED":
            raise
        return SystemHealth()
    report = await operations.self_health.report(operations.actor(lease))
    lease.confirm()
    return report


@router.get("/health/overview", response_model=HealthOverview)
async def overview(
    request: Request,
    service: Annotated[HealthService, Depends(get_health_service)],
    refresh: bool = False,
) -> HealthOverview:
    if refresh:
        # A forced live Portal probe is a signed-in action: anyone reaching
        # loopback could otherwise trigger probes at one per 5 s. The cached
        # read below stays public so liveness checks need no session.
        browser = request.app.state.browser
        browser.check_read(request)
        lease = get_auth(request).operator(browser.session_id(request), activity=False)
        lease.confirm()
    return await service.overview(refresh=refresh)
