"""Request-scoped logging composition, bound to one verified original session."""

import asyncio
from collections.abc import Callable

import httpx

from app.auth.store import SessionLease
from app.clients.observer import RequestObserver
from app.clients.sharing import PortalAuthenticationError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.credentials import InventoryCredential
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_recovery_worker import LogDebugRecoveryWorker
from app.monitoring.logs.log_debug_service import LogDebugService
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database


class LogDebugServiceFactory:
    def __init__(
        self,
        database: Database,
        http: httpx.AsyncClient,
        gate: asyncio.Semaphore,
        current_settings: Callable[[], Settings],
        worker: LogDebugRecoveryWorker,
        *,
        clock: Clock | None = None,
    ):
        self._database, self._http, self._gate = database, http, gate
        self._settings, self._worker, self._clock = current_settings, worker, clock or Clock()
        self._portal = TrustedTarget(current_settings().portal_url)

    def _current(self) -> Settings:
        settings = self._settings()
        if TrustedTarget(settings.portal_url) != self._portal:
            raise OperationsError(
                409, "LOG_DEBUG_CONFIGURATION_CHANGED", "The configured logging environment changed."
            )
        return settings

    def for_session(self, lease: SessionLease, observer: RequestObserver | None = None) -> LogDebugService:
        if not isinstance(lease, SessionLease):
            raise PortalAuthenticationError()
        session_ref = lease.session_reference()
        origin = self._current().console_origin

        def client(credential: InventoryCredential) -> InventoryClient:
            return InventoryClient(
                self._http,
                self._portal,
                credential,
                origin,
                self._gate,
                observer,
                wall_clock=lambda: self._clock.now().timestamp(),
            )

        return LogDebugService(
            self._database,
            client(lease),
            lease,
            Actor(self._portal.base_url, lease.username),
            session_ref,
            origin,
            self._current,
            client,
            self._worker,
            clock=self._clock,
        )
