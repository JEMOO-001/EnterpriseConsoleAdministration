"""One governed restoration POST, never replayed after its committed native intent."""

import asyncio
from collections.abc import Callable

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.inventory.client import InventoryClient
from app.monitoring.logs.log_debug_identity import LogDebugInspection
from app.monitoring.logs.log_debug_native_authority import NativeLogDebugAdmission
from app.monitoring.logs.log_debug_recovery_records import LogDebugRecoveryClaim, LogDebugRestoreReceipt
from app.monitoring.logs.log_debug_recovery_store import LogDebugRecoveryStore
from app.monitoring.logs.log_debug_writer import LogDebugAcknowledgement
from app.operations.policy import OperationsError
from app.storage.database import StorageUnavailable


class NativeLogDebugRestorer:
    """Internal restore transport; future recovery pump and public workflow remain separate.

    Original action ownership is retained on the claim; native admission identifies
    the separate executor. A successful acknowledgement is never restoration proof.
    The caller supplies a current recovery credential/configuration fence and fresh
    source/settings inspection. No native request is shielded or blindly retried.
    """

    FINAL_SEND_SECONDS = 10.0

    def __init__(
        self,
        client: InventoryClient,
        store: LogDebugRecoveryStore,
        confirm: Callable[[], None],
        *,
        clock: Clock | None = None,
    ):
        self._client, self._store, self._confirm = client, store, confirm
        self._clock = clock or Clock()

    async def restore(
        self,
        claim: LogDebugRecoveryClaim,
        inspection: LogDebugInspection,
        admission: NativeLogDebugAdmission,
    ) -> LogDebugAcknowledgement:
        self._confirm()
        admission.confirm(inspection, client=self._client)
        original = claim.record
        if (
            admission.actor != claim.executor
            or original.portal != self._client.portal_target.base_url
            or claim.executor.portal != original.portal
            or inspection.identity != original.identity
            or not inspection.identity.matches_target(self._client.portal_target, admission.server_admin)
            or (original.source == "Portal") != (admission.server_token is None)
            or not inspection.baseline.matches(original.baseline, "FINE")
        ):
            raise OperationsError(
                409, "LOG_DEBUG_RESTORE_CHANGED", "Current recovery authority, source or settings changed."
            )
        fields = inspection.baseline.native_fields(original.baseline.previous_level)
        receipt: LogDebugRestoreReceipt | None = None
        deadline: float | None = None
        started: float | None = None
        valid = True

        def confirm() -> None:
            self._confirm()
            admission.confirm(inspection, client=self._client)

        def final_dispatch() -> None:
            nonlocal valid
            confirm()
            wall, tick = self._clock.now(), self._clock.monotonic()
            if (
                not valid
                or receipt is None
                or deadline is None
                or started is None
                or tick < started
                or tick >= deadline
                or wall < receipt.committed_at
                or wall >= receipt.lease_until
            ):
                valid = False
                raise OperationsError(
                    409,
                    "LOG_DEBUG_RESTORE_SEND_EXPIRED",
                    "The committed recovery attempt requires rechecking.",
                )

        async def begin() -> Callable[[], None]:
            nonlocal receipt, deadline, started
            started = self._clock.monotonic()
            receipt = await self._store.begin_restore(claim, inspection, confirm=confirm)
            remaining = (receipt.lease_until - self._clock.now()).total_seconds()
            deadline = min(started + self.FINAL_SEND_SECONDS, self._clock.monotonic() + remaining)
            return final_dispatch

        async def record(outcome: str) -> None:
            if receipt is not None:
                await self._store.record_restore(receipt, outcome)

        client = self._client.with_confirmation(confirm)
        try:
            if original.source == "Portal":
                response = await client.portal_log_settings_edit(fields, before_dispatch=begin)
            else:
                response = await client.server_log_settings_edit(
                    admission.server_admin, admission.server_token, fields, before_dispatch=begin
                )
        except asyncio.CancelledError:
            try:
                await record("unknown")
            except (OperationsError, StorageUnavailable, asyncio.CancelledError):
                pass  # A committed uncertain intent remains visible to recheck/manual recovery.
            raise
        except SharingError as error:
            await record("unknown")
            raise OperationsError(
                error.status,
                "LOG_DEBUG_RESTORE_RECHECK_REQUIRED",
                "The native recovery attempt needs a fresh recheck; restoration is not confirmed.",
            ) from None
        except (PortalAuthenticationError, OperationsError, StorageUnavailable):
            await record("unknown")
            raise
        await record("reported")
        self._confirm()
        return LogDebugAcknowledgement(
            checked_at=self._clock.now(), http_status=response.http_status, duration_ms=response.duration_ms
        )
