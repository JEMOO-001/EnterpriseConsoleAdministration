"""Shared configured service snapshots and current native identity admission."""

from collections.abc import Callable

from pydantic import ValidationError

from app.clients.sharing import SharingError
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.sources import ServerAdmissionWitness
from app.operations.policy import OperationsError
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry


def source_refusal() -> OperationsError:
    return OperationsError(
        503,
        "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED",
        "Current configured service identity and registration could not be verified; lifecycle markers were withheld.",
    )


def configuration_changed() -> OperationsError:
    return OperationsError(
        409,
        "SERVICE_LIFECYCLE_CONFIGURATION_CHANGED",
        "Current service lifecycle configuration could not be confirmed; the result was withheld.",
    )


def configured_probe(registry: ServiceProbeRegistry, key: str) -> ConfiguredServiceProbe | None:
    if not isinstance(registry, ServiceProbeRegistry):
        raise ValueError("A configured service probe registry is required.")
    value = registry.get(key)
    return (
        ConfiguredServiceProbe.model_validate(value.model_dump(warnings=False), strict=True)
        if isinstance(value, ConfiguredServiceProbe)
        else None
    )


def configured_target(registry: TargetRegistry, source: str) -> InventoryTarget:
    if not isinstance(registry, TargetRegistry):
        raise ValueError("A configured Server registry is required.")
    matches = [target for target in registry.servers if target.key == source]
    if len(matches) != 1:
        raise ValueError("One configured Server is required.")
    return InventoryTarget.model_validate(matches[0].model_dump(warnings=False), strict=True)


def confirm_configuration(
    probe: ConfiguredServiceProbe,
    target: InventoryTarget,
    witness: ServerAdmissionWitness | None,
    current_configuration: Callable[[], tuple[TargetRegistry, ServiceProbeRegistry]],
    confirm: Callable[[], None],
) -> None:
    confirm()
    try:
        registry, probes = current_configuration()
        current = configured_target(registry, probe.source)
        if configured_probe(probes, probe.key) != probe or (current.public_url, current.admin_url) != (
            target.public_url,
            target.admin_url,
        ):
            raise ValueError("The configured lifecycle destination changed.")
    except (ValidationError, ValueError, TypeError, AttributeError):
        raise configuration_changed() from None
    if witness is not None and (
        not isinstance(witness, ServerAdmissionWitness)
        or witness.source != probe.source
        or (witness.public_url, witness.admin_url) != (target.public_url, target.admin_url)
    ):
        raise source_refusal()
    confirm()


def enabled_feature_extension(body: dict) -> bool:
    rows = body.get("extensions")
    if type(rows) is not list or len(rows) > 64:
        return False
    feature = None
    for row in rows:
        if type(row) is not dict:
            return False
        name = row.get("typeName")
        if (
            type(name) is not str
            or not name.strip()
            or len(name) > 80
            or not name.isascii()
            or not name.isprintable()
        ):
            return False
        if name == "FeatureServer":
            if feature is not None:
                return False
            feature = row
    if feature is None:
        return False
    enabled = feature.get("enabled")
    return enabled is True or type(enabled) is str and enabled == "true"


def validate_service(probe: ConfiguredServiceProbe, body: dict) -> None:
    if (
        body.get("serviceName") != probe.service_path[-1]
        or body.get("type") != "MapServer"
        or probe.service_kind == "FeatureServer"
        and not enabled_feature_extension(body)
    ):
        raise SharingError(
            "SERVICE_LIFECYCLE_SERVICE_NOT_VERIFIED",
            "The current configured administrative service identity could not be verified.",
            503,
        )
