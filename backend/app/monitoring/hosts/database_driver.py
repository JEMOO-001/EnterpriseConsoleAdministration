"""Database driver boundaries with new short reads and a fixed query allowlist."""

import asyncio
import ssl
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import AsyncContextManager, Protocol

import asyncpg

from app.monitoring.hosts.database_models import (
    DatabaseConnectionSettings,
    DatabaseEngine,
    DatabaseMetricResult,
    Failure,
)
from app.monitoring.hosts.database_projection import (
    InvalidDatabaseResponse,
    integer,
    project_metrics,
    scalar_row,
)
from app.monitoring.hosts.database_queries import POSTGRES_SETUP_SQL, QUERY_SQL, DatabaseQuery


class DatabaseSetupRequired(Exception):
    def __init__(self, failure: Failure):
        self.failure = failure
        super().__init__("Database metric source requires setup.")


class DatabaseAdapter(Protocol):
    async def read(self, settings: DatabaseConnectionSettings, result: DatabaseMetricResult) -> None: ...


class PostgresConnection(Protocol):
    def transaction(self, *, readonly: bool) -> AsyncContextManager: ...
    async def execute(self, query: str, *, timeout: float) -> object: ...
    async def fetch(self, query: str, *, timeout: float) -> Sequence[Mapping[str, object]]: ...
    async def close(self, *, timeout: float) -> None: ...
    def terminate(self) -> None: ...


PostgresConnector = Callable[..., Awaitable[PostgresConnection]]


class PostgresMetricAdapter:
    """Use existing asyncpg, verified TLS, a fresh connection and one read-only transaction.

    The seam replaces only the driver connection, so tests exercise real query selection,
    transaction setup, capability checks, projection, deadlines and connection cleanup.
    """

    CONNECT_SECONDS = 3.0
    QUERY_SECONDS = 3.0
    CLOSE_SECONDS = 1.0

    def __init__(self, connector: PostgresConnector = asyncpg.connect):
        self._connector = connector

    async def read(self, settings: DatabaseConnectionSettings, result: DatabaseMetricResult) -> None:
        if settings.engine != "postgresql":
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        connection = await self._connector(
            host=settings.host,
            port=settings.port,
            database=settings.database,
            user=settings.username,
            password=settings.password.get_secret_value(),
            ssl=ssl.create_default_context(),
            timeout=self.CONNECT_SECONDS,
            command_timeout=self.QUERY_SECONDS,
            server_settings={"application_name": "enterprise-console-database-metrics"},
        )
        try:
            async with connection.transaction(readonly=True):
                for sql in POSTGRES_SETUP_SQL:
                    await connection.execute(sql, timeout=self.QUERY_SECONDS)
                preflight = scalar_row(
                    await connection.fetch(
                        QUERY_SQL[DatabaseQuery.POSTGRES_PREFLIGHT],
                        timeout=self.QUERY_SECONDS,
                    )
                )
                self._capabilities(preflight)
                rows = await connection.fetch(
                    QUERY_SQL[DatabaseQuery.POSTGRES_METRICS],
                    timeout=self.QUERY_SECONDS,
                )
                project_metrics(result, "postgresql", rows)
        finally:
            # No background query/retry or unbounded close survives a cancelled inspection.
            try:
                async with asyncio.timeout(self.CLOSE_SECONDS):
                    await connection.close(timeout=self.CLOSE_SECONDS)
            except BaseException:
                connection.terminate()
                raise

    @staticmethod
    def _capabilities(row: Mapping[str, object]) -> None:
        version = integer(row.get("version"))
        if version is None:
            raise InvalidDatabaseResponse()
        if not 140000 <= version < 190000:
            raise DatabaseSetupRequired("UNSUPPORTED_VERSION")
        for key in ("can_read_all", "track_activities", "track_counts"):
            if type(row.get(key)) is not bool:
                raise InvalidDatabaseResponse()
        if not row["can_read_all"]:
            raise DatabaseSetupRequired("PRIVILEGES_REQUIRED")
        if not row["track_activities"] or not row["track_counts"]:
            raise DatabaseSetupRequired("STATISTICS_DISABLED")


class NativeMetricConnection(Protocol):
    """Optional driver must enforce the given engine's query IDs, two-row fetch ceiling,
    timeout/cancellation, verified TLS and a fresh transaction rolled back on exit.

    Oracle starts with SET TRANSACTION READ ONLY. SQL Server has no equivalent syntax:
    its account must have only necessary SELECT/VIEW permissions and the driver must
    permit these fixed SELECTs only. ApplicationIntent=ReadOnly is routing, not permission.
    No native implementation or driver installation is claimed by this protocol.
    """

    async def fetch(
        self, query: DatabaseQuery, *, max_rows: int, timeout: float
    ) -> Sequence[Mapping[str, object]]: ...


NativeConnectionFactory = Callable[[DatabaseConnectionSettings], AsyncContextManager[NativeMetricConnection]]


class NativeMetricAdapter:
    """Documented SQL Server/Oracle aggregate plans behind an injected optional driver.

    Default is visibly unconfigured. Supplying a generic arbitrary-SQL connector is not
    supported; the driver must accept only DatabaseQuery IDs applicable to its engine.
    """

    def __init__(self, engine: DatabaseEngine, connection_factory: NativeConnectionFactory | None = None):
        if engine not in ("sqlserver", "oracle"):
            raise ValueError("A supported native database engine is required.")
        self._engine, self._factory = engine, connection_factory

    async def read(self, settings: DatabaseConnectionSettings, result: DatabaseMetricResult) -> None:
        if settings.engine != self._engine:
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        # Scope belongs to the query plan, including partial evidence retained when exit fails.
        if self._engine == "oracle":
            result.scope = "instance_current_container"
            result.interpretation.append(
                "Oracle sessions cover this instance and current container, not all RAC instances or containers."
            )
        else:
            result.interpretation.append(
                "SQL Server session status and request counts are separate views; positive blocker IDs count identified session blockers only."
            )
            result.interpretation.append(
                "Allocated SQL Server ROWS/LOG file bytes are not used space, free disk space or a database growth rate."
            )
        result.interpretation.append(
            "This native plan does not substitute PostgreSQL counters or size for unavailable native metrics."
        )
        if self._factory is None:
            raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
        preflight_query, metrics_query = {
            "sqlserver": (DatabaseQuery.SQLSERVER_PREFLIGHT, DatabaseQuery.SQLSERVER_METRICS),
            "oracle": (DatabaseQuery.ORACLE_PREFLIGHT, DatabaseQuery.ORACLE_METRICS),
        }[self._engine]
        async with self._factory(settings) as connection:
            row = scalar_row(await connection.fetch(preflight_query, max_rows=2, timeout=3.0))
            version = integer(row.get("version"))
            if version is None:
                raise InvalidDatabaseResponse()
            supported = version in ((15, 16, 17) if self._engine == "sqlserver" else (19,))
            if not supported:
                raise DatabaseSetupRequired("UNSUPPORTED_VERSION")
            if self._engine == "sqlserver":
                capability = integer(row.get("can_read_all"))
                if capability not in (0, 1):
                    raise InvalidDatabaseResponse()
                if not capability:
                    raise DatabaseSetupRequired("PRIVILEGES_REQUIRED")
            rows = await connection.fetch(metrics_query, max_rows=2, timeout=3.0)
            project_metrics(result, self._engine, rows)
