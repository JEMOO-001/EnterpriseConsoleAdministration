"""Opt-in private recovery lifecycle; no browser fallback or public mutation API."""

import asyncio
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import anyio
import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_recovery_checks import LogDebugRecoveryCursor
from app.monitoring.logs.log_debug_recovery_coordinator import (
    LogDebugRecoveryCoordinator,
    LogDebugRecoverySuspended,
)
from app.monitoring.logs.log_debug_recovery_models import ConfiguredLogDebugRecovery
from app.monitoring.logs.log_debug_store import LogDebugStore
from app.operations.policy import OperationsError
from app.storage.database import Database, StorageUnavailable

log = logging.getLogger("enterprise_console.monitoring")

WorkerState = Literal[
    "disabled",
    "waiting",
    "running",
    "recovery_unconfigured",
    "configuration_changed",
    "storage_unavailable",
    "check_failed",
    "stopped",
]


class LogDebugRecoveryCounts(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    examined: int = Field(ge=0, le=4)
    restored: int = Field(ge=0, le=4)
    conflicts: int = Field(ge=0, le=4)
    reported: int = Field(ge=0, le=4)
    unresolved: int = Field(ge=0, le=4)
    check_failed: int = Field(ge=0, le=4)


class LogDebugRecoveryWorkerStatus(BaseModel):
    """Safe observations only; native cursors, identities and exceptions stay private."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    state: WorkerState
    last_checked: AwareDatetime | None = None
    last_pass: LogDebugRecoveryCounts | None = None
    abandoned: int = Field(default=0, ge=0, le=4)


class _WorkerFence(LogDebugRecoverySuspended):
    def __init__(self, state: WorkerState):
        super().__init__(
            409, "LOG_DEBUG_RECOVERY_UNAVAILABLE", "Current recovery worker configuration changed."
        )
        self.state = state


@dataclass(frozen=True, repr=False)
class _ReadyPass:
    task: asyncio.Task
    configuration: ConfiguredLogDebugRecovery
    checked_at: datetime
    monotonic_at: float


class LogDebugRecoveryWorker:
    """One periodic task and one serialized, finite pass at a time.

    Shutdown cancels each active task once and drains its existing bounded outcome
    writes before returning. Only the join is shielded; outbound work is cancellable.
    Explicit pump calls are also tracked so storage cannot close beneath an active pass.
    """

    def __init__(
        self,
        database: Database,
        http: httpx.AsyncClient,
        gate: asyncio.Semaphore,
        current_settings: Callable[[], Settings],
        *,
        clock: Clock | None = None,
        tick_seconds: float = 30,
    ):
        if isinstance(tick_seconds, bool) or not math.isfinite(tick_seconds) or tick_seconds <= 0:
            raise ValueError("A positive finite recovery tick is required.")
        self._clock, self._settings = clock or Clock(), current_settings
        self._portal = TrustedTarget(current_settings().portal_url).base_url
        self._database, self._http, self._gate = database, http, gate
        self._tick_seconds = tick_seconds
        self._actions = LogDebugStore(database, clock=self._clock)
        self._coordinator: LogDebugRecoveryCoordinator | None = None
        self._cursor: LogDebugRecoveryCursor | None = None
        self._task: asyncio.Task | None = None
        self._ready: _ReadyPass | None = None
        self._pump_tasks: set[asyncio.Task] = set()
        self._cancelled_tasks: set[asyncio.Task] = set()
        self._pump_lock = asyncio.Lock()
        self._stopping = False
        self._stop_callers = 0
        self._status = LogDebugRecoveryWorkerStatus(
            state="waiting" if current_settings().log_debug_recovery_worker_enabled else "disabled"
        )

    @property
    def status(self) -> LogDebugRecoveryWorkerStatus:
        return self._status

    def require_ready(self) -> None:
        """Fence new-action admission on an owned, recently successful recovery loop.

        This proves neither source authorization nor native credential authority;
        the admitting service must establish those independently for every action.
        Both clocks bound the owned pass; refused evidence cannot revive after correction.
        """
        try:
            settings = self._current()
        except _WorkerFence:
            self._ready = None
            raise
        task, status, evidence = self._task, self._status, self._ready
        checked, now = evidence.checked_at if evidence is not None else None, self._clock.now()
        tick = self._clock.monotonic()
        previous_tick = evidence.monotonic_at if evidence is not None else None
        window = max(60, 2 * self._tick_seconds)
        if evidence is not None and settings.log_debug_recovery != evidence.configuration:
            self._ready = None
        if (
            settings.log_debug_recovery is None
            or evidence is None
            or settings.log_debug_recovery != evidence.configuration
            or task is None
            or task is not evidence.task
            or task.done()
            or task.cancelling()
            or status.last_pass is None
            or status.state not in ("waiting", "running")
            or not isinstance(checked, datetime)
            or checked.tzinfo is None
            or checked.utcoffset() is None
            or not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() is None
            or checked > now
            or (now - checked).total_seconds() > window
            or isinstance(tick, bool)
            or not isinstance(tick, (int, float))
            or not math.isfinite(tick)
            or isinstance(previous_tick, bool)
            or not isinstance(previous_tick, (int, float))
            or not math.isfinite(previous_tick)
            or tick < previous_tick
            or tick - previous_tick > window
        ):
            self._ready = None
            raise OperationsError(
                503,
                "LOG_DEBUG_RECOVERY_NOT_READY",
                "A current, running and recently checked recovery worker is required before changing logging.",
            )

    def _current(self) -> Settings:
        settings = self._settings()
        if self._stopping:
            raise _WorkerFence("stopped")
        if not settings.log_debug_recovery_worker_enabled:
            raise _WorkerFence("disabled")
        if TrustedTarget(settings.portal_url).base_url != self._portal:
            raise _WorkerFence("configuration_changed")
        return settings

    def _record(
        self, state: WorkerState, at: datetime, abandoned: int, counts=None
    ) -> LogDebugRecoveryWorkerStatus:
        self._status = LogDebugRecoveryWorkerStatus(
            state=state, last_checked=at, last_pass=counts, abandoned=abandoned
        )
        return self._status

    async def start(self) -> None:
        if self._task is not None or self._stop_callers:
            return
        self._ready = None
        self._stopping = False
        try:
            self._current()
        except _WorkerFence as error:
            self._status = self._status.model_copy(update={"state": error.state})
            return
        self._task = asyncio.create_task(self._run(), name="console-log-debug-recovery")

    async def _run(self) -> None:
        try:
            while not self._stopping:
                await self.pump()
                await asyncio.sleep(self._tick_seconds)
        finally:
            if self._stopping:
                self._status = self._status.model_copy(update={"state": "stopped"})

    async def pump(self) -> LogDebugRecoveryWorkerStatus:
        if self._stopping:
            return self._status.model_copy(update={"state": "stopped"})
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("A recovery pass requires an owned asyncio task.")
        self._pump_tasks.add(task)
        try:
            try:
                configuration = self._settings().log_debug_recovery
            except Exception as error:
                log.debug(
                    "Log-debug recovery configuration read failed; treating as unconfigured: %s",
                    type(error).__name__,
                )
                configuration = None
            if self._ready is not None and configuration != self._ready.configuration:
                self._ready = None
            result = await self._pump()
            if result.state != "waiting":
                self._ready = None
            else:
                try:
                    current = self._current().log_debug_recovery
                except _WorkerFence:
                    current = None
                if current is None or current != configuration:
                    self._ready = None
                elif task is self._task and result.last_pass is not None and result.last_checked is not None:
                    self._ready = _ReadyPass(task, current, result.last_checked, self._clock.monotonic())
            return result
        except BaseException:
            self._ready = None
            raise
        finally:
            self._pump_tasks.discard(task)

    async def _pump(self) -> LogDebugRecoveryWorkerStatus:
        async with self._pump_lock:
            abandoned = 0
            counts = None
            try:
                self._current()
                self._status = self._status.model_copy(update={"state": "running"})
                records = await self._actions.expired_reservations(self._portal, limit=4)
                cleanup_failed = False
                for record in records:
                    self._current()
                    try:
                        await self._actions.abandon_reservation(record, portal=self._portal)
                        abandoned += 1
                    except OperationsError:
                        # A competing writer or a contradictory duty never permits lock release.
                        cleanup_failed = True
                settings = self._current()
                if settings.log_debug_recovery is None:
                    self._cursor = None
                    state = "check_failed" if cleanup_failed else "recovery_unconfigured"
                else:
                    if self._coordinator is None:
                        self._coordinator = LogDebugRecoveryCoordinator(
                            self._database, self._http, self._gate, self._current, clock=self._clock
                        )
                    result = await self._coordinator.run_once(self._cursor)
                    self._current()
                    counts = LogDebugRecoveryCounts(
                        **{name: getattr(result, name) for name in LogDebugRecoveryCounts.model_fields}
                    )
                    self._cursor = result.next_cursor
                    state = "waiting" if result.configured else "recovery_unconfigured"
                    if cleanup_failed or result.check_failed:
                        state = "check_failed"
                        self._cursor = None
                return self._record(state, self._clock.now(), abandoned, counts)
            except _WorkerFence as error:
                self._cursor = None
                return self._record(error.state, self._clock.now(), abandoned, counts)
            except StorageUnavailable:
                self._cursor = None
                return self._record("storage_unavailable", self._clock.now(), abandoned, counts)
            except asyncio.CancelledError:
                self._cursor = None
                self._record("stopped", self._clock.now(), abandoned, counts)
                raise
            except Exception as error:
                log.debug("Log-debug recovery check failed; recording check_failed: %s", type(error).__name__)
                self._cursor = None
                return self._record("check_failed", self._clock.now(), abandoned, counts)

    async def stop(self) -> None:
        self._ready = None
        self._stop_callers += 1
        try:
            await self._stop_tasks()
        finally:
            self._stop_callers -= 1

    async def _stop_tasks(self) -> None:
        self._stopping = True
        tasks = self._pump_tasks.copy()
        if self._task is not None:
            tasks.add(self._task)
        caller = asyncio.current_task()
        tasks.discard(caller)
        for task in tasks:
            if not task.done() and task not in self._cancelled_tasks:
                self._cancelled_tasks.add(task)
                task.cancel()
        cancelled = None
        with anyio.CancelScope(shield=True):
            for task in tasks:
                while True:
                    try:
                        await asyncio.shield(task)
                    except asyncio.CancelledError as error:
                        if caller is not None and caller.cancelling():
                            cancelled = error
                        if task.done():
                            break
                    except Exception as error:
                        log.debug(
                            "Log-debug recovery task wait failed; stopping the wait: %s", type(error).__name__
                        )
                        break
                    else:
                        break
                self._cancelled_tasks.discard(task)
        if self._task in tasks:
            self._task = None
        self._cursor = None
        self._status = self._status.model_copy(update={"state": "stopped"})
        if cancelled is not None:
            raise cancelled
