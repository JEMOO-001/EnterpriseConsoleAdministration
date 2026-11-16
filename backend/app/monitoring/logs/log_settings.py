"""Fixed native settings reads with private source witnesses and final admission fences."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import SecretStr

from app.clients.sharing import SharingError
from app.inventory.client import Exchange, InventoryClient
from app.inventory.models import Observation
from app.inventory.projection import segment
from app.inventory.registry import TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_baseline import LogDebugBaseline
from app.monitoring.logs.log_debug_identity import LogDebugInspection, LogDebugSourceSnapshot
from app.monitoring.logs.log_settings_models import (
    ErrorReportCountEvidence,
    IntegerSettingEvidence,
    LogLevelEvidence,
    LogSettingsSnapshot,
)
from app.monitoring.sources import MonitoringSourceResolver, ServerAdmissionWitness
from app.operations.policy import OperationsError

LEVELS = frozenset(("OFF", "SEVERE", "WARNING", "INFO", "FINE", "VERBOSE", "DEBUG"))
PORTAL_ORGANIZATION = "sharing/rest/portals/self"
PORTAL_SETTINGS = "portaladmin/logs/settings"
SERVER_SETTINGS = "serveradmin/logs/settings"


def source_refusal() -> OperationsError:
    return OperationsError(
        503,
        "LOG_SETTINGS_SOURCE_NOT_VERIFIED",
        "Current native source identity could not be verified; the settings result was withheld.",
    )


def integer_evidence(settings: dict, key: str) -> IntegerSettingEvidence:
    if key not in settings:
        return IntegerSettingEvidence()
    value = settings[key]
    if type(value) is int and 0 <= value <= 2_147_483_647:
        return IntegerSettingEvidence(state="reported", value=value)
    return IntegerSettingEvidence(state="invalid")


def project_settings(settings: dict, result: LogSettingsSnapshot) -> None:
    """Only three documented fields can leave the native response."""
    value = settings.get("logLevel")
    if "logLevel" in settings:
        result.log_level = (
            LogLevelEvidence(state="reported", value=value)
            if isinstance(value, str) and value in LEVELS
            else LogLevelEvidence(state="invalid")
        )
    result.max_log_file_age_days = integer_evidence(settings, "maxLogFileAge")
    if result.source != "Portal":
        count = integer_evidence(settings, "maxErrorReportsCount")
        result.max_error_reports_count = ErrorReportCountEvidence(**count.model_dump())
    result.outcome = "read"


class NativeLogSettingsService:
    DEADLINE_SECONDS = 90.0

    def __init__(
        self,
        client: InventoryClient,
        registry: TargetRegistry,
        current_registry: Callable[[], TargetRegistry],
        confirm: Callable[[], None],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._client, self._registry = client, registry
        self._current_registry, self._confirm, self._clock = current_registry, confirm, clock

    def _guard(self, source: str, witness: ServerAdmissionWitness | None = None) -> None:
        self._confirm()
        if source != "Portal":
            captured = next((item for item in self._registry.servers if item.key == source), None)
            current = next((item for item in self._current_registry().servers if item.key == source), None)
            if (
                captured is None
                or current is None
                or (captured.public_url, captured.admin_url) != (current.public_url, current.admin_url)
                or witness is not None
                and (
                    witness.source != source
                    or (current.public_url, current.admin_url) != (witness.public_url, witness.admin_url)
                )
            ):
                raise source_refusal()
        self._confirm()

    async def read(self, source: str) -> LogSettingsSnapshot:
        result, _ = await self._inspect(source, capture_private=False)
        return result

    async def read_baseline(self, source: str) -> LogDebugInspection:
        """Internal complete baseline; no write authority or public API is conferred."""
        _, inspection = await self._inspect(source, capture_private=True)
        if inspection is None:
            raise OperationsError(
                503,
                "LOG_DEBUG_BASELINE_UNAVAILABLE",
                "Complete valid native logging settings are required before preview or recovery.",
            )
        return inspection

    async def _inspect(
        self, source: str, *, capture_private: bool
    ) -> tuple[LogSettingsSnapshot, LogDebugInspection | None]:
        # Refuse unsupported aliases before credentials, source catalogs, grants or history reads.
        if source != "Portal" and not any(item.key == source for item in self._registry.servers):
            raise ValueError("Choose a configured Portal or Server source.")
        result = LogSettingsSnapshot(source=source, checked_at=self._clock())
        if source == "Portal":
            result.max_error_reports_count = ErrorReportCountEvidence(state="not_applicable")
        inspection = None
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                self._guard(source)
                if source == "Portal":
                    inspection = await self._portal(result, capture_private)
                else:
                    inspection = await self._server(result, capture_private)
                self._guard(source)
        except TimeoutError:
            self._confirm()
            raise OperationsError(
                504,
                "LOG_SETTINGS_TIMEOUT",
                "The settings inspection exceeded its overall time limit; the result was withheld.",
            ) from None
        return result, inspection

    async def _organization(self, client: InventoryClient, result: LogSettingsSnapshot) -> str:
        def validate(body: dict) -> None:
            identifier = segment(body.get("id"))
            if identifier is None or not identifier.isprintable():
                raise ValueError("Organization identity unavailable.")

        try:
            response = await client.portal_read(
                ("sharing", "rest", "portals", "self"), PORTAL_ORGANIZATION, validate=validate
            )
        except SharingError:
            raise source_refusal() from None
        self._observed(result, PORTAL_ORGANIZATION, response, "Current Portal identity was verified.")
        return response.body["id"]

    async def _portal(self, result: LogSettingsSnapshot, capture_private: bool) -> LogDebugInspection | None:
        client = self._client.with_confirmation(lambda: self._guard("Portal"))
        organization = await self._organization(client, result)
        baseline = await self._read_settings(client, result, capture_private=capture_private)
        if await self._organization(client, result) != organization:
            raise source_refusal()
        if baseline is not None:
            return LogDebugInspection(
                baseline,
                LogDebugSourceSnapshot.for_portal(client.portal_target, organization),
                result.checked_at,
            )
        return None

    async def _server(self, result: LogSettingsSnapshot, capture_private: bool) -> LogDebugInspection | None:
        source = result.source
        client = self._client.with_confirmation(lambda: self._guard(source))
        resolver = MonitoringSourceResolver(client, self._registry)
        registered = await resolver.resolve_registration(source, result.observations)
        if registered is None:
            raise source_refusal()
        witness = registered.witness
        client = self._client.with_confirmation(lambda: self._guard(source, witness))
        baseline = None
        try:
            token = await client.exchange(registered.target.public)
        except SharingError as error:
            self._failed(result, "sharing/rest/generateToken", error)
        else:
            baseline = await self._read_settings(
                client, result, capture_private=capture_private, target=registered.target.admin, token=token
            )
        # Registration revalidation never exchanges another credential or contacts Server.
        final = await MonitoringSourceResolver(client, self._registry).resolve_registration(
            source, result.observations
        )
        if final is None or final.witness != witness:
            raise source_refusal()
        self._guard(source, witness)
        if baseline is not None:
            return LogDebugInspection(
                baseline,
                LogDebugSourceSnapshot.for_server(client.portal_target, witness),
                result.checked_at,
            )
        return None

    async def _read_settings(
        self,
        client: InventoryClient,
        result: LogSettingsSnapshot,
        *,
        capture_private: bool,
        target: TrustedTarget | None = None,
        token: SecretStr | None = None,
    ) -> LogDebugBaseline | None:
        template = PORTAL_SETTINGS if result.source == "Portal" else SERVER_SETTINGS
        baseline = None

        def validate(body: dict) -> None:
            if not isinstance(body.get("settings"), dict):
                raise ValueError("Settings object unavailable.")

        try:
            if result.source == "Portal":
                response = await client.portal_read(
                    ("portaladmin", "logs", "settings"), template, validate=validate
                )
            else:
                response = await client.read(
                    target, ("logs", "settings"), template, token=token, validate=validate
                )
        except SharingError as error:
            self._failed(result, template, error)
        else:
            project_settings(response.body["settings"], result)
            self._observed(result, template, response, "Current native logging settings were read.")
            if capture_private:
                baseline = LogDebugBaseline.from_native(result.source, response.body["settings"])
        result.checked_at = self._clock()
        return baseline

    def _observed(self, result: LogSettingsSnapshot, template: str, response: Exchange, message: str) -> None:
        result.observations.append(
            Observation(
                source=template,
                checked_at=self._clock(),
                http_status=response.http_status,
                duration_ms=response.duration_ms,
                message=message,
            )
        )

    def _failed(self, result: LogSettingsSnapshot, template: str, error: SharingError) -> None:
        result.observations.append(
            Observation(
                source=template,
                checked_at=self._clock(),
                availability="unavailable",
                failure=error.code,
                http_status=getattr(error, "http_status", None),
                arcgis_code=getattr(error, "arcgis_code", None),
                duration_ms=getattr(error, "duration_ms", None),
                message="The native settings read was unavailable for this identity; values remain unknown.",
            )
        )
