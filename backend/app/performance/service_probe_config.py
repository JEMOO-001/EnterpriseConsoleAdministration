"""Backend-only, bounded destinations for one fixed service query shape."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.inventory.registry import TargetRegistry

_KEY = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_SEGMENT = re.compile(r"[A-Za-z0-9_-]{1,80}")
_Alias = Annotated[str, Field(strict=True, min_length=1, max_length=48)]
_ServiceSegment = Annotated[str, Field(strict=True, min_length=1, max_length=80)]


class ConfiguredServiceProbe(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, hide_input_in_errors=True, revalidate_instances="always"
    )

    key: _Alias
    source: _Alias
    label: Annotated[str, Field(strict=True, min_length=1, max_length=80)]
    service_path: Annotated[tuple[_ServiceSegment, ...], Field(min_length=1, max_length=2)]
    service_kind: Literal["MapServer", "FeatureServer"]
    layer_id: Annotated[int, Field(strict=True, ge=0, le=99_999)]
    lifecycle_admin_kind: Literal["MapServer"] | None = None

    @field_validator("key", "source")
    @classmethod
    def validate_alias(cls, value: str) -> str:
        if _KEY.fullmatch(value) is None:
            raise ValueError("A configured service probe requires a bounded lowercase alias.")
        return value

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        if not value.isprintable() or not value.strip():
            raise ValueError("A configured service probe requires a printable label.")
        return value

    @field_validator("service_path")
    @classmethod
    def validate_path(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(_SEGMENT.fullmatch(segment) is None for segment in value):
            raise ValueError("A configured service path requires one or two bounded ASCII segments.")
        return value

    @property
    def layer_segments(self) -> tuple[str, ...]:
        return ("rest", "services", *self.service_path, self.service_kind, str(self.layer_id))


class ServiceProbeRegistry:
    """Configuration validation never contacts or learns a destination from a source."""

    def __init__(self, probes: list[ConfiguredServiceProbe], targets: TargetRegistry):
        if len(probes) > 16 or any(not isinstance(probe, ConfiguredServiceProbe) for probe in probes):
            raise ValueError("At most 16 typed configured service probes are supported.")
        probes = [ConfiguredServiceProbe.model_validate(probe) for probe in probes]
        if len({probe.key for probe in probes}) != len(probes):
            raise ValueError("Configured service probe keys must be unique.")
        identities = {
            (probe.source, probe.service_path, probe.service_kind, probe.layer_id) for probe in probes
        }
        if len(identities) != len(probes):
            raise ValueError("Configured service probe destinations must be unique.")
        sources = {target.key for target in targets.servers}
        if any(probe.source not in sources for probe in probes):
            raise ValueError("Every configured service probe requires a configured Server source.")
        self._probes = tuple(probes)
        self._by_key = {probe.key: probe for probe in probes}

    @property
    def probes(self) -> tuple[ConfiguredServiceProbe, ...]:
        return self._probes

    def get(self, key: str) -> ConfiguredServiceProbe | None:
        return self._by_key.get(key) if type(key) is str else None
