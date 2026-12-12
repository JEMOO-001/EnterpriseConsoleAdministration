"""Governed request orchestration; no routes, recovery writes or uncertain settlement."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.auth.store import SessionLease
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.credentials import InventoryCredential
from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_debug_api_models import LogDebugActionStatus, LogDebugPreviewResponse
from app.monitoring.logs.log_debug_authority import LogDebugAuthority
from app.monitoring.logs.log_debug_identity import LogDebugInspection
from app.monitoring.logs.log_debug_native_authority import (
    NativeLogDebugAdmission,
    NativeLogDebugAuthorityService,
)
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_debug_recovery_identity import (
    RECOVERY_HEADROOM_SECONDS,
    BackendLogDebugRecoveryIdentity,
    unavailable,
)
from app.monitoring.logs.log_debug_recovery_worker import LogDebugRecoveryWorker
from app.monitoring.logs.log_debug_repository import WINDOW_SECONDS
from app.monitoring.logs.log_debug_status import LogDebugStatusStore
from app.monitoring.logs.log_debug_store import PREVIEW_SECONDS, LogDebugStore
from app.monitoring.logs.log_debug_writer import NativeLogDebugWriter
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor
from app.storage.database import Database


@asynccontextmanager
async def _bounded() -> AsyncIterator[None]:
    try:
        async with asyncio.timeout(90):
            yield
    except TimeoutError:
        raise OperationsError(
            504,
            "LOG_DEBUG_REQUEST_TIMEOUT",
            "The logging action exceeded its time limit; read its saved status.",
        ) from None


@dataclass(frozen=True, repr=False)
class _Admission:
    inspection: LogDebugInspection
    native: NativeLogDebugAdmission
    confirm: Callable[[], None]


class LogDebugService:
    """One original lease/client owns preview, apply and original-session recheck.

    Recheck requires current enabled Console grants and fresh native authority, but
    no recovery credential or worker readiness: it performs only native reads.
    Saved status requires only a live owner on the configured Portal and remains
    available after relogin or new-action disable. Neither path settles unknown work.
    """

    def __init__(
        self,
        database: Database,
        client: InventoryClient,
        lease: SessionLease,
        actor: Actor,
        session_ref: str,
        origin: str,
        current_settings: Callable[[], Settings],
        recovery_client: Callable[[InventoryCredential], InventoryClient],
        worker: LogDebugRecoveryWorker,
        *,
        clock: Clock | None = None,
    ):
        self._client, self._lease, self._actor = client, lease, actor
        self._session_ref, self._origin = session_ref, origin
        self._settings, self._recovery_client, self._worker = current_settings, recovery_client, worker
        self._clock = clock or Clock()
        self._actions = LogDebugStore(database, clock=self._clock)
        self._statuses = LogDebugStatusStore(database, clock=self._clock)

    def _current(self) -> Settings:
        self._lease.confirm()
        settings = self._settings()
        if self._lease.username != self._actor.username:
            raise not_found()
        return settings

    def _source(self, source: str) -> Settings:
        settings = self._current()
        if settings.console_origin != self._origin:
            raise OperationsError(
                409, "LOG_DEBUG_CONFIGURATION_CHANGED", "The configured logging environment changed."
            )
        LogDebugAuthority(
            settings.log_debug_enabled,
            settings.portal_url,
            TargetRegistry(settings.inventory_targets),
            settings.log_debug_grants,
        ).require(self._actor, source)
        return settings

    def _confirm(self) -> None:
        self._current()

    def _new_action(self, source: str) -> Settings:
        settings = self._source(source)
        self._worker.require_ready()
        return settings

    def _reader(self, confirm: Callable[[], None]) -> NativeLogSettingsService:
        return NativeLogSettingsService(
            self._client,
            TargetRegistry(self._current().inventory_targets),
            lambda: TargetRegistry(self._current().inventory_targets),
            confirm,
            clock=self._clock.now,
        )

    def _authority(
        self, client: InventoryClient, confirm: Callable[[], None]
    ) -> NativeLogDebugAuthorityService:
        return NativeLogDebugAuthorityService(
            client,
            TargetRegistry(self._current().inventory_targets),
            lambda: TargetRegistry(self._current().inventory_targets),
            confirm,
            clock=self._clock.now,
            monotonic_clock=self._clock.monotonic,
        )

    async def _admit(self, source: str, required_until: Callable[[], datetime]) -> _Admission:
        settings = self._new_action(source)
        executor, credential = BackendLogDebugRecoveryIdentity(
            settings,
            lambda: self._new_action(source),
            clock=self._clock,
            monotonic_clock=self._clock.monotonic,
        ).credential(source, required_until(), interactive_token=self._lease.token())
        recovery_client = self._recovery_client(credential)

        def current() -> None:
            selected = self._new_action(source)
            credential.confirm()
            recovery = selected.log_debug_recovery
            minimum = max(self._clock.now(), required_until()) + timedelta(seconds=RECOVERY_HEADROOM_SECONDS)
            if recovery is None or recovery.expires_at <= minimum:
                raise unavailable()

        current()
        inspection = await self._reader(current).read_baseline(source)
        recovery_admission = await self._authority(recovery_client, current).admit(executor, source)

        def recovery_confirm() -> None:
            current()
            recovery_admission.confirm(inspection, client=recovery_client)
            if recovery_admission.actor != executor:
                raise unavailable()

        native = await self._authority(self._client, recovery_confirm).admit(self._actor, source)

        def confirm() -> None:
            recovery_confirm()
            native.confirm(inspection, client=self._client)
            if native.actor != self._actor:
                raise not_found()

        confirm()
        return _Admission(inspection, native, confirm)

    async def preview(self, source: str) -> LogDebugPreviewResponse:
        async with _bounded():
            admitted = await self._admit(
                source, lambda: self._clock.now() + timedelta(seconds=PREVIEW_SECONDS + WINDOW_SECONDS)
            )
            record = await self._actions.create_preview(
                self._actor, self._session_ref, admitted.inspection, confirm=admitted.confirm
            )
            return LogDebugPreviewResponse.from_private(record)

    async def _original(self, action_id: str) -> LogDebugRecord:
        record = await self._actions.owned(self._actor, action_id, confirm=self._confirm)
        if record.session_ref != self._lease.session_reference() or record.session_ref != self._session_ref:
            raise not_found()
        return record

    async def apply(self, action_id: str) -> LogDebugActionStatus:
        async with _bounded():
            record = await self._original(action_id)
            if record.state != "preview":
                raise OperationsError(
                    409, "LOG_DEBUG_PREVIEW_USED", "This logging preview was already consumed."
                )
            if self._clock.now() >= record.expires_at:
                raise OperationsError(409, "LOG_DEBUG_PREVIEW_EXPIRED", "Read a new logging preview.")
            admitted = await self._admit(
                record.source, lambda: record.expires_at + timedelta(seconds=WINDOW_SECONDS)
            )
            await self._actions.reserve(
                self._actor, record.id, self._session_ref, admitted.inspection, confirm=admitted.confirm
            )
            await NativeLogDebugWriter(
                self._client,
                self._actions,
                self._actor,
                self._session_ref,
                admitted.confirm,
                clock=self._clock,
            ).apply(
                record.id,
                admitted.inspection,
                server_admin=admitted.native.server_admin,
                server_token=admitted.native.server_token,
            )
            current = await self._original(record.id)
            return await self._recheck(current)

    async def status(self, action_id: str) -> LogDebugActionStatus:
        async with _bounded():
            return await self._statuses.status(self._actor, action_id, confirm=self._confirm)

    async def recheck(self, action_id: str) -> LogDebugActionStatus:
        async with _bounded():
            return await self._recheck(await self._original(action_id))

    async def _recheck(self, record: LogDebugRecord) -> LogDebugActionStatus:
        if record.state not in ("needs_recheck", "active", "conflict", "restore_recheck"):
            raise OperationsError(
                409, "LOG_DEBUG_RECHECK_STATE_CHANGED", "This action cannot be rechecked now."
            )

        def current() -> None:
            self._source(record.source)
            if self._lease.session_reference() != record.session_ref:
                raise not_found()

        current()
        inspection = await self._reader(current).read_baseline(record.source)
        native = await self._authority(self._client, current).admit(self._actor, record.source)

        def admitted() -> None:
            current()
            native.confirm(inspection, client=self._client)
            if native.actor != self._actor:
                raise not_found()

        checked = await self._actions.reconcile(
            self._actor, record.id, record.version, inspection, confirm=admitted
        )
        result = await self._statuses.status(self._actor, record.id, confirm=admitted)
        if (
            inspection.identity == record.identity
            and result.updated_at == checked.record.updated_at
            and result.evidence_at == checked.record.updated_at
            and result.evidence_code == checked.comparison.stage
            and result.state == checked.record.state
        ):
            result = result.model_copy(update={"current_level": inspection.baseline.level})
        return result
