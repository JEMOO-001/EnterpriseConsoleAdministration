"""Backend source/grant composition, with a private actor-filtered catalog."""

import asyncio
from collections.abc import Callable, Mapping

from app.core.config import Settings
from app.inventory.targets import TrustedTarget
from app.monitoring.hosts.database_driver import DatabaseAdapter
from app.monitoring.hosts.database_models import (
    DatabaseActor,
    DatabaseConnectionSettings,
    DatabaseEngine,
    DatabaseMetricResult,
    DatabaseReadGrant,
    DatabaseSource,
    DatabaseSourceCatalog,
)
from app.monitoring.hosts.database_service import DatabaseMetricService, ExactDatabaseReadPolicy
from app.monitoring.hosts.oracle_tls import valid_server_dn
from app.monitoring.hosts.oracle_transport import valid_oracle_identifiers
from app.monitoring.hosts.sqlserver_options import valid_sqlserver_settings
from app.monitoring.native_adapters import installed_metric_adapters


class DatabaseMetricRuntime:
    def __init__(
        self,
        settings: Settings,
        *,
        adapters: Mapping[DatabaseEngine, DatabaseAdapter] | None = None,
        gate: asyncio.Semaphore | None = None,
    ):
        self._sources = {source.key: source for source in settings.database_metric_sources}
        self._policy = ExactDatabaseReadPolicy(
            DatabaseReadGrant(DatabaseActor(grant.portal_url, grant.username), grant.source)
            for grant in settings.database_metric_read_grants
        )
        adapters = installed_metric_adapters() if adapters is None else adapters
        self._native_transports = frozenset(adapters)
        self._service = DatabaseMetricService(self._policy, self.configuration, adapters, gate)

    @staticmethod
    def actor(portal: str, username: str) -> DatabaseActor:
        return DatabaseActor(TrustedTarget(portal).base_url, username)

    def configuration(self, source_ref: str) -> DatabaseConnectionSettings | None:
        # Only the authorized service path calls this credential-bearing lookup.
        source = self._sources.get(source_ref)
        return source.connection if source is not None else None

    def catalog(self, actor: DatabaseActor, *, confirm: Callable[[], None]) -> DatabaseSourceCatalog:
        confirm()
        visible = []
        for key, source in self._sources.items():
            if not self._policy.allows(actor, key):
                continue
            failure = None
            if source.connection is None:
                failure = "NOT_CONFIGURED"
            elif source.engine != "postgresql" and source.engine not in self._native_transports:
                failure = "DRIVER_NOT_CONFIGURED"
            elif source.engine == "oracle" and not valid_oracle_identifiers(
                source.connection.username, source.connection.database
            ):
                failure = "NOT_CONFIGURED"
            elif source.engine == "oracle" and not valid_server_dn(source.connection.oracle_server_cert_dn):
                failure = "DRIVER_NOT_CONFIGURED"
            elif source.engine == "sqlserver" and not valid_sqlserver_settings(source.connection):
                failure = "NOT_CONFIGURED"
            visible.append(
                DatabaseSource(
                    key=key,
                    engine=source.engine,
                    availability="setup_required" if failure else "configured",
                    failure=failure,
                )
            )
        confirm()
        return DatabaseSourceCatalog(
            sources=visible,
            message="Database sources are visible only through explicit backend read grants."
            if visible
            else "No database metric sources are available to this account; backend sources and explicit read grants are required.",
        )

    async def read(
        self,
        source_ref: str,
        actor: DatabaseActor,
        *,
        confirm: Callable[[], None],
    ) -> DatabaseMetricResult:
        return await self._service.read(source_ref, actor, confirm=confirm)
