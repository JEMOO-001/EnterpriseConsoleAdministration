from datetime import datetime
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.inventory.registry import InventoryTarget, TargetRegistry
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
    # A separate backend-only identity for unattended inventory. Never copied from a browser session.
    collector_username: str = Field(default="", max_length=128)
    collector_token: SecretStr | None = None
    collector_token_expires_at: datetime | None = None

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
