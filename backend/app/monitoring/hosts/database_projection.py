"""Project only known integer aggregates and aware timestamps from a bounded scalar row."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal

from app.monitoring.hosts.database_models import (
    MAX_COUNTER,
    DatabaseEngine,
    DatabaseMetric,
    DatabaseMetricResult,
)

POSTGRES_METRICS = {
    "sessions_total": ("sessions", "gauge"),
    "sessions_active": ("sessions", "gauge"),
    "sessions_idle": ("sessions", "gauge"),
    "sessions_idle_in_transaction": ("sessions", "gauge"),
    "sessions_idle_in_transaction_aborted": ("sessions", "gauge"),
    "sessions_fastpath": ("sessions", "gauge"),
    "sessions_disabled": ("sessions", "gauge"),
    "sessions_unknown": ("sessions", "gauge"),
    "sessions_blocked": ("sessions", "gauge"),
    "active_queries_over_30_seconds": ("sessions", "gauge"),
    "transactions_committed": ("transactions", "counter"),
    "transactions_rolled_back": ("transactions", "counter"),
    "deadlocks": ("events", "counter"),
    "cache_blocks_hit": ("blocks", "counter"),
    "disk_blocks_read": ("blocks", "counter"),
    "database_size_bytes": ("bytes", "gauge"),
}
SQLSERVER_METRICS = {
    "sessions_total": ("sessions", "gauge"),
    "sessions_active": ("sessions", "gauge"),
    "sessions_idle": ("sessions", "gauge"),
    "sessions_dormant": ("sessions", "gauge"),
    "sessions_preconnect": ("sessions", "gauge"),
    "sessions_unknown": ("sessions", "gauge"),
    "sessions_blocked": ("sessions", "gauge"),
    "active_requests_over_30_seconds": ("requests", "gauge"),
    "database_allocated_bytes": ("bytes", "gauge"),
}
ORACLE_METRICS = {
    "sessions_total": ("sessions", "gauge"),
    "sessions_active": ("sessions", "gauge"),
    "sessions_inactive": ("sessions", "gauge"),
    "sessions_killed": ("sessions", "gauge"),
    "sessions_cached": ("sessions", "gauge"),
    "sessions_sniped": ("sessions", "gauge"),
    "sessions_unknown": ("sessions", "gauge"),
    "sessions_blocked": ("sessions", "gauge"),
    "sessions_blocking_unknown": ("sessions", "gauge"),
    "active_queries_over_30_seconds": ("sessions", "gauge"),
}
METRICS = {"postgresql": POSTGRES_METRICS, "sqlserver": SQLSERVER_METRICS, "oracle": ORACLE_METRICS}


class InvalidDatabaseResponse(Exception):
    """A fixed query did not return its bounded scalar contract."""


def scalar_row(rows: Sequence[Mapping[str, object]]) -> Mapping[str, object]:
    if not isinstance(rows, Sequence) or len(rows) != 1 or not isinstance(rows[0], Mapping):
        raise InvalidDatabaseResponse()
    # A rogue or incompatible driver must not retain large unsolicited row/column payloads.
    if len(rows[0]) > 24:
        raise InvalidDatabaseResponse()
    return rows[0]


def integer(value: object) -> int | None:
    # No strings, float coercion, NaN, infinity or enormous integer conversion.
    if type(value) is int:
        return value if 0 <= value <= MAX_COUNTER else None
    if isinstance(value, Decimal) and value.is_finite() and 0 <= value <= MAX_COUNTER:
        return int(value) if value == value.to_integral_value() else None
    return None


def timestamp(value: object) -> datetime | None:
    if isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None:
        return value.astimezone(UTC)
    return None


def project_metrics(result: DatabaseMetricResult, engine: DatabaseEngine, rows) -> None:
    row = scalar_row(rows)
    result.sampled_at = timestamp(row.get("sampled_at"))
    result.stats_reset_at = timestamp(row.get("stats_reset_at")) if engine == "postgresql" else None
    for name, (unit, kind) in METRICS[engine].items():
        native = row.get(name)
        value = integer(native)
        result.metrics.append(
            DatabaseMetric(
                name=name,
                value=value,
                unit=unit,
                kind=kind,
                missing=("not_reported" if native is None else "invalid_value") if value is None else None,
            )
        )
    # Native session partitions describe one aggregate view and must sum to its total.
    states = {
        "postgresql": (
            "active",
            "idle",
            "idle_in_transaction",
            "idle_in_transaction_aborted",
            "fastpath",
            "disabled",
            "unknown",
        ),
        "sqlserver": ("active", "idle", "dormant", "preconnect", "unknown"),
        "oracle": ("active", "inactive", "killed", "cached", "sniped", "unknown"),
    }[engine]
    by_name = {metric.name: metric for metric in result.metrics}
    total = by_name["sessions_total"].value
    parts = [by_name[f"sessions_{state}"].value for state in states]
    if total is not None and all(part is not None for part in parts) and sum(parts) != total:
        raise InvalidDatabaseResponse()
    if total is not None and engine != "sqlserver" and by_name["sessions_blocked"].value is not None:
        if by_name["sessions_blocked"].value > total:
            raise InvalidDatabaseResponse()
    valid = all(metric.value is not None for metric in result.metrics) and result.sampled_at is not None
    if engine == "postgresql" and row.get("stats_reset_at") is not None and result.stats_reset_at is None:
        valid = False
    result.complete = valid
    result.availability = "available" if valid else "partial"
    result.failure = None if valid else "INVALID_RESPONSE"
    result.message = (
        "Database aggregate metrics were observed." if valid else "Some database aggregates were unavailable."
    )
