import asyncio
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

from app.clients.portal import PORTAL_PROBES, PortalClient
from app.core.config import Settings
from app.health.models import HealthOverview, HealthStatus


class HealthService:
    """Own the health aggregation and coalesce concurrent refresh requests."""

    REFRESH_INTERVAL_SECONDS = 5

    def __init__(self, portal: PortalClient, settings: Settings):
        self._portal = portal
        self._settings = settings
        self._latest: HealthOverview | None = None
        self._expires_at = 0.0
        self._refresh_after = 0.0
        self._lock = asyncio.Lock()

    async def overview(self, refresh: bool = False) -> HealthOverview:
        async with self._lock:
            now = monotonic()
            if self._latest is not None:
                if now < self._refresh_after or (not refresh and now < self._expires_at):
                    return self._latest
            checks = list(await asyncio.gather(*(self._portal.probe(probe) for probe in PORTAL_PROBES)))
            statuses = {check.status for check in checks}
            status = next(
                status
                for status in (
                    HealthStatus.DOWN,
                    HealthStatus.DEGRADED,
                    HealthStatus.UNKNOWN,
                    HealthStatus.HEALTHY,
                )
                if status in statuses
            )
            checked_at = datetime.now(UTC)
            self._latest = HealthOverview(
                trace_id=uuid4().hex,
                checked_at=checked_at,
                refresh_available_at=checked_at + timedelta(seconds=self.REFRESH_INTERVAL_SECONDS),
                status=status,
                portal_url=self._settings.portal_url,
                expected_arcgis_version=self._settings.expected_arcgis_version,
                target_os=self._settings.target_os,
                cache_seconds=self._settings.health_cache_seconds,
                checks=checks,
            )
            self._expires_at = monotonic() + self._settings.health_cache_seconds
            self._refresh_after = monotonic() + self.REFRESH_INTERVAL_SECONDS
            return self._latest
