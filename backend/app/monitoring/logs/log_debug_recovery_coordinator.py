"""A finite private recovery pass; no scheduler, browser fallback or production activation."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_native_authority import NativeLogDebugAuthorityService
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_debug_recovery_checks import (
    LogDebugCheckFailure,
    LogDebugRecoveryChecks,
    LogDebugRecoveryCursor,
    LogDebugRecoveryWork,
)
from app.monitoring.logs.log_debug_recovery_identity import BackendLogDebugRecoveryIdentity
from app.monitoring.logs.log_debug_recovery_store import LogDebugRecoveryStore
from app.monitoring.logs.log_debug_restorer import NativeLogDebugRestorer
from app.monitoring.logs.log_debug_store import LogDebugStore
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.database import Database


class LogDebugRecoverySuspended(OperationsError):
    """Lifecycle control fence, never a failure of the durable recovery duty."""


@dataclass(frozen=True)
class LogDebugRecoveryPass:
    """Private safe counts. A reported response is separate from restoration proof."""

    configured: bool
    examined: int = 0
    restored: int = 0
    conflicts: int = 0
    reported: int = 0
    unresolved: int = 0
    check_failed: int = 0
    next_cursor: LogDebugRecoveryCursor | None = field(default=None, repr=False)


@dataclass(frozen=True)
class _Outcome:
    state: str
    reported: bool = False


def _failure_reason(error: Exception) -> LogDebugCheckFailure:
    if isinstance(error, PortalAuthenticationError):
        return "configuration_rejected"
    code = getattr(error, "code", "")
    if code == "LOG_DEBUG_RECOVERY_UNAVAILABLE":
        return "configuration_rejected"
    if code == "LOG_DEBUG_NATIVE_AUTHORITY_UNVERIFIED":
        return "authority_unverified"
    if isinstance(error, TimeoutError) or "TIMEOUT" in code:
        return "timeout"
    return "unavailable"


class LogDebugRecoveryCoordinator:
    """Process one bounded page using current, independently verified recovery authority.

    All remote preflight happens before the short durable claim. Recovery does not
    depend on original browser ownership or new-action grants. Unknown native attempts
    are not automatic work. Failed read/admission checks consume durable backoff; an
    irreversible attempt remains a reconciliation duty rather than another POST.
    """

    BATCH_SIZE = 4
    ITEM_SECONDS = 90.0

    def __init__(
        self,
        database: Database,
        http: httpx.AsyncClient,
        gate: asyncio.Semaphore,
        current_settings: Callable[[], Settings],
        *,
        clock: Clock | None = None,
    ):
        self._clock = clock or Clock()
        self._http, self._gate, self._settings = http, gate, current_settings
        self._portal = TrustedTarget(current_settings().portal_url)
        self._checks = LogDebugRecoveryChecks(database, clock=self._clock)
        self._actions = LogDebugStore(database, clock=self._clock)
        self._recovery = LogDebugRecoveryStore(database, clock=self._clock)

    async def run_once(self, cursor: LogDebugRecoveryCursor | None = None) -> LogDebugRecoveryPass:
        settings = self._settings()
        if settings.log_debug_recovery is None or TrustedTarget(settings.portal_url) != self._portal:
            return LogDebugRecoveryPass(configured=False)
        page = await self._checks.due(
            self._portal.base_url,
            cutoff=cursor.cutoff if cursor is not None else self._clock.now(),
            after=cursor,
            limit=self.BATCH_SIZE,
        )
        outcomes = []
        for work in page.items:
            outcomes.append(await self._recover(work, settings))
        return LogDebugRecoveryPass(
            configured=True,
            examined=len(outcomes),
            restored=sum(item.state == "restored" for item in outcomes),
            conflicts=sum(item.state == "conflict" for item in outcomes),
            reported=sum(item.reported for item in outcomes),
            unresolved=sum(item.state == "unresolved" for item in outcomes),
            check_failed=sum(item.state == "check_failed" for item in outcomes),
            next_cursor=page.next_cursor,
        )

    async def _failed(self, record: LogDebugRecord, error: Exception, reported: bool) -> _Outcome:
        try:
            await self._checks.record_check_failure(record, _failure_reason(error))
        except OperationsError:
            # A concurrent claim or state change owns the duty; don't manufacture progress.
            return _Outcome("unresolved", reported)
        return _Outcome("check_failed", reported)

    async def _recover(self, work: LogDebugRecoveryWork, settings: Settings) -> _Outcome:
        record, attempted, reported = work.record, False, False
        try:
            async with asyncio.timeout(self.ITEM_SECONDS):
                executor, credential = BackendLogDebugRecoveryIdentity(
                    settings, self._settings, clock=self._clock, monotonic_clock=self._clock.monotonic
                ).credential(record.source, self._clock.now())
                client = InventoryClient(
                    self._http,
                    self._portal,
                    credential,
                    settings.console_origin,
                    self._gate,
                    wall_clock=lambda: self._clock.now().timestamp(),
                )
                registry = TargetRegistry(settings.inventory_targets)

                def current_registry() -> TargetRegistry:
                    return TargetRegistry(self._settings().inventory_targets)

                reader = NativeLogSettingsService(
                    client, registry, current_registry, credential.confirm, clock=self._clock.now
                )
                authority = NativeLogDebugAuthorityService(
                    client,
                    registry,
                    current_registry,
                    credential.confirm,
                    clock=self._clock.now,
                    monotonic_clock=self._clock.monotonic,
                )
                inspection = await reader.read_baseline(record.source)
                admission = await authority.admit(executor, record.source)

                def confirm() -> None:
                    credential.confirm()
                    admission.confirm(inspection, client=client)
                    if admission.actor != executor:
                        raise OperationsError(
                            403,
                            "LOG_DEBUG_NATIVE_AUTHORITY_UNVERIFIED",
                            "Current recovery authority changed.",
                        )

                confirm()
                if (
                    work.mode == "restore"
                    and inspection.identity == record.identity
                    and inspection.baseline.matches(record.baseline, "FINE")
                ):
                    claim = await self._recovery.claim(record, new_id(), executor, confirm=confirm)
                    attempted = True
                    await NativeLogDebugRestorer(
                        client, self._recovery, credential.confirm, clock=self._clock
                    ).restore(claim, inspection, admission)
                    reported = True
                    record = await self._actions.owned(
                        Actor(record.portal, record.username), record.id, confirm=credential.confirm
                    )
                    # Reloaded completion requires a strictly later, newly admitted read.
                    inspection = await reader.read_baseline(record.source)
                    admission = await authority.admit(executor, record.source)
                    confirm()
                checked = await self._recovery.recheck(record, inspection, executor, confirm=confirm)
                state = checked.record.state
                return _Outcome(state if state in ("restored", "conflict") else "unresolved", reported)
        except LogDebugRecoverySuspended:
            raise
        except (PortalAuthenticationError, SharingError, OperationsError, TimeoutError) as error:
            if attempted and not reported:
                return _Outcome("unresolved")
            return await self._failed(record, error, reported)
