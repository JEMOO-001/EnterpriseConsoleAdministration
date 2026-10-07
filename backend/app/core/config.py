from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
        env_file=Path(__file__).resolve().parents[3] / ".env",
        extra="ignore",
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

    @field_validator("portal_token", mode="before")
    @classmethod
    def empty_token_is_unconfigured(cls, value):
        return None if value == "" else value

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
