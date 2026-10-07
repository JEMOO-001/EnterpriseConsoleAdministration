from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    portal_token: SecretStr | None = None

    @field_validator("portal_token", mode="before")
    @classmethod
    def empty_token_is_unconfigured(cls, value):
        return None if value == "" else value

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
