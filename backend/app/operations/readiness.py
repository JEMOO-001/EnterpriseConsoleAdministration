"""Deployment readiness: one report aggregating checks that already exist.

Each check reuses evidence the Console already holds instead of probing anything new: storage
and worker state from self-health, the applied schema revision, the validated startup
configuration and its grant counts, and the Portal health last observed in this process.
Where evidence is missing the check stays Unknown instead of guessing: a Portal that has
not been probed yet, and storage that cannot be read, are reported as unknown, not as
healthy. No check performs a live Portal request, a Windows operation, or a file backup.
"""

from collections.abc import Callable

from app.core.clock import Clock
from app.core.config import Settings
from app.health.models import HealthOverview
from app.operations.models import ReadinessCheck, ReadinessReport
from app.operations.records import Actor
from app.operations.self_health import SelfHealthService
from app.storage.database import Database


class ReadinessService:
    """Aggregate self-health, schema, configuration, grants, and last observed Portal health."""

    def __init__(
        self,
        database: Database,
        self_health: SelfHealthService,
        settings: Settings,
        clock: Clock,
        *,
        latest_health: Callable[[], HealthOverview | None] | None = None,
    ):
        self._database = database
        self._self_health = self_health
        self._settings = settings
        self._clock = clock
        self._latest_health = latest_health

    async def report(self, actor: Actor) -> ReadinessReport:
        now = self._clock.now()
        health = await self._self_health.report(actor)
        checks = [
            self._storage_check(health.storage.status, health.storage.engine, health.storage.schema_version),
            self._migrations_check(health.storage.status, health.storage.schema_version),
            self._worker_check(health.worker.status),
            self._configuration_check(),
            self._grants_check(),
            self._portal_health_check(),
        ]
        overall = "ready"
        if any(check.status == "fail" for check in checks):
            overall = "not_ready"
        elif any(check.status == "unknown" for check in checks):
            overall = "unknown"
        elif any(check.status == "warn" for check in checks):
            overall = "attention"
        return ReadinessReport(
            checked_at=now,
            overall=overall,
            checks=checks,
            scope=health.scope,
        )

    @staticmethod
    def _storage_check(status: str, engine: str, schema_version: str | None) -> ReadinessCheck:
        if status == "available":
            return ReadinessCheck(
                id="storage",
                title="Operation storage",
                status="pass",
                detail=(
                    f"Operation storage is available ({engine}); "
                    f"schema revision {schema_version or 'unknown'}."
                ),
            )
        return ReadinessCheck(
            id="storage",
            title="Operation storage",
            status="fail",
            detail="Operation storage is unavailable; see self-health for the cause.",
        )

    @staticmethod
    def _migrations_check(status: str, schema_version: str | None) -> ReadinessCheck:
        # Storage reports available only when the schema is at the migration head.
        if status == "available" and schema_version is not None:
            return ReadinessCheck(
                id="migrations",
                title="Schema migrations",
                status="pass",
                detail=f"Schema revision {schema_version} is applied.",
            )
        return ReadinessCheck(
            id="migrations",
            title="Schema migrations",
            status="unknown",
            detail="Migrations cannot be checked while operation storage is unavailable.",
        )

    @staticmethod
    def _worker_check(status: str) -> ReadinessCheck:
        if status == "running":
            return ReadinessCheck(
                id="worker",
                title="Background worker",
                status="pass",
                detail="The background worker is running in this Console process.",
            )
        if status == "stopped":
            return ReadinessCheck(
                id="worker",
                title="Background worker",
                status="warn",
                detail="The background worker is not running; queued jobs wait until it starts.",
            )
        return ReadinessCheck(
            id="worker",
            title="Background worker",
            status="unknown",
            detail="Worker state cannot be read while operation storage is unavailable.",
        )

    def _configuration_check(self) -> ReadinessCheck:
        settings = self._settings
        return ReadinessCheck(
            id="configuration",
            title="Configuration",
            status="pass",
            detail=(
                f"Configuration loaded and validated at startup: Portal {settings.portal_url}, "
                f"expected ArcGIS {settings.expected_arcgis_version}, target OS {settings.target_os}."
            ),
        )

    def _grants_check(self) -> ReadinessCheck:
        settings = self._settings
        parts = [
            (
                f"group sharing {'enabled' if settings.group_sharing_enabled else 'disabled'}"
                f"{', read-only' if settings.group_sharing_read_only else ''}"
                f", {len(settings.group_sharing_grants)} exact grants"
            ),
            (
                f"temporary logging {'enabled' if settings.log_debug_enabled else 'disabled'}"
                f", {len(settings.log_debug_grants)} exact grants"
            ),
            (
                f"Data Store validation {'enabled' if settings.data_validation_enabled else 'disabled'}"
                f", {len(settings.data_validation_grants)} exact grants"
            ),
            f"{len(settings.host_metric_read_grants)} host metric grants",
            f"{len(settings.database_metric_read_grants)} database metric grants",
            (
                "collector identity configured"
                if settings.collector_username and settings.collector_token is not None
                else "no collector identity configured"
            ),
        ]
        write_grants = (
            len(settings.group_sharing_grants)
            + len(settings.log_debug_grants)
            + len(settings.data_validation_grants)
        )
        writes_enabled = (
            settings.group_sharing_enabled or settings.log_debug_enabled or settings.data_validation_enabled
        )
        # A console with every write path disabled, or with no write grant at all,
        # is not "pass": an operator reading "ready" would otherwise get no signal
        # that nothing can actually be written.
        status = "pass" if writes_enabled and write_grants > 0 else "warn"
        return ReadinessCheck(
            id="grants",
            title="Configured grants",
            status=status,
            detail="; ".join(parts) + ".",
        )

    def _portal_health_check(self) -> ReadinessCheck:
        latest = self._latest_health() if self._latest_health is not None else None
        if latest is None:
            return ReadinessCheck(
                id="portal_health",
                title="Portal health (last observed)",
                status="unknown",
                detail="No Portal health check has run in this Console process yet; reachability is unknown.",
            )
        observed = latest.checked_at.isoformat()
        if latest.status == "healthy":
            return ReadinessCheck(
                id="portal_health",
                title="Portal health (last observed)",
                status="pass",
                detail=f"Portal was last observed healthy at {observed}.",
            )
        if latest.status == "degraded":
            return ReadinessCheck(
                id="portal_health",
                title="Portal health (last observed)",
                status="warn",
                detail=f"Portal was last observed degraded at {observed}.",
            )
        if latest.status == "down":
            return ReadinessCheck(
                id="portal_health",
                title="Portal health (last observed)",
                status="fail",
                detail=f"Portal was last observed down at {observed}.",
            )
        return ReadinessCheck(
            id="portal_health",
            title="Portal health (last observed)",
            status="unknown",
            detail=f"Portal health was last observed with an unknown result at {observed}.",
        )
