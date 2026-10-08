"""Private backend agent configuration and fixed-scope telemetry responses."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.agent.models import AgentTelemetry
from app.inventory.targets import TrustedTarget

HostSourceRef = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
HostFailure = Literal[
    "NOT_CONFIGURED",
    "TLS_NOT_CONFIGURED",
    "AGENT_AUTH_FAILED",
    "AGENT_HTTP_FAILED",
    "TIMEOUT",
    "CONNECTION_FAILED",
    "INVALID_RESPONSE",
    "RESPONSE_TOO_LARGE",
    "SOURCES_DISABLED",
]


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


@dataclass(frozen=True)
class HostActor:
    portal: str
    username: str


class HostSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    key: HostSourceRef
    kind: Literal["windows_iis_agent"] = "windows_iis_agent"
    availability: Literal["configured", "setup_required"]
    failure: Literal["NOT_CONFIGURED", "TLS_NOT_CONFIGURED"] | None = None


class HostSourceCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    sources: tuple[HostSource, ...] = Field(default=(), max_length=16)
    message: Literal["Host sources require explicit backend read grants for the verified Portal account."] = (
        "Host sources require explicit backend read grants for the verified Portal account."
    )


class HostMetricRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source: HostSourceRef


class HostCatalogRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class HostMetricResult(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source_ref: HostSourceRef
    checked_at: AwareDatetime
    sampled_at: datetime | None = None
    availability: Literal["available", "partial", "setup_required", "unavailable"] = "unavailable"
    complete: bool = False
    failure: HostFailure | None = None
    message: str = "Host telemetry has not been observed."
    provenance: Literal["configured_authenticated_read_only_agent"] = (
        "configured_authenticated_read_only_agent"
    )
    scope: Literal["local_windows_metrics_and_explicit_iis_files"] = (
        "local_windows_metrics_and_explicit_iis_files"
    )
    telemetry: AgentTelemetry | None = None
    interpretation: tuple[
        Literal[
            "Evidence covers only the configured agent and its explicitly configured sources.",
            "Source completeness does not establish host health, a diagnosis or a historical coverage window.",
            "Missing CPU, memory, disk and IIS values remain unknown; no rates or health thresholds are inferred.",
        ],
        ...,
    ] = (
        "Evidence covers only the configured agent and its explicitly configured sources.",
        "Source completeness does not establish host health, a diagnosis or a historical coverage window.",
        "Missing CPU, memory, disk and IIS values remain unknown; no rates or health thresholds are inferred.",
    )
