"""One fixed FINE attempt backed by durable intent; no API or automatic retry."""

import asyncio
from collections.abc import Callable
from datetime import datetime

from pydantic import BaseModel, ConfigDict, SecretStr

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.inventory.client import InventoryClient
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_identity import LogDebugInspection
from app.monitoring.logs.log_debug_records import LogDebugDispatchReceipt
from app.monitoring.logs.log_debug_store import LogDebugStore
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import StorageUnavailable


class LogDebugAcknowledgement(BaseModel):
    """Safe transport acknowledgement only; a fresh native read must prove application."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    outcome: str = "reported"
    checked_at: datetime
    http_status: int
    duration_ms: int


class NativeLogDebugWriter:
    """Internal single-attempt path, still disabled in production composition.

    The future caller must supply one verified original actor/session, a newly
    admitted complete inspection and current Console/native/recovery admission.
    confirm must remain synchronous and must not perform nested native requests.
    This class never infers native authority from an inspection or acknowledgement.
    """

    def __init__(
        self,
        client: InventoryClient,
        store: LogDebugStore,
        actor: Actor,
        session_ref: str,
        confirm: Callable[[], None],
        *,
        clock: Clock | None = None,
    ):
        self._client = client.with_confirmation(confirm)
        self._store, self._actor, self._session_ref = store, actor, session_ref
        self._confirm, self._clock = confirm, clock or Clock()

    async def apply(
        self,
        action_id: str,
        inspection: LogDebugInspection,
        *,
        server_admin: TrustedTarget | None = None,
        server_token: SecretStr | None = None,
    ) -> LogDebugAcknowledgement:
        self._confirm()
        source = inspection.baseline.source
        if (
            self._actor.portal != self._client.portal_target.base_url
            or source != inspection.identity.source
            or not inspection.identity.matches_target(self._client.portal_target, server_admin)
            or (source == "Portal") != (server_token is None)
        ):
            raise OperationsError(409, "LOG_DEBUG_TARGET_CHANGED", "The admitted native target changed.")
        fields = inspection.baseline.native_fields("FINE")
        receipt: LogDebugDispatchReceipt | None = None

        async def begin() -> None:
            nonlocal receipt
            receipt = await self._store.begin_dispatch(
                self._actor, action_id, self._session_ref, inspection, confirm=self._confirm
            )

        async def record(outcome: str) -> None:
            if receipt is not None:
                await self._store.record_dispatch(receipt, outcome)

        try:
            if source == "Portal":
                response = await self._client.portal_log_settings_edit(fields, before_dispatch=begin)
            else:
                response = await self._client.server_log_settings_edit(
                    server_admin, server_token, fields, before_dispatch=begin
                )
        except asyncio.CancelledError:
            # Outcome writes drain their own short task; the native call itself is cancellable.
            try:
                await record("unknown")
            except (OperationsError, StorageUnavailable, asyncio.CancelledError):
                pass  # Committed intent remains unresolved for separately authorized recovery.
            raise
        except SharingError as error:
            await record("unknown")
            raise OperationsError(
                error.status,
                "LOG_DEBUG_WRITE_RECHECK_REQUIRED",
                "The native attempt requires a fresh recheck; its outcome is not confirmed.",
            ) from None
        except (PortalAuthenticationError, OperationsError, StorageUnavailable):
            await record("unknown")
            raise
        await record("reported")
        self._confirm()
        return LogDebugAcknowledgement(
            checked_at=self._clock.now(), http_status=response.http_status, duration_ms=response.duration_ms
        )
