"""Visibly synthetic UI database sources through the real PostgreSQL metric adapter.

Only the external connector is replaced. There is no DNS, socket, database server,
credential lookup or arbitrary SQL; fixed plans and production projection remain active.
"""

import ssl
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.monitoring.hosts.database_driver import PostgresMetricAdapter
from app.monitoring.hosts.database_models import MAX_COUNTER
from app.monitoring.hosts.database_queries import POSTGRES_SETUP_SQL, QUERY_SQL, DatabaseQuery
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime

COMPLETE = "synthetic-db-complete"
MISSING = "synthetic-db-missing"
RESET = "synthetic-db-reset"
SOURCE_KEYS = (COMPLETE, MISSING, RESET)
SYNTHETIC_PASSWORD = "synthetic-database-only-credential"


def _metric_row(scenario: str) -> dict:
    now = datetime.now(UTC)
    row = {
        "sessions_total": 12,
        "sessions_active": 3,
        "sessions_idle": 6,
        "sessions_idle_in_transaction": 1,
        "sessions_idle_in_transaction_aborted": 1,
        "sessions_fastpath": 1,
        "sessions_disabled": 0,
        "sessions_unknown": 0,
        "sessions_blocked": 2,
        "active_queries_over_30_seconds": 1,
        "transactions_committed": MAX_COUNTER,
        "transactions_rolled_back": 4,
        "deadlocks": 1,
        "cache_blocks_hit": 1024567890,
        "disk_blocks_read": 4096,
        "database_size_bytes": 53687091200,
        "stats_reset_at": now - timedelta(days=2),
        "sampled_at": now,
    }
    if scenario == MISSING:
        row.update(transactions_committed=None, disk_blocks_read=None, stats_reset_at=None)
    elif scenario == RESET:
        row.update(
            transactions_committed=5,
            transactions_rolled_back=0,
            deadlocks=0,
            cache_blocks_hit=38,
            disk_blocks_read=2,
            stats_reset_at=now - timedelta(seconds=5),
        )
    return row


class SyntheticPostgresConnection:
    def __init__(self, scenario: str):
        self.scenario = scenario
        self.commands: list[str] = []
        self.closed = False
        self.readonly = False

    @asynccontextmanager
    async def transaction(self, *, readonly):
        if readonly is not True:
            raise AssertionError("Synthetic metrics require the actual read-only transaction contract.")
        self.readonly = True
        yield

    async def execute(self, query: str, *, timeout: float):
        if query not in POSTGRES_SETUP_SQL or timeout != 3.0:
            raise AssertionError("Synthetic metrics only accept the production transaction setup.")
        self.commands.append(query)

    async def fetch(self, query: str, *, timeout: float):
        if not self.readonly or self.commands != list(POSTGRES_SETUP_SQL) or timeout != 3.0:
            raise AssertionError("Synthetic metrics require the production bounded setup first.")
        if query == QUERY_SQL[DatabaseQuery.POSTGRES_PREFLIGHT]:
            return [{"version": 170011, "can_read_all": True, "track_activities": True, "track_counts": True}]
        if query == QUERY_SQL[DatabaseQuery.POSTGRES_METRICS]:
            return [_metric_row(self.scenario)]
        raise AssertionError("Synthetic metrics only accept fixed production queries.")

    async def close(self, *, timeout):
        if timeout != 1.0:
            raise AssertionError("Synthetic metrics require bounded connection cleanup.")
        self.closed = True

    def terminate(self):
        self.closed = True


class SyntheticPostgresConnector:
    def __init__(self):
        self.connections: list[SyntheticPostgresConnection] = []

    async def connect(self, **options):
        if (
            options.get("host") != "synthetic.invalid"
            or options.get("database") not in SOURCE_KEYS
            or options.get("user") != "synthetic-database-reader"
            or options.get("password") != SYNTHETIC_PASSWORD
            or options.get("timeout") != 3.0
            or options.get("command_timeout") != 3.0
            or not isinstance(options.get("ssl"), ssl.SSLContext)
            or options["ssl"].verify_mode != ssl.CERT_REQUIRED
            or not options["ssl"].check_hostname
            or "dsn" in options
        ):
            raise AssertionError(
                "Synthetic database connection must use explicit fixture-only configuration."
            )
        connection = SyntheticPostgresConnection(options["database"])
        self.connections.append(connection)
        return connection


class DatabaseMetricsFixture:
    """Owner sees all synthetic sources; reader has only the explicitly granted missing case."""

    def __init__(self, portal_url: str, console_origin: str):
        sources = [
            {
                "key": key,
                "engine": "postgresql",
                "connection": {
                    "engine": "postgresql",
                    "host": "synthetic.invalid",
                    "port": 5432,
                    "database": key,
                    "username": "synthetic-database-reader",
                    "password": SYNTHETIC_PASSWORD,
                },
            }
            for key in SOURCE_KEYS
        ]
        grants = [
            {"source": key, "portal_url": portal_url, "username": "fixture-owner"} for key in SOURCE_KEYS
        ] + [{"source": MISSING, "portal_url": portal_url, "username": "fixture-reader"}]
        configuration = Settings(
            _env_file=None,
            portal_url=portal_url,
            console_origin=console_origin,
            usage_resource_associations=[],
            database_metric_sources=sources,
            database_metric_read_grants=grants,
            collector_username="",
            collector_token=None,
            collector_token_expires_at=None,
        )
        self.connector = SyntheticPostgresConnector()
        self.runtime = DatabaseMetricRuntime(
            configuration,
            adapters={"postgresql": PostgresMetricAdapter(self.connector.connect)},
        )
