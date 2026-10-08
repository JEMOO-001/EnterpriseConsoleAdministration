"""Safe database metric output and backend-only connection configuration."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, computed_field, field_validator

from app.inventory.targets import TrustedTarget

DatabaseEngine = Literal["postgresql", "sqlserver", "oracle"]
DatabaseSourceRef = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
MetricName = Literal[
    "sessions_total",
    "sessions_active",
    "sessions_idle",
    "sessions_idle_in_transaction",
    "sessions_idle_in_transaction_aborted",
    "sessions_fastpath",
    "sessions_disabled",
    "sessions_unknown",
    "sessions_blocked",
    "active_queries_over_30_seconds",
    "transactions_committed",
    "transactions_rolled_back",
    "deadlocks",
    "cache_blocks_hit",
    "disk_blocks_read",
    "database_size_bytes",
    "sessions_dormant",
    "sessions_preconnect",
    "active_requests_over_30_seconds",
    "database_allocated_bytes",
    "sessions_inactive",
    "sessions_killed",
    "sessions_cached",
    "sessions_sniped",
    "sessions_blocking_unknown",
]
Failure = Literal[
    "NOT_CONFIGURED",
    "DRIVER_NOT_CONFIGURED",
    "UNSUPPORTED_VERSION",
    "PRIVILEGES_REQUIRED",
    "STATISTICS_DISABLED",
    "TIMEOUT",
    "CONNECTION_FAILED",
    "INVALID_RESPONSE",
]
MAX_COUNTER = 2**63 - 1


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


@dataclass(frozen=True)
class DatabaseActor:
    # Construct from the verified session and canonical configured Portal, never request fields.
    portal: str
    username: str


@dataclass(frozen=True)
class DatabaseReadGrant:
    actor: DatabaseActor
    source_ref: str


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


class DatabaseSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    key: DatabaseSourceRef
    engine: DatabaseEngine
    availability: Literal["configured", "setup_required"]
    failure: Literal["NOT_CONFIGURED", "DRIVER_NOT_CONFIGURED"] | None = None


class DatabaseSourceCatalog(BaseModel):
    sources: list[DatabaseSource] = Field(default_factory=list, max_length=16)
    message: str


class DatabaseMetricRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source: DatabaseSourceRef


class DatabaseCatalogRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class DatabaseMetric(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    name: MetricName
    value: int | None = Field(default=None, ge=0, le=MAX_COUNTER, strict=True)
    unit: Literal["sessions", "requests", "transactions", "events", "blocks", "bytes"]
    kind: Literal["gauge", "counter"]
    missing: Literal["not_reported", "invalid_value"] | None = None

    @computed_field
    @property
    def exact_value(self) -> str | None:
        # Browser JSON numbers cannot retain every signed-64-bit counter; this is lossless text.
        return str(self.value) if self.value is not None else None


class DatabaseMetricResult(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source_ref: DatabaseSourceRef
    engine: DatabaseEngine | None = None
    checked_at: datetime
    sampled_at: datetime | None = None
    stats_reset_at: datetime | None = None
    scope: Literal["connected_database", "instance_current_container"] = "connected_database"
    availability: Literal["available", "partial", "setup_required", "unavailable"] = "unavailable"
    complete: bool = False
    failure: Failure | None = None
    message: str = "Database metrics have not been observed."
    metrics: list[DatabaseMetric] = Field(default_factory=list, max_length=32)
    interpretation: list[str] = Field(
        default_factory=lambda: [
            "Metrics are bounded aggregate observations; they do not establish database health or a cause.",
            "Session and blocking counts exclude the reader's own connection. No query text or identities are returned.",
            "Counters retain source totals and reset information; no rate, growth, cache-hit ratio or threshold health is inferred.",
            "Missing values are unknown, never zero. Source statistics can lag activity and may reset.",
        ]
    )
