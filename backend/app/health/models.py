from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class HealthStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    UNKNOWN = "unknown"


def overall_status(checks: "list[ProbeResult]") -> HealthStatus:
    """The most severe observed state; Unknown outranks Healthy but never becomes Down."""
    statuses = {check.status for check in checks}
    return next(
        status
        for status in (HealthStatus.DOWN, HealthStatus.DEGRADED, HealthStatus.UNKNOWN, HealthStatus.HEALTHY)
        if status in statuses
    )


class ProbeResult(BaseModel):
    id: str
    name: str
    layer: str
    endpoint: str
    status: HealthStatus
    checked_at: datetime
    duration_ms: int
    http_status: int | None = None
    error_class: str | None = None
    message: str
    next_step: str | None = None


class HealthOverview(BaseModel):
    trace_id: str
    checked_at: datetime
    refresh_available_at: datetime
    status: HealthStatus
    portal_url: str
    expected_arcgis_version: str
    target_os: str
    cache_seconds: int
    checks: list[ProbeResult]
    scope: str = "Portal endpoint reachability from the Console host"
    read_only: bool = True


class SystemHealth(BaseModel):
    status: str = "ok"
    mode: str = "local-read-only"
