"""Service configuration cannot introduce arbitrary query shapes or destinations."""

import json

import pytest
from pydantic import ValidationError

from app.inventory.registry import InventoryTarget, TargetRegistry
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry
from tests.test_monitoring_sources import CONFIGURED

CONFIG = {
    "key": "synthetic-empty-count",
    "source": "hosting",
    "label": "Synthetic empty-count layer",
    "service_path": ("Synthetic", "EmptyCount"),
    "service_kind": "FeatureServer",
    "layer_id": 0,
}


def configured(**changes):
    return ConfiguredServiceProbe(**{**CONFIG, **changes})


def test_configured_layer_paths_are_bounded_and_json_arrays_are_accepted_without_coercing_scalars():
    probe = ConfiguredServiceProbe.model_validate_json(json.dumps(CONFIG))
    assert probe.layer_segments == ("rest", "services", "Synthetic", "EmptyCount", "FeatureServer", "0")
    assert configured(
        service_path=("RootLayer",), service_kind="MapServer", layer_id=99_999
    ).layer_segments == ("rest", "services", "RootLayer", "MapServer", "99999")
    with pytest.raises(ValidationError):
        probe.layer_id = 1


@pytest.mark.parametrize(
    "changes",
    [
        {"key": True},
        {"key": "Upper"},
        {"key": "a" * 49},
        {"key": "a\n"},
        {"source": "hosting/other"},
        {"source": 1},
        {"source": "https://foreign.invalid/arcgis"},
        {"label": ""},
        {"label": " "},
        {"label": "Synthetic\nsecret"},
        {"label": "a" * 81},
        {"service_path": ()},
        {"service_path": ("one", "two", "three")},
        {"service_path": ("../layer",)},
        {"service_path": ("a/b",)},
        {"service_path": ("a%2fb",)},
        {"service_path": ("layer?where=1=1",)},
        {"service_path": ("unicodeé",)},
        {"service_path": ("a\n",)},
        {"service_path": (1,)},
        {"service_path": ("a" * 81,)},
        {"service_path": "one"},
        {"service_kind": "ImageServer"},
        {"service_kind": "featureserver"},
        {"layer_id": True},
        {"layer_id": "0"},
        {"layer_id": 0.0},
        {"layer_id": -1},
        {"layer_id": 100_000},
        {"where": "1=1"},
        {"url": "https://foreign.invalid/arcgis"},
    ],
)
def test_configuration_refuses_out_of_contract_values_with_input_hidden(changes):
    with pytest.raises(ValidationError) as caught:
        configured(**changes)
    assert "input_value" not in str(caught.value)


def test_registry_is_disabled_when_empty_and_keeps_an_immutable_selection_catalog():
    targets = TargetRegistry([CONFIGURED])
    assert ServiceProbeRegistry([], targets).probes == ()
    probe = configured()
    original = [probe]
    registry = ServiceProbeRegistry(original, targets)
    original.clear()
    assert registry.probes == (probe,)
    assert registry.get(probe.key) == probe
    assert registry.get("unknown") is None and registry.get([]) is None


def test_registry_rejects_duplicate_aliases_or_physical_layer_and_accepts_distinct_layers():
    targets = TargetRegistry([CONFIGURED])
    probe = configured()
    with pytest.raises(ValueError, match="keys must be unique"):
        ServiceProbeRegistry([probe, configured(layer_id=1)], targets)
    with pytest.raises(ValueError, match="destinations must be unique"):
        ServiceProbeRegistry([probe, configured(key="duplicate", label="Other label")], targets)
    assert len(ServiceProbeRegistry([probe, configured(key="other", layer_id=1)], targets).probes) == 2


def test_registry_accepts_sixteen_but_refuses_larger_or_untyped_configuration():
    targets = TargetRegistry([CONFIGURED])
    probes = [configured(key=f"layer-{number}", layer_id=number) for number in range(16)]
    assert len(ServiceProbeRegistry(probes, targets).probes) == 16
    with pytest.raises(ValueError, match="At most 16 typed"):
        ServiceProbeRegistry([*probes, configured(key="layer-16", layer_id=16)], targets)
    with pytest.raises(ValueError, match="At most 16 typed"):
        ServiceProbeRegistry([CONFIG], targets)


def test_only_an_existing_configured_server_alias_can_supply_a_service_destination():
    gateway = InventoryTarget(
        key="gateway", kind="gateway", label="Synthetic gateway", public_url="https://gateway.invalid"
    )
    for source, targets in [
        ("unconfigured", TargetRegistry([CONFIGURED])),
        ("gateway", TargetRegistry([gateway])),
        ("hosting", TargetRegistry([])),
    ]:
        with pytest.raises(ValueError, match="configured Server source"):
            ServiceProbeRegistry([configured(source=source)], targets)


def test_registry_revalidates_prebuilt_models_so_bypassed_validation_cannot_expand_a_destination():
    bypassed = ConfiguredServiceProbe.model_construct(**{**CONFIG, "service_path": ("../foreign",)})
    with pytest.raises(ValidationError):
        ServiceProbeRegistry([bypassed], TargetRegistry([CONFIGURED]))
