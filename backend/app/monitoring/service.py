"""Session-bound monitoring orchestration with one deadline and retained partial evidence."""

import asyncio
import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

from app.inventory.client import InventoryClient
from app.inventory.models import Observation
from app.inventory.registry import TargetRegistry
from app.monitoring.log_models import LogSourceResult
from app.monitoring.log_projection import group_logs
from app.monitoring.log_reader import ArcGISLogReader
from app.monitoring.models import LogInspection, LogRequest, MonitoringSource, UsageRequest
from app.monitoring.sources import MonitoringSourceResolver
from app.monitoring.usage_models import ReportCatalog, UsageReportResult
from app.monitoring.usage_reader import ArcGISUsageReader


def configured_sources(registry: TargetRegistry) -> list[MonitoringSource]:
    return [
        MonitoringSource(
            key="Portal", label="Configured Portal", kind="portal", usage_reports=False, trust="configured"
        )
    ] + [
        MonitoringSource(
            key=target.key,
            label=target.label,
            kind="server",
            usage_reports=True,
            trust="registration_unverified",
        )
        for target in registry.servers
    ]


class MonitoringService:
    DEADLINE_SECONDS = 90.0

    def __init__(
        self, client: InventoryClient, registry: TargetRegistry, confirm: Callable[[], None], actor: str
    ):
        self._resolver = MonitoringSourceResolver(client, registry)
        self._registry = registry
        self._logs, self._usage = ArcGISLogReader(client), ArcGISUsageReader(client)
        self._confirm, self._actor = confirm, actor

    async def logs(self, query: LogRequest) -> LogInspection:
        self._confirm()
        # Validate source semantics before even the registration lookup can contact Portal.
        self._logs.validate_query(query, query.source == "Portal")
        result = LogSourceResult(target=query.source)
        checked_at = datetime.now(UTC)
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                if query.source == "Portal":
                    await self._logs.read(query, query.source, result=result)
                else:
                    resolved = await self._resolver.resolve(query.source, result.observations)
                    if resolved:
                        await self._logs.read(
                            query, query.source, target=resolved.target, token=resolved.token, result=result
                        )
        except TimeoutError:
            self._deadline(result)
        self._confirm()
        return LogInspection(
            checked_at=checked_at,
            from_time=query.from_time,
            to_time=query.to_time,
            scope=f"Signed-in Portal user {self._actor}",
            result=result,
            patterns=group_logs(result.logs),
        )

    async def catalog(self, source: str) -> ReportCatalog:
        self._confirm()
        self._server_only(source)
        result = ReportCatalog(target=source, checked_at=datetime.now(UTC))
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                resolved = await self._resolver.resolve(source, result.observations)
                if resolved:
                    await self._usage.catalog(source, resolved.target, resolved.token, result)
        except TimeoutError:
            self._deadline(result)
        self._confirm()
        return result

    async def report(self, query: UsageRequest) -> UsageReportResult:
        self._confirm()
        self._server_only(query.source)
        result = UsageReportResult(target=query.source, checked_at=datetime.now(UTC))
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                resolved = await self._resolver.resolve(query.source, result.observations)
                if resolved:
                    configured = next(
                        target for target in self._registry.servers if target.key == query.source
                    )
                    result.history_source_ref = hashlib.sha256(
                        f"{configured.public_url}\0{configured.admin_url}".encode()
                    ).hexdigest()
                    await self._usage.read(query, query.source, resolved.target, resolved.token, result)
        except TimeoutError:
            self._deadline(result)
        self._confirm()
        return result

    @staticmethod
    def _server_only(source: str) -> None:
        if source == "Portal":
            raise ValueError("Usage reports require a configured federated Server source.")

    @staticmethod
    def _deadline(result: LogSourceResult | ReportCatalog | UsageReportResult) -> None:
        result.complete = False
        result.limitations.append(
            "The 90-second inspection deadline expired; completed observations were retained."
        )
        result.observations.append(
            Observation(
                source="monitoring/deadline",
                checked_at=datetime.now(UTC),
                availability="unavailable",
                failure="TIMEOUT",
                message="Monitoring stopped at its overall time limit.",
            )
        )
