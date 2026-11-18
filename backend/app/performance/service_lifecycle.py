"""One bounded explicitly mapped lifecycle read under fresh source and session fences."""

import asyncio
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError

from app.auth.errors import invalid_input
from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.sources import MonitoringSourceResolver, ServerAdmissionWitness
from app.operations.policy import OperationsError
from app.performance.service_lifecycle_admission import (
    configuration_changed as _configuration_changed,
)
from app.performance.service_lifecycle_admission import (
    configured_probe,
    configured_target,
    confirm_configuration,
    enabled_feature_extension,
)
from app.performance.service_lifecycle_admission import (
    source_refusal as _source_refusal,
)
from app.performance.service_lifecycle_admission import (
    validate_service as _validate_service,
)
from app.performance.service_lifecycle_models import (
    LIFECYCLE_INTERPRETATION,
    ServiceLifecycleReport,
    project_service_lifecycle,
)
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry

_KEY = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_SERVICE_TEMPLATE = "serveradmin/services/{service}"
_LIFECYCLE_TEMPLATE = _SERVICE_TEMPLATE + "/lifecycleinfos"

# Preserve the existing validator import used by focused native admission tests.
_enabled_feature_extension = enabled_feature_extension


def _timeout() -> OperationsError:
    return OperationsError(
        504,
        "SERVICE_LIFECYCLE_TIMEOUT",
        "The current service lifecycle read exceeded its fixed time budget; the result was withheld.",
    )


def _validate_lifecycle(body: dict) -> None:
    project_service_lifecycle(body)


class ServiceLifecycleService:
    DEADLINE_SECONDS = 90.0

    def __init__(
        self,
        client: InventoryClient,
        registry: TargetRegistry,
        probes: ServiceProbeRegistry,
        current_configuration: Callable[[], tuple[TargetRegistry, ServiceProbeRegistry]],
        confirm: Callable[[], None],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._client, self._registry, self._probes = client, registry, probes
        self._current_configuration, self._confirm, self._clock = current_configuration, confirm, clock

    @staticmethod
    def _probe(registry: ServiceProbeRegistry, key: str) -> ConfiguredServiceProbe | None:
        return configured_probe(registry, key)

    @staticmethod
    def _target(registry: TargetRegistry, source: str) -> InventoryTarget:
        return configured_target(registry, source)

    def _guard(
        self,
        probe: ConfiguredServiceProbe,
        target: InventoryTarget,
        witness: ServerAdmissionWitness | None,
    ) -> None:
        confirm_configuration(probe, target, witness, self._current_configuration, self._confirm)

    def _now(self, previous: datetime | None = None) -> datetime:
        now = self._clock()
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timedelta(0)
            or previous is not None
            and now < previous
        ):
            raise OperationsError(
                409,
                "SERVICE_LIFECYCLE_CLOCK_CHANGED",
                "The UTC read clock could not be confirmed; lifecycle markers were withheld.",
            )
        return now

    async def read(self, probe_key: str) -> ServiceLifecycleReport:
        self._confirm()
        if type(probe_key) is not str or _KEY.fullmatch(probe_key) is None:
            raise invalid_input("Choose one configured service probe for lifecycle inspection.")
        try:
            probe = self._probe(self._probes, probe_key)
        except (ValidationError, ValueError, TypeError, AttributeError):
            raise _configuration_changed() from None
        if probe is None:
            raise invalid_input("Choose one configured service probe for lifecycle inspection.")
        if probe.service_kind == "FeatureServer" and probe.lifecycle_admin_kind != "MapServer":
            raise OperationsError(
                503,
                "SERVICE_LIFECYCLE_UNSUPPORTED_KIND",
                "Current lifecycle inspection requires a configured MapServer or an explicit MapServer administrative mapping for a FeatureServer probe; no native source was contacted.",
            )
        try:
            target = self._target(self._registry, probe.source)
        except (ValidationError, ValueError, TypeError, AttributeError):
            raise _configuration_changed() from None

        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.DEADLINE_SECONDS
        witness: ServerAdmissionWitness | None = None
        now = self._now()

        def fence() -> None:
            nonlocal now
            self._guard(probe, target, witness)
            if loop.time() >= deadline:
                raise _timeout()
            now = self._now(now)

        client = self._client.with_confirmation(fence)
        resolver = MonitoringSourceResolver(client, TargetRegistry([target]))
        path = ("services", *probe.service_path[:-1], f"{probe.service_path[-1]}.MapServer")
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                fence()
                registered = await resolver.resolve_registration(probe.source, [])
                fence()
                if registered is None:
                    raise _source_refusal()
                witness = registered.witness
                fence()
                token = await client.exchange(target.public)
                fence()
                await client.read(
                    target.admin,
                    path,
                    _SERVICE_TEMPLATE,
                    token=token,
                    validate=lambda body: _validate_service(probe, body),
                )
                fence()
                response = await client.read(
                    target.admin,
                    (*path, "lifecycleinfos"),
                    _LIFECYCLE_TEMPLATE,
                    token=token,
                    validate=_validate_lifecycle,
                )
                fence()
                events, last_modified_at = project_service_lifecycle(response.body)
                await client.read(
                    target.admin,
                    path,
                    _SERVICE_TEMPLATE,
                    token=token,
                    validate=lambda body: _validate_service(probe, body),
                )
                fence()
                final = await resolver.resolve_registration(probe.source, [])
                fence()
                if final is None or final.witness != witness:
                    raise _source_refusal()
                result = ServiceLifecycleReport(
                    probe=probe.key,
                    source=probe.source,
                    checked_at=now,
                    events=events,
                    last_modified_at=last_modified_at,
                    interpretation=list(LIFECYCLE_INTERPRETATION),
                )
                fence()
        except TimeoutError:
            self._confirm()
            raise _timeout() from None
        except SharingError as error:
            fence()
            if error.code == "TIMEOUT":
                raise _timeout() from None
            if error.code == "SERVICE_LIFECYCLE_SERVICE_NOT_VERIFIED":
                raise _source_refusal() from None
            # Keep the same code and status; only the message names the cause so
            # an operator can tell a visibility refusal from a connection or
            # response failure without any raw upstream detail.
            if error.code == "NOT_VISIBLE":
                detail = (
                    "The service is not visible to this identity; "
                    "lifecycle markers were withheld."
                )
            elif error.code == "CONNECTION":
                detail = (
                    "The Portal connection could not be established; "
                    "lifecycle markers were withheld."
                )
            elif error.code in {"INVALID_RESPONSE", "ARCGIS_ERROR", "HTTP_RESPONSE"}:
                detail = (
                    "Portal returned an unusable lifecycle response; "
                    "lifecycle markers were withheld."
                )
            else:
                detail = (
                    "Current service lifecycle markers could not be read and verified; "
                    "the result was withheld."
                )
            raise OperationsError(503, "SERVICE_LIFECYCLE_UNAVAILABLE", detail) from None
        fence()
        return result
