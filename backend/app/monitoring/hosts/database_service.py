"""Exact-actor permission precedes all privileged database configuration and contact."""

import asyncio
import logging
import re
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime

import asyncpg

from app.monitoring.hosts.database_driver import (
    DatabaseAdapter,
    DatabaseSetupRequired,
    NativeMetricAdapter,
    PostgresMetricAdapter,
)
from app.monitoring.hosts.database_models import (
    DatabaseActor,
    DatabaseConnectionSettings,
    DatabaseEngine,
    DatabaseMetricResult,
    DatabaseReadGrant,
    Failure,
)
from app.monitoring.hosts.database_projection import InvalidDatabaseResponse

log = logging.getLogger("enterprise_console.monitoring")

FAILURE_MESSAGES: Mapping[Failure, str] = {
    "NOT_CONFIGURED": "No backend database connection is configured for this source.",
    "DRIVER_NOT_CONFIGURED": "The optional native database driver is not configured.",
    "UNSUPPORTED_VERSION": "This database version has no verified metric query plan.",
    "PRIVILEGES_REQUIRED": "The database monitoring account lacks the required read privileges.",
    "STATISTICS_DISABLED": "Required source statistics collection is disabled.",
    "TIMEOUT": "Database metric inspection stopped at its time limit.",
    "CONNECTION_FAILED": "The configured database metric source could not be read.",
    "INVALID_RESPONSE": "The database metric response did not match its bounded aggregate contract.",
}


class DatabaseReadDenied(Exception):
    code = "DATABASE_READ_DENIED"
    message = "This account is not permitted to read this database metric source."

    def __init__(self):
        super().__init__(self.message)


class ExactDatabaseReadPolicy:
    """Explicit grants are exact configured Portal, case-sensitive actor and source tuples."""

    def __init__(self, grants: Iterable[DatabaseReadGrant] = ()):
        self._grants = frozenset(grants)

    def require(self, actor: DatabaseActor, source_ref: str) -> None:
        if not self.allows(actor, source_ref):
            raise DatabaseReadDenied()

    def allows(self, actor: DatabaseActor, source_ref: str) -> bool:
        return DatabaseReadGrant(actor, source_ref) in self._grants


class DatabaseMetricService:
    DEADLINE_SECONDS = 10.0

    def __init__(
        self,
        policy: ExactDatabaseReadPolicy,
        configurations: Callable[[str], DatabaseConnectionSettings | None],
        adapters: Mapping[DatabaseEngine, DatabaseAdapter] | None = None,
        gate: asyncio.Semaphore | None = None,
    ):
        self._policy, self._configurations = policy, configurations
        self._adapters = (
            dict(adapters)
            if adapters is not None
            else {
                "postgresql": PostgresMetricAdapter(),
                "sqlserver": NativeMetricAdapter("sqlserver"),
                "oracle": NativeMetricAdapter("oracle"),
            }
        )
        self._gate = gate if gate is not None else asyncio.Semaphore(2)

    async def read(
        self,
        source_ref: str,
        actor: DatabaseActor,
        *,
        confirm: Callable[[], None],
    ) -> DatabaseMetricResult:
        confirm()
        if not isinstance(source_ref, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", source_ref):
            raise ValueError("A configured database source reference is required.")
        self._policy.require(actor, source_ref)
        result = DatabaseMetricResult(source_ref=source_ref, checked_at=datetime.now(UTC))
        try:
            # Queueing, configuration access, connect, query and close share one total budget.
            async with asyncio.timeout(self.DEADLINE_SECONDS), self._gate:
                confirm()
                self._policy.require(actor, source_ref)
                settings = self._configurations(source_ref)
                if settings is None:
                    raise DatabaseSetupRequired("NOT_CONFIGURED")
                result.engine = settings.engine
                adapter = self._adapters.get(settings.engine)
                if adapter is None:
                    raise DatabaseSetupRequired("DRIVER_NOT_CONFIGURED")
                await adapter.read(settings, result)
        except DatabaseSetupRequired as error:
            self._failure(result, error.failure, "setup_required")
        except (TimeoutError, asyncpg.QueryCanceledError):
            self._failure(result, "TIMEOUT")
        except asyncpg.InsufficientPrivilegeError:
            self._failure(result, "PRIVILEGES_REQUIRED", "setup_required")
        except InvalidDatabaseResponse:
            result.metrics.clear()
            result.sampled_at = result.stats_reset_at = None
            self._failure(result, "INVALID_RESPONSE")
        except Exception as error:
            log.debug("Database metric read failed; reporting CONNECTION_FAILED: %s", type(error).__name__)
            # Driver errors can contain SQL, users, hosts, paths and secrets; never log or echo them.
            self._failure(result, "CONNECTION_FAILED")
        confirm()
        self._policy.require(actor, source_ref)
        return result

    @staticmethod
    def _failure(result: DatabaseMetricResult, failure: Failure, availability: str = "unavailable") -> None:
        result.complete, result.availability = False, availability
        result.failure, result.message = failure, FAILURE_MESSAGES[failure]
