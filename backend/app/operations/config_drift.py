"""Configuration drift: compare current Settings against the last recorded snapshot.

Only key names are ever reported, never values. The fingerprint hashes each safe setting
separately, so a changed key is named without revealing what it changed from or to. Secrets
(portal token, database URL, collector token) never enter the fingerprint at all; only
whether one is configured. List settings contribute only their length, so grant contents
and target details stay out of storage. Snapshots are recorded by a signed-in operator and
are visible only to that operator.
"""

import hashlib
import json

from app.core.clock import Clock
from app.core.config import Settings
from app.operations.config_drift_store import ConfigSnapshotRepository
from app.operations.models import ConfigDriftReport, ConfigSnapshot
from app.operations.records import Actor
from app.storage.database import Database

# Non-secret scalars: safe to hash, never stored or shown as values.
SAFE_SCALARS = (
    "portal_url",
    "expected_arcgis_version",
    "target_os",
    "probe_timeout_seconds",
    "health_cache_seconds",
    "slow_threshold_ms",
    "console_origin",
    "worker_enabled",
    "trace_retention_days",
    "database_migrate_on_start",
    "log_debug_enabled",
    "log_debug_recovery_worker_enabled",
    "data_validation_enabled",
    "group_sharing_enabled",
    "group_sharing_read_only",
)

# List settings: only the number of entries is fingerprinted.
COUNTED_LISTS = (
    "inventory_targets",
    "service_probes",
    "usage_resource_associations",
    "log_debug_grants",
    "data_validation_grants",
    "data_validation_machines",
    "group_sharing_grants",
    "monitoring_collection_plans",
    "metric_collection_plans",
    "database_metric_sources",
    "database_metric_read_grants",
    "host_metric_sources",
    "host_metric_read_grants",
)


def fingerprint(settings: Settings) -> dict[str, str]:
    """One SHA-256 digest per configuration key; no value or secret is kept."""
    values: dict[str, object] = {name: getattr(settings, name) for name in SAFE_SCALARS}
    values["ca_bundle_configured"] = bool(settings.ca_bundle)
    values["portal_token_configured"] = settings.portal_token is not None
    values["database_url_configured"] = settings.database_url is not None
    values["collector_identity_configured"] = (
        bool(settings.collector_username)
        and settings.collector_token is not None
        and settings.collector_token_expires_at is not None
    )
    values["log_debug_recovery_configured"] = settings.log_debug_recovery is not None
    values.update({f"{name}_count": len(getattr(settings, name)) for name in COUNTED_LISTS})
    return {
        key: hashlib.sha256(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        for key, value in sorted(values.items())
    }


class ConfigDriftService:
    """Record hash-only configuration snapshots and compare the current Settings to the latest."""

    def __init__(
        self,
        database: Database,
        repository: ConfigSnapshotRepository,
        settings: Settings,
        clock: Clock,
    ):
        self._database = database
        self._repository = repository
        self._settings = settings
        self._clock = clock

    async def record(self, actor: Actor) -> ConfigSnapshot:
        now = self._clock.now()
        async with self._database.transaction() as session:
            record = await self._repository.record(session, actor, now, fingerprint(self._settings))
        return ConfigSnapshot(
            id=record.id,
            actor=actor.username,
            created_at=record.created_at,
            key_count=len(record.fingerprint),
        )

    async def report(self, actor: Actor) -> ConfigDriftReport:
        now = self._clock.now()
        current = fingerprint(self._settings)
        async with self._database.transaction() as session:
            latest = await self._repository.latest(session, actor)
        scope = (
            f"Configuration snapshots of signed-in Portal user {actor.username} on {actor.portal}, "
            f"visible only to that user. {self._database.describe()}"
        )
        if latest is None:
            return ConfigDriftReport(
                checked_at=now,
                status="no_snapshot",
                snapshot_id=None,
                snapshot_at=None,
                changed_keys=[],
                added_keys=[],
                removed_keys=[],
                key_count=len(current),
                scope=scope,
            )
        stored = latest.fingerprint
        changed = sorted(key for key in current.keys() & stored.keys() if current[key] != stored[key])
        added = sorted(current.keys() - stored.keys())
        removed = sorted(stored.keys() - current.keys())
        return ConfigDriftReport(
            checked_at=now,
            status="changed" if changed or added or removed else "unchanged",
            snapshot_id=latest.id,
            snapshot_at=latest.created_at,
            changed_keys=changed,
            added_keys=added,
            removed_keys=removed,
            key_count=len(current),
            scope=scope,
        )
