"""Safe database metric output and backend-only connection configuration."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.core.config_models import ConfiguredDatabaseReadGrant as ConfiguredDatabaseReadGrant
from app.core.config_models import ConfiguredDatabaseSource as ConfiguredDatabaseSource
from app.core.config_models import DatabaseConnectionSettings as DatabaseConnectionSettings
from app.core.config_models import DatabaseEngine as DatabaseEngine
from app.core.config_models import DatabaseSourceRef as DatabaseSourceRef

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


@dataclass(frozen=True)
class DatabaseActor:
    # Construct from the verified session and canonical configured Portal, never request fields.
    portal: str
    username: str


@dataclass(frozen=True)
class DatabaseReadGrant:
    actor: DatabaseActor
    source_ref: str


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
