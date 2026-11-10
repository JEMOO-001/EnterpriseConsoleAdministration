"""Bounded operator-declared relations; raw native resource URIs stay backend-only."""

import re
from collections.abc import Sequence
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.monitoring.log_projection import opaque_reference
from app.monitoring.metric_collector_models import MetricCollectionPlan
from app.monitoring.usage_association_models import ServerSource

_ALIAS = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_RESOURCE_REF = re.compile(r"resource-[a-f0-9]{16}")


class ConfiguredUsageResourceAssociation(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, hide_input_in_errors=True, revalidate_instances="always"
    )

    server_source: ServerSource
    resource_uri: Annotated[str, Field(strict=True, min_length=9, max_length=256, repr=False, exclude=True)]
    metrics: Annotated[tuple[MetricCollectionPlan, ...], Field(min_length=1, max_length=16)]

    @field_validator("resource_uri")
    @classmethod
    def exact_native_resource(cls, value: str) -> str:
        if not value.startswith("services/") or not value.isprintable() or value != value.strip():
            raise ValueError("A bounded exact native usage resource is required.")
        return value

    @field_validator("metrics", mode="before")
    @classmethod
    def exact_metric_selections(cls, value: object) -> tuple[MetricCollectionPlan, ...]:
        # JSON environment arrays become tuples; individual selectors stay strict.
        if not isinstance(value, (list, tuple)) or not 1 <= len(value) <= 16:
            raise ValueError("A bounded list of exact metric selections is required.")
        try:
            result = tuple(
                MetricCollectionPlan.model_validate(
                    item.model_dump(warnings=False) if isinstance(item, MetricCollectionPlan) else item,
                    strict=True,
                )
                for item in value
            )
        except (ValidationError, ValueError, TypeError, AttributeError):
            raise ValueError("Typed exact metric selections are required.") from None
        if len({(item.kind, item.source) for item in result}) != len(result):
            raise ValueError("Configured metric destinations must be unique for a native resource.")
        return result


def _source_keys(value: object, maximum: int) -> frozenset[str]:
    if (
        not isinstance(value, (set, frozenset))
        or len(value) > maximum
        or any(type(key) is not str or _ALIAS.fullmatch(key) is None for key in value)
    ):
        raise ValueError("Bounded configured source aliases are required.")
    return frozenset(value)


class UsageAssociationRegistry:
    """Validate references against configuration, never a reported URL or native destination."""

    def __init__(
        self,
        entries: Sequence[ConfiguredUsageResourceAssociation],
        *,
        server_sources: set[str] | frozenset[str],
        host_sources: set[str] | frozenset[str],
        database_sources: set[str] | frozenset[str],
    ):
        if (
            not isinstance(entries, (tuple, list))
            or len(entries) > 64
            or any(not isinstance(item, ConfiguredUsageResourceAssociation) for item in entries)
        ):
            raise ValueError("At most 64 typed configured native resource relations are supported.")
        self._servers = _source_keys(server_sources, 50)
        self._hosts = _source_keys(host_sources, 16)
        self._databases = _source_keys(database_sources, 16)
        self._entries = tuple(ConfiguredUsageResourceAssociation.model_validate(item) for item in entries)
        self._by_reference: dict[tuple[str, str], ConfiguredUsageResourceAssociation] = {}
        for entry in self._entries:
            if entry.server_source not in self._servers:
                raise ValueError("Every native usage relation requires a configured Server source.")
            if any(
                plan.source not in (self._hosts if plan.kind == "host" else self._databases)
                for plan in entry.metrics
            ):
                raise ValueError("Every metric destination requires a configured source of the exact kind.")
            reference = opaque_reference(entry.resource_uri, entry.server_source, "resource")
            key = (entry.server_source, reference)
            if key in self._by_reference:
                raise ValueError("Configured native resource relations must have unique exact references.")
            self._by_reference[key] = entry

    @property
    def signature(self) -> tuple:
        """Private immutable configuration snapshot, never a public or physical identity."""
        return self._entries, self._servers, self._hosts, self._databases

    def resolve(self, source: str, resource_ref: str) -> ConfiguredUsageResourceAssociation | None:
        if (
            type(source) is not str
            or _ALIAS.fullmatch(source) is None
            or type(resource_ref) is not str
            or _RESOURCE_REF.fullmatch(resource_ref) is None
        ):
            raise ValueError("Choose an exact configured Server and native resource reference.")
        return self._by_reference.get((source, resource_ref))
