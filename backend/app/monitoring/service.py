"""Session-bound monitoring orchestration with one deadline and retained partial evidence."""

import asyncio
import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

from app.inventory.client import InventoryClient
from app.inventory.models import Observation
from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_codes import parse_log_codes
from app.monitoring.logs.log_models import LogSourceResult
from app.monitoring.logs.log_projection import group_logs
from app.monitoring.logs.log_reader import ArcGISLogReader
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.monitoring.logs.log_settings_models import LogSettingsSnapshot
from app.monitoring.models import LogInspection, LogRequest, MonitoringSource, UsageRequest
from app.monitoring.sources import MonitoringSourceResolver, ServerAdmissionWitness, context_source_refusal
from app.monitoring.usage.usage_models import ReportCatalog, UsageReportResult
from app.monitoring.usage.usage_reader import ArcGISUsageReader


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
        self,
        client: InventoryClient,
        registry: TargetRegistry,
        confirm: Callable[[], None],
        actor: str,
        *,
        current_registry: Callable[[], TargetRegistry] | None = None,
    ):
        self._client = client
        self._resolver = MonitoringSourceResolver(client, registry)
        self._registry = registry
        self._current_registry = current_registry or (lambda: self._registry)
        self._logs, self._usage = ArcGISLogReader(client), ArcGISUsageReader(client)
        self._confirm, self._actor = confirm, actor

    async def log_settings(self, source: str) -> LogSettingsSnapshot:
        return await NativeLogSettingsService(
            self._client, self._registry, self._current_registry, self._confirm
        ).read(source)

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
        return self._inspection(query, checked_at, result)

    def _inspection(self, query: LogRequest, checked_at: datetime, result: LogSourceResult) -> LogInspection:
        return LogInspection(
            applied_codes=parse_log_codes(query.codes).canonical,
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
                await self._read_report(query, result, self._resolver, self._usage)
        except TimeoutError:
            self._deadline(result)
        self._confirm()
        return result

    async def _read_report(
        self,
        query: UsageRequest,
        result: UsageReportResult,
        resolver: MonitoringSourceResolver,
        usage: ArcGISUsageReader,
        expected_witness: ServerAdmissionWitness | None = None,
    ) -> ServerAdmissionWitness | None:
        resolved = await resolver.resolve(
            query.source,
            result.observations,
            **({"expected_witness": expected_witness} if expected_witness is not None else {}),
        )
        if resolved is None:
            return None
        configured = next(target for target in self._registry.servers if target.key == query.source)
        # Preserve the existing endpoint fingerprint and history storage contract.
        result.history_source_ref = hashlib.sha256(
            f"{configured.public_url}\0{configured.admin_url}".encode()
        ).hexdigest()
        await usage.read(query, query.source, resolved.target, resolved.token, result)
        return resolved.witness

    def confirm_source_configuration(
        self, source: str, witness: ServerAdmissionWitness | None = None
    ) -> None:
        """Current configured endpoints; external registration is established only by reads."""
        self._confirm()
        current = self._current_registry()
        configured = next((item for item in current.servers if item.key == source), None)
        captured = next((item for item in self._registry.servers if item.key == source), None)
        if (
            configured is None
            or captured is None
            or (configured.public_url, configured.admin_url) != (captured.public_url, captured.admin_url)
            or witness is not None
            and (
                witness.source != source
                or (configured.public_url, configured.admin_url) != (witness.public_url, witness.admin_url)
            )
        ):
            raise context_source_refusal()
        self._confirm()

    def _context_client(self, source: str, witness: ServerAdmissionWitness | None) -> InventoryClient:
        self.confirm_source_configuration(source, witness)
        return self._client.with_confirmation(lambda: self.confirm_source_configuration(source, witness))

    async def report_with_witness(
        self, query: UsageRequest, *, expected_witness: ServerAdmissionWitness | None = None
    ) -> tuple[UsageReportResult, ServerAdmissionWitness]:
        """One actual usage read for a caller-owned overall context deadline."""
        client = self._context_client(query.source, expected_witness)
        result = UsageReportResult(target=query.source, checked_at=datetime.now(UTC))
        witness = await self._read_report(
            query,
            result,
            MonitoringSourceResolver(client, self._registry),
            ArcGISUsageReader(client),
            expected_witness,
        )
        if witness is None:
            raise context_source_refusal()
        self.confirm_source_configuration(query.source, witness)
        return result, witness

    async def logs_with_witness(
        self, query: LogRequest, *, expected_witness: ServerAdmissionWitness
    ) -> tuple[LogInspection, ServerAdmissionWitness]:
        """Actual bounded Server pages with their own successful private admission witness."""
        self._logs.validate_query(query, False)
        client = self._context_client(query.source, expected_witness)
        result = LogSourceResult(target=query.source)
        checked_at = datetime.now(UTC)
        resolved = await MonitoringSourceResolver(client, self._registry).resolve(
            query.source, result.observations, expected_witness=expected_witness
        )
        if resolved is None or resolved.witness is None:
            raise context_source_refusal()
        await ArcGISLogReader(client).read(
            query, query.source, target=resolved.target, token=resolved.token, result=result
        )
        self.confirm_source_configuration(query.source, resolved.witness)
        return self._inspection(query, checked_at, result), resolved.witness

    async def revalidate_source(self, witness: ServerAdmissionWitness) -> None:
        client = self._context_client(witness.source, witness)
        registered = await MonitoringSourceResolver(client, self._registry).resolve_registration(
            witness.source, []
        )
        if registered is None or registered.witness != witness:
            raise context_source_refusal()
        self.confirm_source_configuration(witness.source, witness)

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
