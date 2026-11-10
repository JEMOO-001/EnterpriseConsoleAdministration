"""Request orchestration for explicit Data Store validation, bound to one original session.

Preview reads current authority and creates a short private preview; no native POST. Apply
consumes the preview with one claim before fresh admission, then sends at most one fixed POST.
Saved status and history need only a live owner on the configured Portal: they survive relogin,
feature disable and source retirement, and never contact a native source or restore consent.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta

import httpx

from app.auth.store import SessionLease
from app.clients.observer import RequestObserver
from app.clients.sharing import PortalAuthenticationError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.data_validation_authority import (
    DataValidationAuthority,
    NativeDataValidationAuthority,
    configuration_changed,
)
from app.inventory.data_validation_dispatch import DataValidationDispatch
from app.inventory.data_validation_models import (
    ConfiguredDataStoreMachine,
    DataValidationHistory,
    DataValidationOptions,
    DataValidationPreview,
    DataValidationPreviewRequest,
    DataValidationRecord,
    DataValidationStatus,
)
from app.inventory.data_validation_store import PREVIEW_SECONDS, DataValidationStore
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.storage.database import Database

ROUTE_SECONDS = 150
VALIDATE_ALL = (
    "One POST to data/validateAllDataItems on the configured Server administrator root. The Server "
    "checks every registered data item from each of its site nodes; no per-item or per-machine "
    "evidence is retained."
)
MACHINE = (
    "One POST to the configured Server's validate operation for the configured Data Store item and "
    "machine. The store kind is declared by Console configuration, not discovered."
)
SCOPE = (
    "Results are only what this Server reports in its response. They do not establish topology, "
    "replication, failover readiness, availability or database connectivity, and an unreadable or "
    "interrupted response leaves the outcome unknown."
)


@asynccontextmanager
async def _bounded() -> AsyncIterator[None]:
    try:
        async with asyncio.timeout(ROUTE_SECONDS):
            yield
    except TimeoutError:
        raise OperationsError(
            504,
            "DATA_VALIDATION_REQUEST_TIMEOUT",
            "The Data Store validation request exceeded its wait limit; read its saved status.",
        ) from None


class DataValidationService:
    def __init__(
        self,
        database: Database,
        client: InventoryClient,
        lease: SessionLease,
        actor: Actor,
        session_ref: str,
        origin: str,
        current_settings: Callable[[], Settings],
        *,
        clock: Clock | None = None,
        retention_days: int = 30,
    ):
        self._client, self._lease, self._actor = client, lease, actor
        self._session_ref, self._origin, self._settings = session_ref, origin, current_settings
        self._clock = clock or Clock()
        self._store = DataValidationStore(database, self._clock, retention_days=retention_days)

    def _owner(self) -> Settings:
        self._lease.confirm()
        if self._lease.username != self._actor.username:
            raise not_found()
        return self._settings()

    def _console(
        self, operation: str, source: str, selector: str | None
    ) -> tuple[InventoryTarget, ConfiguredDataStoreMachine | None]:
        settings = self._owner()
        if settings.console_origin != self._origin:
            raise configuration_changed()
        return DataValidationAuthority(
            settings.data_validation_enabled,
            settings.portal_url,
            TargetRegistry(settings.inventory_targets),
            settings.data_validation_grants,
            settings.data_validation_machines,
        ).require(self._actor, operation, source, selector)

    def _authority_current(
        self,
        operation: str,
        source: str,
        selector: str | None,
        configured: InventoryTarget,
        machine: ConfiguredDataStoreMachine | None,
    ) -> Callable[[], None]:
        def current() -> None:
            target, selected = self._console(operation, source, selector)
            if (target.public_url, target.admin_url) != (configured.public_url, configured.admin_url) or (
                selected != machine
            ):
                raise configuration_changed()
            if self._lease.session_reference() != self._session_ref:
                raise not_found()

        return current

    def _native(self, current: Callable[[], None]) -> NativeDataValidationAuthority:
        return NativeDataValidationAuthority(
            self._client,
            lambda: TargetRegistry(self._owner().inventory_targets),
            current,
            clock=self._clock,
        )

    def options(self) -> DataValidationOptions:
        settings = self._owner()
        return DataValidationAuthority(
            settings.data_validation_enabled,
            settings.portal_url,
            TargetRegistry(settings.inventory_targets),
            settings.data_validation_grants,
            settings.data_validation_machines,
        ).options(self._actor)

    async def preview(
        self, request: DataValidationPreviewRequest, trace_id: str | None
    ) -> DataValidationPreview:
        async with _bounded():
            configured, machine = self._console(request.operation, request.source, request.selector)
            current = self._authority_current(
                request.operation, request.source, request.selector, configured, machine
            )
            native = await self._native(current).admit(self._actor, request.operation, configured, machine)
            now = self._clock.now()
            if now < native.checked_at:
                # Never rewrite the admission time; a backwards clock gets a fresh preview instead.
                raise OperationsError(
                    409, "DATA_VALIDATION_CLOCK_CHANGED", "The server clock changed. Read a new preview."
                )
            record = DataValidationRecord(
                id=new_id(),
                portal=self._actor.portal,
                username=self._actor.username,
                session_ref=self._session_ref,
                operation=request.operation,
                source=request.source,
                selector=request.selector,
                kind=machine.kind if machine is not None else None,
                source_label=configured.label,
                selector_label=machine.label if machine is not None else None,
                physical_ref=native.physical_ref,
                admission_ref=native.admission_ref,
                preview_trace=trace_id,
                apply_trace=None,
                captured_at=native.checked_at,
                created_at=now,
                expires_at=now + timedelta(seconds=PREVIEW_SECONDS),
                updated_at=now,
                claimed_at=None,
                claim_until=None,
                intent_at=None,
                settled_at=None,
                observed_at=None,
                state="preview",
                version=0,
                abandon_reason=None,
                send_fence=None,
                outcome=None,
                unknown_reason=None,
                native_code=None,
                http_status=None,
                duration_ms=None,
                facts=None,
            )
            await self._store.create_preview(record, confirm=current)
            return DataValidationPreview(
                id=record.id,
                operation=record.operation,
                source=record.source,
                selector=record.selector,
                kind=record.kind,
                source_label=configured.label,
                selector_label=record.selector_label,
                native_request=VALIDATE_ALL if machine is None else MACHINE,
                scope=SCOPE,
                captured_at=record.captured_at,
                created_at=record.created_at,
                expires_at=record.expires_at,
            )

    async def apply(self, identifier: str, trace_id: str | None) -> DataValidationStatus:
        async with _bounded():
            record = await self._store.owned(self._actor, identifier, confirm=self._owner)
            if (
                record.session_ref != self._lease.session_reference()
                or record.session_ref != self._session_ref
            ):
                raise not_found()
            if record.state != "preview":
                raise OperationsError(
                    409,
                    "DATA_VALIDATION_PREVIEW_USED",
                    "This Data Store validation preview was already used.",
                )
            if self._clock.now() >= record.expires_at:
                raise OperationsError(
                    409, "DATA_VALIDATION_PREVIEW_EXPIRED", "Read a new Data Store validation preview."
                )
            # Console grant and configuration before consuming the preview.
            configured, machine = self._console(record.operation, record.source, record.selector)
            current = self._authority_current(
                record.operation, record.source, record.selector, configured, machine
            )
            dispatch = DataValidationDispatch(self._client, self._store, current, clock=self._clock)
            receipts = []
            try:
                await self._store.claim(
                    self._actor, record.id, self._session_ref, trace_id, confirm=current, receipts=receipts
                )
            except BaseException as error:
                # A claim committed before the interruption is still settled from its receipt.
                if receipts:
                    await dispatch.abandon(receipts[0], error)
                raise
            [receipt] = receipts
            try:
                native = await self._native(current).admit(self._actor, record.operation, configured, machine)
                if native.physical_ref != record.physical_ref or native.admission_ref != record.admission_ref:
                    raise configuration_changed()
            except BaseException as error:
                await dispatch.abandon(receipt, error)
                raise
            await dispatch.run(receipt, native, record.operation, machine)
            return await self._store.status(self._actor, record.id, confirm=self._owner)

    async def status(self, identifier: str) -> DataValidationStatus:
        return await self._store.status(self._actor, identifier, confirm=self._owner)

    async def history(self) -> DataValidationHistory:
        return await self._store.history(self._actor, confirm=self._owner)


class DataValidationServiceFactory:
    """Request-scoped composition: the original session's own client, observer and settings."""

    def __init__(
        self,
        database: Database,
        http: httpx.AsyncClient,
        gate: asyncio.Semaphore,
        current_settings: Callable[[], Settings],
        *,
        clock: Clock | None = None,
        retention_days: int = 30,
    ):
        self._database, self._http, self._gate = database, http, gate
        self._settings, self._clock = current_settings, clock or Clock()
        self._retention_days = retention_days
        self._portal = TrustedTarget(current_settings().portal_url)

    def _current(self) -> Settings:
        settings = self._settings()
        if TrustedTarget(settings.portal_url) != self._portal:
            raise configuration_changed()
        return settings

    def for_session(
        self, lease: SessionLease, observer: RequestObserver | None = None
    ) -> DataValidationService:
        if not isinstance(lease, SessionLease):
            raise PortalAuthenticationError()
        origin = self._current().console_origin
        client = InventoryClient(
            self._http,
            self._portal,
            lease,
            origin,
            self._gate,
            observer,
            wall_clock=lambda: self._clock.now().timestamp(),
        )
        return DataValidationService(
            self._database,
            client,
            lease,
            Actor(self._portal.base_url, lease.username),
            lease.session_reference(),
            origin,
            self._current,
            clock=self._clock,
            retention_days=self._retention_days,
        )
