"""Private allowlisted sampled observations, never a physical continuity proof."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime

from app.clients.sharing import SharingError
from app.inventory.registry import InventoryTarget
from app.monitoring.sources import ServerAdmissionWitness
from app.performance.cohort_models import COHORT_VERSION
from app.performance.service_lifecycle_models import ServiceLifecycleEvent, project_service_lifecycle
from app.performance.service_probe_config import ConfiguredServiceProbe
from app.performance.service_query_probes import _validate_layer


@dataclass(frozen=True)
class LayerObservation:
    layer_id: int
    layer_type: str
    capabilities: tuple[str, ...]


@dataclass(frozen=True)
class LifecycleObservation:
    events: tuple[ServiceLifecycleEvent, ...]
    last_modified_at: datetime


def project_layer(probe: ConfiguredServiceProbe, body: dict) -> LayerObservation:
    _validate_layer(probe, body)
    tokens = [token.strip() for token in body["capabilities"].split(",")]
    if (
        not 1 <= len(tokens) <= 32
        or len(set(tokens)) != len(tokens)
        or any(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}", token) is None for token in tokens)
    ):
        raise SharingError("INVALID_RESPONSE", "Current feature-layer capabilities were not verified.")
    return LayerObservation(body["id"], body["type"], tuple(sorted(tokens)))


def project_lifecycle(body: dict) -> LifecycleObservation:
    events, modified = project_service_lifecycle(body)
    if modified is None:
        raise ValueError("A sampled lifecycle comparison requires a last-modified marker.")
    return LifecycleObservation(tuple(events), modified)


def observation_digest(
    probe: ConfiguredServiceProbe,
    target: InventoryTarget,
    witness: ServerAdmissionWitness,
    layer: LayerObservation,
    lifecycle: LifecycleObservation,
) -> str:
    """Hash a versioned private projection; no arbitrary native properties are read."""
    projection = {
        "version": COHORT_VERSION,
        "configured": {
            "probe": probe.key,
            "source": probe.source,
            "public_url": target.public_url,
            "admin_url": target.admin_url,
            "service_path": list(probe.service_path),
            "service_kind": probe.service_kind,
            "lifecycle_admin_kind": probe.lifecycle_admin_kind,
            "layer_id": probe.layer_id,
        },
        "registration": {
            "source": witness.source,
            "organization_id": witness.organization_id,
            "registration_id": witness.registration_id,
            "public_url": witness.public_url,
            "admin_url": witness.admin_url,
        },
        "layer": {
            "id": layer.layer_id,
            "type": layer.layer_type,
            "capabilities": list(layer.capabilities),
        },
        "lifecycle": {
            "events": [
                {"type": event.type, "reported_at": event.reported_at.isoformat(timespec="milliseconds")}
                for event in lifecycle.events
            ],
            "last_modified_at": lifecycle.last_modified_at.isoformat(timespec="milliseconds"),
        },
    }
    payload = json.dumps(projection, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return hashlib.sha256(b"portal-console.observed-service-cohort\x00" + payload).hexdigest()
