"""One fixed validation POST backed by committed intent; no retry, recheck or rollback.

Intent is committed inside the client's dispatch hook, before the final synchronous send fence.
"passed" means only that the Console passed its own last check before opening the request: it is
not proof that bytes arrived or that native work ran. Refusals, native errors, timeouts and
acknowledgements are response evidence only, never proof that all checks ran, finished or that
the store is healthy. A response withheld because authority ended has no projectable body and is
settled unknown from the private intent receipt.
"""

import asyncio
import logging
from collections.abc import Callable

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.inventory.client import Exchange, InventoryClient, InventoryRequestError
from app.inventory.data_validation_authority import NativeDataValidationAdmission
from app.inventory.data_validation_models import (
    ClaimReceipt,
    ConfiguredDataStoreMachine,
    IntentReceipt,
    Settlement,
    facts_consistent,
)
from app.inventory.data_validation_projection import project_machine, project_validate_all
from app.inventory.data_validation_store import DataValidationStore
from app.operations.policy import OperationsError
from app.storage.database import StorageUnavailable

log = logging.getLogger("enterprise_console.inventory")

_UNKNOWN = {
    "TIMEOUT": "timeout",
    "CONNECTION": "connection",
    "HTTP_RESPONSE": "http_response",
    "INVALID_RESPONSE": "invalid_response",
    "RESPONSE_LIMIT": "response_limit",
}
_ADMISSION = frozenset(
    (
        "DATA_VALIDATION_NATIVE_AUTHORITY_UNVERIFIED",
        "DATA_VALIDATION_SELECTION_UNVERIFIED",
        "DATA_VALIDATION_ADMISSION_EXPIRED",
        "DATA_VALIDATION_CLAIM_LOST",
    )
)
_CONFIGURATION = frozenset(
    ("DATA_VALIDATION_CONFIGURATION_CHANGED", "DATA_VALIDATION_NOT_AUTHORIZED", "DATA_VALIDATION_DISABLED")
)


def abandon_reason(error: BaseException) -> str:
    if isinstance(error, PortalAuthenticationError):
        return "session_ended"
    if isinstance(error, asyncio.CancelledError):
        return "cancelled"
    if isinstance(error, StorageUnavailable):
        return "storage"
    if isinstance(error, TimeoutError) or (isinstance(error, SharingError) and error.code == "TIMEOUT"):
        return "timeout"
    if isinstance(error, OperationsError):
        if error.code in _CONFIGURATION:
            return "configuration_changed"
        if error.code == "DATA_VALIDATION_ADMISSION_TIMEOUT":
            return "timeout"
        if error.code in _ADMISSION:
            return "admission_refused"
    if isinstance(error, SharingError):
        return "admission_refused"
    return "console_failure"


def failure_settlement(error: BaseException, fence_passed: bool) -> Settlement:
    if not fence_passed:
        # The final send fence did not pass, so this Console never opened the native request.
        return Settlement(outcome="fence_refused", send_fence="not_passed")
    if isinstance(error, InventoryRequestError):
        duration = min(error.duration_ms, 600_000)
        if error.code == "NOT_VISIBLE":
            return Settlement(
                outcome="refused",
                send_fence="passed",
                http_status=error.http_status,
                native_code=error.arcgis_code,
                duration_ms=duration,
            )
        if error.code == "ARCGIS_ERROR" and error.arcgis_code is not None:
            return Settlement(
                outcome="native_error",
                send_fence="passed",
                http_status=error.http_status,
                native_code=error.arcgis_code,
                duration_ms=duration,
            )
        reason = _UNKNOWN.get(
            error.code, "invalid_response" if error.code == "ARCGIS_ERROR" else "console_failure"
        )
        return Settlement(
            outcome="unknown",
            send_fence="passed",
            unknown_reason=reason,
            http_status=error.http_status,
            duration_ms=duration,
        )
    if isinstance(error, (PortalAuthenticationError, OperationsError, StorageUnavailable)):
        # The client withheld a late result after authority ended; no body exists to project.
        return Settlement(outcome="unknown", send_fence="passed", unknown_reason="response_withheld")
    if isinstance(error, asyncio.CancelledError):
        return Settlement(outcome="unknown", send_fence="passed", unknown_reason="cancelled")
    return Settlement(outcome="unknown", send_fence="passed", unknown_reason="console_failure")


class DataValidationDispatch:
    """Single attempt for one claimed action; settlement never needs browser authority."""

    def __init__(
        self,
        client: InventoryClient,
        store: DataValidationStore,
        authority_current: Callable[[], None],
        *,
        clock: Clock | None = None,
    ):
        self._client = client.with_confirmation(authority_current)
        self._store, self._current = store, authority_current
        self._clock = clock or Clock()

    async def abandon(self, receipt: ClaimReceipt, error: BaseException) -> bool:
        """Conservative claim settlement after a pre-intent failure; leaves it unresolved on failure."""
        try:
            await self._store.abandon(receipt, abandon_reason(error))
        except (OperationsError, StorageUnavailable):
            return False  # The claim stays readable as unresolved; it never becomes a sendable preview.
        return True

    async def run(
        self,
        receipt: ClaimReceipt,
        native: NativeDataValidationAdmission,
        operation: str,
        selector: ConfiguredDataStoreMachine | None,
    ) -> None:
        intents: list[IntentReceipt] = []
        fence_passed = False

        async def begin() -> Callable[[], None]:
            # The receipt arrives through intents before commit, so an interruption after the
            # commit still settles from it.
            await self._store.record_intent(receipt, confirm=self._current, intents=intents)

            def final() -> None:
                nonlocal fence_passed
                native.send_fence()
                fence_passed = True

            return final

        try:
            exchange = await self._send(native, operation, selector, begin)
            # The Console's own observation instant, taken as the client returns; never storage time.
            observed = self._clock.now()
        except BaseException as error:
            if not intents:
                await self.abandon(receipt, error)
                raise
            # Cancellation, process control and an ended session always propagate after the
            # best-effort private audit; ordinary failures settle as their honest outcome.
            propagate = not isinstance(error, Exception) or isinstance(error, PortalAuthenticationError)
            try:
                await self._settle(intents[0], failure_settlement(error, fence_passed))
            except (OperationsError, StorageUnavailable):
                # The receipt arrives before commit; if that intent rolled back, nothing was sent
                # and the claim itself settles. Otherwise the intent stays visibly unresolved.
                abandoned = await self.abandon(receipt, error)
                if propagate or abandoned:
                    raise error from None  # Never mask cancellation, process control or sign-out.
                raise
            if propagate:
                raise
            return
        [intent] = intents
        try:
            facts = (
                project_validate_all(exchange.body)
                if selector is None
                else project_machine(exchange.body, selector)
            )
            if not facts_consistent(operation, selector.kind if selector else None, facts):
                raise ValueError("Projected facts do not fit the declared kind.")
        except Exception as error:
            log.debug("Validation dispatch failed; settling as unknown: %s", type(error).__name__)
            await self._settle(
                intent, Settlement(outcome="unknown", send_fence="passed", unknown_reason="console_failure")
            )
            return
        if observed < intent.intent_at:
            # A backwards clock cannot order this response; keep an honest unknown without facts.
            await self._settle(
                intent, Settlement(outcome="unknown", send_fence="passed", unknown_reason="clock_changed")
            )
            return
        await self._settle(
            intent,
            Settlement(
                outcome="response_admitted",
                send_fence="passed",
                http_status=exchange.http_status,
                duration_ms=min(exchange.duration_ms, 600_000),
                facts=facts,
                observed_at=observed,
            ),
        )

    async def _send(self, native, operation, selector, begin) -> Exchange:
        if operation == "validate_all" and selector is None:
            return await self._client.server_validate_all_data_items(
                native.admin, native.token, before_dispatch=begin
            )
        if operation == "machine" and selector is not None:
            return await self._client.server_validate_data_store_machine(
                native.admin,
                native.token,
                selector.root,
                selector.item_name,
                selector.machine,
                before_dispatch=begin,
            )
        raise OperationsError(409, "DATA_VALIDATION_CONFIGURATION_CHANGED", "The validation scope changed.")

    async def _settle(self, intent: IntentReceipt, settlement: Settlement) -> None:
        # A failed write leaves intent recorded; status then reports the outcome as not established.
        await self._store.settle(intent, settlement)
