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
from app.monitoring.log_settings_models import (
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
        # Refuse unsupported aliases before credentials, source catalogs, grants or history reads.
        if source != "Portal" and not any(item.key == source for item in self._registry.servers):
            raise ValueError("Choose a configured Portal or Server source.")
        result = LogSettingsSnapshot(source=source, checked_at=self._clock())
        if source == "Portal":
            result.max_error_reports_count = ErrorReportCountEvidence(state="not_applicable")
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                self._guard(source)
                if source == "Portal":
                    await self._portal(result)
                else:
                    await self._server(result)
                self._guard(source)
        except TimeoutError:
            self._confirm()
            raise OperationsError(
                504,
                "LOG_SETTINGS_TIMEOUT",
                "The settings inspection exceeded its overall time limit; the result was withheld.",
            ) from None
        return result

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

    async def _portal(self, result: LogSettingsSnapshot) -> None:
        client = self._client.with_confirmation(lambda: self._guard("Portal"))
        organization = await self._organization(client, result)
        await self._read_settings(client, result)
        if await self._organization(client, result) != organization:
            raise source_refusal()

    async def _server(self, result: LogSettingsSnapshot) -> None:
        source = result.source
        client = self._client.with_confirmation(lambda: self._guard(source))
        resolver = MonitoringSourceResolver(client, self._registry)
        registered = await resolver.resolve_registration(source, result.observations)
        if registered is None:
            raise source_refusal()
        witness = registered.witness
        client = self._client.with_confirmation(lambda: self._guard(source, witness))
        try:
            token = await client.exchange(registered.target.public)
        except SharingError as error:
            self._failed(result, "sharing/rest/generateToken", error)
        else:
            await self._read_settings(client, result, target=registered.target.admin, token=token)
        # Registration revalidation never exchanges another credential or contacts Server.
        final = await MonitoringSourceResolver(client, self._registry).resolve_registration(
            source, result.observations
        )
        if final is None or final.witness != witness:
            raise source_refusal()
        self._guard(source, witness)

    async def _read_settings(
        self,
        client: InventoryClient,
        result: LogSettingsSnapshot,
        *,
        target: TrustedTarget | None = None,
        token: SecretStr | None = None,
    ) -> None:
        template = PORTAL_SETTINGS if result.source == "Portal" else SERVER_SETTINGS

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
        result.checked_at = self._clock()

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
