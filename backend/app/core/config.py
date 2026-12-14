from datetime import datetime
from ipaddress import ip_address, ip_network
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.app_settings_file import AppSettingsSource
from app.core.config_models import (
    MAX_INVENTORY_TARGETS,
    CollectionPlan,
    ConfiguredDatabaseReadGrant,
    ConfiguredDatabaseSource,
    ConfiguredDataStoreMachine,
    ConfiguredDataValidationGrant,
    ConfiguredGroupSharingGrant,
    ConfiguredHostReadGrant,
    ConfiguredHostSource,
    ConfiguredLogDebugGrant,
    ConfiguredLogDebugRecovery,
    ConfiguredServiceProbe,
    ConfiguredUsageResourceAssociation,
    InventoryTarget,
    MetricCollectionPlan,
    ServiceProbeRegistry,
    TargetRegistry,
    UsageAssociationRegistry,
)

ROOT = Path(__file__).resolve().parents[3]
# Ignored by Git; resolved from this file, so the location does not depend on the working directory.
RUNTIME_DIRECTORY = ROOT / ".runtime"
LOCAL_DATABASE = RUNTIME_DIRECTORY / "console.sqlite3"


def is_loopback_host(hostname: str) -> bool:
    if hostname == "localhost":
        return True
    try:
        return ip_address(hostname).is_loopback
    except ValueError:
        return False


# Explicit local-network ranges only. `ip_address(...).is_private` is not used
# here: it is also True for documentation and other reserved ranges (for
# example 203.0.113.5), which are not on this machine's local network.
_LOCAL_NETWORKS = (
    ip_network("10.0.0.0/8"),
    ip_network("172.16.0.0/12"),
    ip_network("192.168.0.0/16"),
    ip_network("169.254.0.0/16"),
    ip_network("fc00::/7"),
    ip_network("fe80::/10"),
)


def is_local_network_host(hostname: str) -> bool:
    """True for a host reachable only on this machine or its local network.

    Loopback, `localhost`, RFC 1918 private IPv4, link-local IPv4, and IPv6
    unique-local / link-local addresses. A public or documentation address is
    never a local-network host, whatever its `is_private` flag says.
    """
    if hostname == "localhost":
        return True
    try:
        address = ip_address(hostname)
    except ValueError:
        return False
    if address.is_loopback:
        return True
    return any(address.version == network.version and address in network for network in _LOCAL_NETWORKS)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CONSOLE_",
        env_file=ROOT / ".env",
        extra="ignore",
        # Validation errors must never repeat a configured value such as a database password.
        hide_input_in_errors=True,
    )

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        # Order = priority: explicit arguments, environment, .env, then the in-app store, then defaults.
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            AppSettingsSource(settings_cls),
            file_secret_settings,
        )

    # Placeholder until set in the setup guide (/setup) or CONSOLE_PORTAL_URL; there is no built-in Portal.
    portal_url: str = "https://portal.example.com/portal"
    expected_arcgis_version: str = "11.4"
    target_os: str = "Windows"
    probe_timeout_seconds: float = Field(default=8, ge=1, le=30)
    health_cache_seconds: int = Field(default=30, ge=10, le=300)
    slow_threshold_ms: int = Field(default=2000, ge=100, le=30000)
    ca_bundle: str = ""
    # Command-line reads only; the browser API never falls back to this identity.
    portal_token: SecretStr | None = None
    # Aliases are not prefixed: the only environment name is CONSOLE_ORIGIN (never
    # CONSOLE_CONSOLE_ORIGIN), and Settings(console_origin=...) still works.
    console_origin: str = Field(
        default="http://127.0.0.1:5173", validation_alias=AliasChoices("CONSOLE_ORIGIN", "console_origin")
    )
    # Production run mode (see docs/PRODUCTION.md). The https origin people open when the Console
    # is served for a team; empty keeps the loopback/local-network behaviour.
    public_origin: str = ""
    # Serve the built frontend (frontend/dist) from the backend, so one HTTPS port is all there is.
    serve_frontend: bool = False
    # Files on this machine, read by scripts/backend.py only to start the HTTPS listener.
    tls_cert_file: str = ""
    tls_key_file: str = ""
    # Operation records. Unset means the local SQLite development file in .runtime; production
    # uses postgresql+asyncpg. The URL is a secret and is never logged or returned.
    database_url: SecretStr | None = None
    # False requires the schema to be migrated beforehand (least-privilege database accounts).
    database_migrate_on_start: bool = True
    # Background execution of queued jobs and enabled schedules in this process.
    worker_enabled: bool = True
    trace_retention_days: int = Field(default=30, ge=1, le=365)
    # Signed-in session length. Idle = minutes without content activity; max = hours from sign-in,
    # also requested as the Portal token lifetime (Portal may grant less, which then wins).
    session_idle_minutes: int = Field(default=15, ge=5, le=720)
    session_max_hours: int = Field(default=1, ge=1, le=12)
    # JSON environment list, set by backend operators only. Discovery cannot modify it.
    inventory_targets: list[InventoryTarget] = Field(default_factory=list, max_length=MAX_INVENTORY_TARGETS)
    service_probes: list[ConfiguredServiceProbe] = Field(
        default_factory=list, max_length=16, repr=False, exclude=True
    )
    # Exact native usage resource relations, configured by backend operators only.
    # These are declared associations, never inferred dependencies or new read grants.
    usage_resource_associations: list[ConfiguredUsageResourceAssociation] = Field(
        default_factory=list, max_length=64, repr=False, exclude=True
    )
    # Future governed FINE/15-minute logging only; this does not enable a native write endpoint.
    # Empty grants and the disabled default refuse all operators, independently of Portal roles.
    log_debug_enabled: bool = False
    log_debug_grants: list[ConfiguredLogDebugGrant] = Field(
        default_factory=list, max_length=256, repr=False, exclude=True
    )
    # Restore-only backend identity. Never inferred from new-action grants or a collector.
    log_debug_recovery: ConfiguredLogDebugRecovery | None = Field(default=None, repr=False, exclude=True)
    # Explicit recovery lifecycle opt-in; new-action disable does not revoke recovery duties.
    log_debug_recovery_worker_enabled: bool = False
    # Explicit single-attempt Data Store validation POSTs; disabled with no grants by default.
    # Machine selectors name operator-declared kinds and fixed native paths, never discovered ones.
    data_validation_enabled: bool = False
    data_validation_grants: list[ConfiguredDataValidationGrant] = Field(
        default_factory=list, max_length=256, repr=False, exclude=True
    )
    data_validation_machines: list[ConfiguredDataStoreMachine] = Field(
        default_factory=list, max_length=32, repr=False, exclude=True
    )
    # Future group-only writer: off, read-only, and no exact grants by default.
    # These declarations do not install an action endpoint or grant native privileges.
    group_sharing_enabled: bool = False
    group_sharing_read_only: bool = True
    group_sharing_grants: list[ConfiguredGroupSharingGrant] = Field(
        default_factory=list, max_length=256, repr=False, exclude=True
    )
    # A separate backend-only identity for unattended collectors. Never copied from a browser session.
    collector_username: str = Field(default="", max_length=128)
    collector_token: SecretStr | None = None
    collector_token_expires_at: datetime | None = None
    monitoring_collection_plans: list[CollectionPlan] = Field(
        default_factory=list, max_length=8, repr=False, exclude=True
    )
    metric_collection_plans: list[MetricCollectionPlan] = Field(
        default_factory=list, max_length=8, repr=False, exclude=True
    )
    # Separate privileged database sources and exact reader grants; JSON environment lists only.
    # They never come from a Portal token or browser request, and defaults make no grants/contact.
    database_metric_sources: list[ConfiguredDatabaseSource] = Field(
        default_factory=list, max_length=16, repr=False, exclude=True
    )
    database_metric_read_grants: list[ConfiguredDatabaseReadGrant] = Field(
        default_factory=list, max_length=256, repr=False, exclude=True
    )
    host_metric_sources: list[ConfiguredHostSource] = Field(
        default_factory=list, max_length=16, repr=False, exclude=True
    )
    host_metric_read_grants: list[ConfiguredHostReadGrant] = Field(
        default_factory=list, max_length=256, repr=False, exclude=True
    )

    @model_validator(mode="after")
    def validate_log_debug_recovery(self) -> "Settings":
        recovery = self.log_debug_recovery
        if recovery is None:
            return self
        sources = {"Portal"} | {target.key for target in self.inventory_targets if target.kind == "server"}
        if any(source not in sources for source in recovery.sources):
            raise ValueError("Recovery requires this Portal or an explicitly configured Server alias.")
        from hmac import compare_digest

        if any(
            credential is not None
            and compare_digest(
                recovery.token.get_secret_value().encode("utf-8"),
                credential.get_secret_value().encode("utf-8"),
            )
            for credential in (self.portal_token, self.collector_token)
        ):
            raise ValueError("Recovery requires a credential separate from CLI and collector credentials.")
        return self

    @model_validator(mode="after")
    def validate_log_debug_grants(self) -> "Settings":
        from app.core.targets import TrustedTarget

        if not self.log_debug_grants:
            return self
        portal = TrustedTarget(self.portal_url).base_url
        sources = {"Portal"} | {target.key for target in self.inventory_targets if target.kind == "server"}
        keys = {(grant.portal_url, grant.username, grant.source) for grant in self.log_debug_grants}
        if len(keys) != len(self.log_debug_grants):
            raise ValueError("Temporary logging requires unique exact Console source grants.")
        if any(grant.portal_url != portal or grant.source not in sources for grant in self.log_debug_grants):
            raise ValueError("Temporary logging grants require this configured Portal and a remote source.")
        return self

    @model_validator(mode="after")
    def validate_group_sharing(self) -> "Settings":
        from app.content.sharing_permissions import GroupSharingPolicy

        if self.group_sharing_grants:
            GroupSharingPolicy(
                self.group_sharing_enabled,
                self.group_sharing_read_only,
                self.portal_url,
                self.group_sharing_grants,
            )
        return self

    @model_validator(mode="after")
    def validate_data_validation(self) -> "Settings":
        from app.core.targets import TrustedTarget

        if not self.data_validation_grants and not self.data_validation_machines:
            return self
        portal = TrustedTarget(self.portal_url).base_url
        servers = {target.key for target in self.inventory_targets if target.kind == "server"}
        grants = {
            (grant.portal_url, grant.username, grant.source, grant.operation)
            for grant in self.data_validation_grants
        }
        if len(grants) != len(self.data_validation_grants):
            raise ValueError("Data Store validation requires unique exact Console grants.")
        if any(
            grant.portal_url != portal or grant.source not in servers for grant in self.data_validation_grants
        ):
            raise ValueError("Data Store validation grants require this Portal and a configured Server.")
        machines = self.data_validation_machines
        if len({machine.key for machine in machines}) != len(machines) or len(
            {
                (machine.source, machine.root, machine.item_name.casefold(), machine.machine.casefold())
                for machine in machines
            }
        ) != len(machines):
            raise ValueError("Data Store machine selectors require unique keys and unique selections.")
        if any(machine.source not in servers for machine in machines):
            raise ValueError("Data Store machine selectors require a configured Server.")
        return self

    @model_validator(mode="after")
    def validate_service_probes(self) -> "Settings":
        ServiceProbeRegistry(self.service_probes, TargetRegistry(self.inventory_targets))
        return self

    @model_validator(mode="after")
    def validate_usage_resource_associations(self) -> "Settings":
        UsageAssociationRegistry(
            self.usage_resource_associations,
            server_sources={target.key for target in self.inventory_targets if target.kind == "server"},
            host_sources={source.key for source in self.host_metric_sources},
            database_sources={source.key for source in self.database_metric_sources},
        )
        return self

    @model_validator(mode="after")
    def validate_metric_collection_plans(self) -> "Settings":
        sources = {
            "database": {source.key for source in self.database_metric_sources},
            "host": {source.key for source in self.host_metric_sources},
        }
        selections = set()
        for plan in self.metric_collection_plans:
            if plan.source not in sources[plan.kind]:
                raise ValueError("Native metric collection requires an explicitly configured source alias.")
            key = (plan.kind, plan.source)
            if key in selections:
                raise ValueError("Configure one native metric selection per kind and source.")
            selections.add(key)
        return self

    @model_validator(mode="after")
    def validate_monitoring_collection_plans(self) -> "Settings":
        from app.monitoring.logs.log_source_identity import iis_source_selector

        servers = {target.key for target in self.inventory_targets if target.kind == "server"}
        local_logs = {"Console"} | {
            iis_source_selector(source.key, source.connection.base_url if source.connection else None)
            for source in self.host_metric_sources
        }
        selections = set()
        for plan in self.monitoring_collection_plans:
            allowed = servers | {"Portal"} | local_logs if plan.kind == "logs" else servers
            if plan.source not in allowed:
                raise ValueError("Monitoring collection requires a supported explicitly configured source.")
            key = (plan.kind, plan.source)
            if key in selections:
                raise ValueError("Configure one monitoring selection per kind and source.")
            selections.add(key)
        return self

    @model_validator(mode="after")
    def validate_host_metric_configuration(self) -> "Settings":
        sources = {source.key for source in self.host_metric_sources}
        grants = {(grant.portal_url, grant.username, grant.source) for grant in self.host_metric_read_grants}
        if len(sources) != len(self.host_metric_sources) or len(grants) != len(self.host_metric_read_grants):
            raise ValueError("Host source references and exact read grants must be unique.")
        if any(grant.source not in sources for grant in self.host_metric_read_grants):
            raise ValueError("Host metric read grants require an explicitly configured source reference.")
        return self

    @model_validator(mode="after")
    def validate_database_metric_configuration(self) -> "Settings":
        sources = {source.key: source for source in self.database_metric_sources}
        if len(sources) != len(self.database_metric_sources):
            raise ValueError("Database metric source references must be unique.")
        for source in self.database_metric_sources:
            if source.connection is not None and source.connection.engine != source.engine:
                raise ValueError("Database metric source and connection engines must match.")
        grants = {
            (grant.portal_url, grant.username, grant.source) for grant in self.database_metric_read_grants
        }
        if len(grants) != len(self.database_metric_read_grants):
            raise ValueError("Database metric read grants must be unique.")
        if any(grant.source not in sources for grant in self.database_metric_read_grants):
            raise ValueError("Database metric read grants require an explicitly configured source reference.")
        return self

    @model_validator(mode="after")
    def validate_collector_identity(self) -> "Settings":
        configured = (
            bool(self.collector_username),
            self.collector_token is not None,
            self.collector_token_expires_at is not None,
        )
        if any(configured) and not all(configured):
            raise ValueError(
                "Collector identity requires username, token and timezone-aware expiry together."
            )
        if self.collector_token_expires_at is not None and self.collector_token_expires_at.tzinfo is None:
            raise ValueError("Collector expiry requires a timezone.")
        if self.collector_token is not None:
            token_value = self.collector_token.get_secret_value()
            if not 1 <= len(token_value) <= 4096 or any(not 33 <= ord(char) <= 126 for char in token_value):
                raise ValueError("Collector token has an invalid format.")
        return self

    @field_validator("inventory_targets")
    @classmethod
    def validate_inventory_targets(cls, value: list[InventoryTarget]) -> list[InventoryTarget]:
        TargetRegistry(value)
        return value

    @field_validator("portal_token", "database_url", "collector_token", mode="before")
    @classmethod
    def empty_secret_is_unconfigured(cls, value):
        return None if value == "" else value

    @field_validator("portal_token")
    @classmethod
    def validate_portal_token(cls, value: SecretStr | None) -> SecretStr | None:
        # Same shape check as the collector token: a stale or malformed CLI token
        # used to surface only at first CLI use, failing closed but confusingly.
        # There is no expiry metadata for this token, so rotation stays manual;
        # this validator only rejects values that can never be a Portal token.
        if value is not None:
            token_value = value.get_secret_value()
            if not 1 <= len(token_value) <= 4096 or any(not 33 <= ord(char) <= 126 for char in token_value):
                raise ValueError("Portal token has an invalid format.")
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        from app.storage.location import DatabaseLocation

        if value is not None:
            DatabaseLocation.parse(value.get_secret_value())
        return value

    def database_location(self):
        from app.storage.location import DatabaseLocation

        if self.database_url is None:
            return DatabaseLocation.sqlite_file(LOCAL_DATABASE)
        return DatabaseLocation.parse(self.database_url.get_secret_value())

    @field_validator("console_origin")
    @classmethod
    def validate_console_origin(cls, value: str) -> str:
        try:
            parsed = urlsplit(value)
            port = parsed.port
        except ValueError:
            raise ValueError("Console origin must be a loopback HTTP(S) origin.") from None
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or not is_loopback_host(parsed.hostname)
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Console origin must be a loopback HTTP(S) origin without a path or credentials."
            )
        host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
        default_port = {"http": 80, "https": 443}[parsed.scheme]
        return f"{parsed.scheme}://{host}{f':{port}' if port and port != default_port else ''}"

    @field_validator("public_origin")
    @classmethod
    def validate_public_origin(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return ""
        try:
            parsed = urlsplit(value)
            port = parsed.port
        except ValueError:
            raise ValueError(
                "Public origin must be an https origin such as https://console.example.com."
            ) from None
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Public origin must be an https origin without a path or credentials, "
                "such as https://console.example.com."
            )
        host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
        return f"https://{host}{f':{port}' if port and port != 443 else ''}"

    @field_validator("portal_url")
    @classmethod
    def validate_portal_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Portal URL must be an HTTPS base URL without credentials or query parameters.")
        return value.rstrip("/")
