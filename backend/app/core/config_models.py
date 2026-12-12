"""Backend configuration shapes: grants, sources, selections and registries.

These are plain validated values, not feature logic. This module imports only the
standard library, pydantic and ``app.core`` helpers, so ``app.core.config`` can use
it without importing the feature tree. Feature modules re-export the names they
used to define, so existing import sites keep working unchanged.
"""

import re
from collections.abc import Sequence
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)

from app.core.identifiers import opaque_reference, selected_id, text
from app.core.targets import TrustedTarget

# ---- Governed group sharing (was app.content.sharing_permissions). ----

SharingOperation = Literal["share", "unshare"]


class ConfiguredGroupSharingGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    portal_url: str = Field(repr=False)
    username: str = Field(repr=False)
    item_id: str = Field(repr=False)
    group_id: str = Field(repr=False)
    operation: SharingOperation

    @field_validator("portal_url")
    @classmethod
    def portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def operator(cls, value: str) -> str:
        return text(value, 128)

    @field_validator("item_id", "group_id")
    @classmethod
    def identifier(cls, value: str) -> str:
        return selected_id(value)

    @property
    def key(self) -> tuple[str, str, str, str, str]:
        return self.portal_url, self.username, self.item_id, self.group_id, self.operation


# ---- Inventory targets (was app.inventory.registry). ----

# At most 50 explicitly configured inventory targets; the same bound is enforced
# by the Settings field, the registry, and the service-inspection wiring.
MAX_INVENTORY_TARGETS = 50


class InventoryTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
    kind: Literal["server", "gateway"]
    label: Annotated[str, Field(min_length=1, max_length=80)]
    public_url: str
    admin_url: str | None = None

    @field_validator("public_url", "admin_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return TrustedTarget(value).base_url if value is not None else None

    @model_validator(mode="after")
    def server_requires_admin_base(self) -> "InventoryTarget":
        if (self.kind == "server") != (self.admin_url is not None):
            raise ValueError("Servers require an admin base; gateways must not have one.")
        return self

    @property
    def public(self) -> TrustedTarget:
        return TrustedTarget(self.public_url)

    @property
    def admin(self) -> TrustedTarget | None:
        return TrustedTarget(self.admin_url) if self.admin_url else None

    @property
    def admin_site(self) -> TrustedTarget | None:
        """The documented registration site base: the configured Administrator API root without
        its single terminal /admin, when a context segment remains. Used only for comparison;
        every request still uses the configured admin root itself."""
        if self.admin_url is None:
            return None
        parts = urlsplit(self.admin_url).path.split("/")[1:]
        if len(parts) < 2 or parts[-1] != "admin":
            return None
        return TrustedTarget(self.admin_url.removesuffix("/admin"))

    def reported_admin(self, value: object) -> bool:
        """Whether a reported admin address names this configured site: the exact configured
        API root, or the site base derived from it. The value never becomes a target."""
        if not isinstance(value, str) or self.admin is None:
            return False
        site = self.admin_site
        return self.admin.matches(value) or (site is not None and site.matches(value))


class TargetRegistry:
    def __init__(self, targets: list[InventoryTarget]):
        if len(targets) > MAX_INVENTORY_TARGETS or len({target.key for target in targets}) != len(targets):
            raise ValueError(
                f"Inventory requires at most {MAX_INVENTORY_TARGETS} uniquely named configured targets."
            )
        servers = [target for target in targets if target.kind == "server"]
        if len({target.public_url for target in servers}) != len(servers):
            raise ValueError("Configured server public bases must be unique.")
        self._targets = tuple(targets)

    @property
    def gateways(self) -> tuple[InventoryTarget, ...]:
        return tuple(target for target in self._targets if target.kind == "gateway")

    @property
    def servers(self) -> tuple[InventoryTarget, ...]:
        return tuple(target for target in self._targets if target.kind == "server")

    def server(self, public_url: object, admin_url: object) -> InventoryTarget | None:
        if not isinstance(public_url, str) or not isinstance(admin_url, str):
            return None
        return next(
            (
                target
                for target in self._targets
                if target.kind == "server"
                and target.public.matches(public_url)
                and target.reported_admin(admin_url)
            ),
            None,
        )


# ---- Data Store validation (was app.inventory.data_validation_models). ----

ValidationOperation = Literal["validate_all", "machine"]
DeclaredKind = Literal["relational", "tile_cache", "spatiotemporal", "graph", "object"]
Alias = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]

# The documented Windows 11.4 roots. The configured kind selects one; configuration never
# supplies the root text itself.
ROOTS: dict[str, str] = {
    "relational": "enterpriseDatabases",
    "tile_cache": "nosqlDatabases",
    "spatiotemporal": "nosqlDatabases",
    "graph": "nosqlDatabases",
    "object": "cloudStores",
}
# Path selectors, not destinations: ASCII letters, digits, underscore, dot and hyphen, including
# legitimate Windows underscore host names. Full-match only; traversal is refused separately.
_ITEM = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_MACHINE = re.compile(r"[A-Za-z0-9_](?:[A-Za-z0-9_.-]{0,251}[A-Za-z0-9_])?")
_DV_ALIAS = re.compile(r"[a-z][a-z0-9_-]{0,47}")


def selector_segment(value: object, pattern: re.Pattern[str]) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None or ".." in value:
        raise ValueError("A configured Data Store selector segment is invalid.")
    return value


def item_segment(value: object) -> str:
    return selector_segment(value, _ITEM)


def machine_segment(value: object) -> str:
    return selector_segment(value, _MACHINE)


def alias(value: object) -> str:
    if type(value) is not str or _DV_ALIAS.fullmatch(value) is None:
        raise ValueError("A configured alias is invalid.")
    return value


class ConfiguredDataValidationGrant(BaseModel):
    """A Console permission for one operation on one configured Server; no native authority."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: Alias
    operation: ValidationOperation
    portal_url: str = Field(min_length=1, max_length=2048, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)

    @field_validator("portal_url")
    @classmethod
    def canonical_portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("An exact printable Data Store validation operator account is required.")
        return value


class ConfiguredDataStoreMachine(BaseModel):
    """One backend-configured machine selector. Item and machine names stay backend-only."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    key: str
    label: str = Field(min_length=1, max_length=80)
    source: Alias
    kind: DeclaredKind
    item_name: str = Field(repr=False, exclude=True)
    machine: str = Field(repr=False, exclude=True)

    @field_validator("key")
    @classmethod
    def valid_key(cls, value: object) -> str:
        return alias(value)

    @field_validator("label")
    @classmethod
    def printable_label(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("A printable selector label is required.")
        return value

    @field_validator("item_name")
    @classmethod
    def valid_item(cls, value: object) -> str:
        return item_segment(value)

    @field_validator("machine")
    @classmethod
    def valid_machine(cls, value: object) -> str:
        return machine_segment(value)

    @property
    def root(self) -> str:
        return ROOTS[self.kind]

    @property
    def path(self) -> str:
        return f"/{self.root}/{self.item_name}"


# ---- Monitoring usage selections (was app.monitoring.models / usage_models /
# collector_models). ----

SourceKey = Annotated[str, Field(pattern=r"^(Portal|Console|IIS:[a-f0-9]{40}|[a-z][a-z0-9_-]{0,47})$")]


class UsageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    report_ref: Annotated[str, Field(pattern=r"^report-[a-f0-9]{16}$")]
    machine: Annotated[str, Field(max_length=128)] = ""

    @field_validator("machine")
    @classmethod
    def printable_machine(cls, value: str) -> str:
        if value and not value.isprintable():
            raise ValueError("Machine filters require printable text.")
        return value.strip()


class UsageRequest(UsageQuery):
    source: SourceKey


class LogCollectionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    kind: Literal["logs"] = "logs"
    source: SourceKey
    window_seconds: int = Field(default=120, strict=True, ge=60, le=3600)
    level: Literal["SEVERE", "WARNING"] = "WARNING"


class UsageCollectionPlan(UsageRequest):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    kind: Literal["usage"] = "usage"

    @model_validator(mode="after")
    def server_source(self) -> "UsageCollectionPlan":
        if self.source == "Portal":
            raise ValueError("Existing usage reports require a configured Server source.")
        return self


CollectionPlan = Annotated[LogCollectionPlan | UsageCollectionPlan, Field(discriminator="kind")]


# ---- Database metric sources (was app.monitoring.hosts.database_models). ----

DatabaseEngine = Literal["postgresql", "sqlserver", "oracle"]
DatabaseSourceRef = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]


class DatabaseConnectionSettings(BaseModel):
    """Injected server configuration; never accepted in an HTTP metric request or returned."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    engine: DatabaseEngine
    host: str = Field(min_length=1, max_length=253, repr=False)
    port: int = Field(ge=1, le=65535)
    database: str = Field(min_length=1, max_length=128, repr=False)
    username: str = Field(min_length=1, max_length=128, repr=False)
    password: SecretStr = Field(repr=False, exclude=True)
    # Expected Oracle server certificate subject; the Oracle transport refuses to connect without it.
    oracle_server_cert_dn: str | None = Field(default=None, max_length=2048, repr=False, exclude=True)

    @field_validator("oracle_server_cert_dn")
    @classmethod
    def printable_server_name(cls, value: str | None) -> str | None:
        if value is not None and (not value.isprintable() or value != value.strip()):
            raise ValueError("A printable configured server certificate name is required.")
        return value

    @field_validator("password")
    @classmethod
    def bounded_password(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value()) <= 4096:
            raise ValueError("A bounded backend database credential is required.")
        return value

    @field_validator("host")
    @classmethod
    def host_only(cls, value: str) -> str:
        # An authority is configured separately from driver options, SQL, URLs and paths.
        if not re.fullmatch(r"[A-Za-z0-9_.:-]+", value) or value.startswith((".", "-")):
            raise ValueError("A configured database host is required.")
        return value

    @field_validator("database", "username")
    @classmethod
    def printable_identifier(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("A printable configured database identifier is required.")
        return value


class ConfiguredDatabaseSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    key: DatabaseSourceRef
    engine: DatabaseEngine
    connection: DatabaseConnectionSettings | None = Field(default=None, repr=False, exclude=True)


class ConfiguredDatabaseReadGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: DatabaseSourceRef
    portal_url: str = Field(min_length=1, max_length=2048, repr=False)
    username: str = Field(min_length=1, max_length=128, repr=False)

    @field_validator("portal_url")
    @classmethod
    def canonical_portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def exact_printable_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("A printable exact database reader account is required.")
        return value


# ---- Host metric sources (was app.monitoring.hosts.host_models). ----

HostSourceRef = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]


class HostConnectionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    base_url: str = Field(repr=False, exclude=True)
    read_key: SecretStr = Field(repr=False, exclude=True)

    @field_validator("base_url")
    @classmethod
    def configured_origin(cls, value: str) -> str:
        target = TrustedTarget(value)
        if urlsplit(target.base_url).path:
            raise ValueError("An origin-only configured HTTPS agent target is required.")
        return target.base_url

    @field_validator("read_key")
    @classmethod
    def bounded_separate_key(cls, value: SecretStr) -> SecretStr:
        key = value.get_secret_value()
        if (
            not 32 <= len(key) <= 256
            or not key.isascii()
            or any(ord(char) <= 32 or ord(char) == 127 for char in key)
        ):
            raise ValueError("A bounded separate agent read credential is required.")
        return value


class ConfiguredHostSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    key: HostSourceRef
    connection: HostConnectionSettings | None = Field(default=None, repr=False, exclude=True)


class ConfiguredHostReadGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: HostSourceRef
    portal_url: str = Field(repr=False)
    username: str = Field(min_length=1, max_length=128, repr=False)

    @field_validator("portal_url")
    @classmethod
    def canonical_portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("An exact printable agent reader account is required.")
        return value


# ---- Temporary logging grants and recovery (was app.monitoring.logs.log_debug_models /
# log_debug_recovery_models). ----

LogDebugSource = Literal["Portal"] | Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]


class ConfiguredLogDebugGrant(BaseModel):
    """A Console permission only; native authority and restoration are separate checks."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: LogDebugSource
    portal_url: str = Field(min_length=1, max_length=2048, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)

    @field_validator("portal_url")
    @classmethod
    def canonical_portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("An exact printable temporary-logging operator account is required.")
        return value


class ConfiguredLogDebugRecovery(BaseModel):
    """Explicit permission to recover existing logging duties on selected sources only.

    Configuration supplies no native permission proof and enables no new FINE action.
    Never serialize this object into storage, API responses, traces or browser caches.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)
    token: SecretStr = Field(repr=False, exclude=True)
    expires_at: AwareDatetime = Field(repr=False, exclude=True)
    sources: tuple[LogDebugSource, ...] = Field(min_length=1, max_length=51, repr=False, exclude=True)

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("Recovery requires an exact printable backend account.")
        return value

    @field_validator("token")
    @classmethod
    def bounded_token(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not 1 <= len(raw) <= 4096 or any(not 33 <= ord(char) <= 126 for char in raw):
            raise ValueError("Recovery credential has an invalid format.")
        return value

    @field_validator("sources")
    @classmethod
    def unique_sources(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("Recovery requires unique exact source aliases.")
        return value


# ---- Metric selections (was app.monitoring.metrics.metric_collector_models). ----

MetricCollectionKind = Literal["database", "host"]


class MetricCollectionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    kind: MetricCollectionKind
    source: DatabaseSourceRef


# ---- Usage resource associations (was app.monitoring.usage.usage_association_config /
# usage_association_models). ----

ServerSource = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
_USAGE_ALIAS = re.compile(r"[a-z][a-z0-9_-]{0,47}")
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
        or any(type(key) is not str or _USAGE_ALIAS.fullmatch(key) is None for key in value)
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
            or _USAGE_ALIAS.fullmatch(source) is None
            or type(resource_ref) is not str
            or _RESOURCE_REF.fullmatch(resource_ref) is None
        ):
            raise ValueError("Choose an exact configured Server and native resource reference.")
        return self._by_reference.get((source, resource_ref))


# ---- Service probes (was app.performance.service_probe_config). ----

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
