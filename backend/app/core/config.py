from datetime import datetime
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.collector_models import CollectionPlan
from app.monitoring.database_models import ConfiguredDatabaseReadGrant, ConfiguredDatabaseSource
from app.monitoring.host_models import ConfiguredHostReadGrant, ConfiguredHostSource
from app.monitoring.log_debug_models import ConfiguredLogDebugGrant
from app.monitoring.log_source_identity import iis_source_selector
from app.monitoring.metric_collector_models import MetricCollectionPlan
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry
from app.storage.location import DatabaseLocation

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


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CONSOLE_",
        env_file=ROOT / ".env",
        extra="ignore",
        # Validation errors must never repeat a configured value such as a database password.
        hide_input_in_errors=True,
    )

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
    # Operation records. Unset means the local SQLite development file in .runtime; production
    # uses postgresql+asyncpg. The URL is a secret and is never logged or returned.
    database_url: SecretStr | None = None
    # False requires the schema to be migrated beforehand (least-privilege database accounts).
    database_migrate_on_start: bool = True
    # Background execution of queued jobs and enabled schedules in this process.
    worker_enabled: bool = True
    trace_retention_days: int = Field(default=30, ge=1, le=365)
    # JSON environment list, set by backend operators only. Discovery cannot modify it.
    inventory_targets: list[InventoryTarget] = Field(default_factory=list, max_length=50)
    service_probes: list[ConfiguredServiceProbe] = Field(
        default_factory=list, max_length=16, repr=False, exclude=True
    )
    # Future governed FINE/15-minute logging only; this does not enable a native write endpoint.
    # Empty grants and the disabled default refuse all operators, independently of Portal roles.
    log_debug_enabled: bool = False
    log_debug_grants: list[ConfiguredLogDebugGrant] = Field(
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
    def validate_log_debug_grants(self) -> "Settings":
        from app.inventory.targets import TrustedTarget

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
    def validate_service_probes(self) -> "Settings":
        ServiceProbeRegistry(self.service_probes, TargetRegistry(self.inventory_targets))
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

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            DatabaseLocation.parse(value.get_secret_value())
        return value

    def database_location(self) -> DatabaseLocation:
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
