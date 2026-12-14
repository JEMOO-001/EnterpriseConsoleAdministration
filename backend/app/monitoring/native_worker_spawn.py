"""Own pending native-worker startup without awaiting uncapped asyncio creation cleanup."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress

STARTUP_UNCONFIRMED = "The native metric worker creation or exit could not be confirmed."
EXIT_UNCONFIRMED = "The pending native metric worker exit could not be confirmed."
cleanup_log = logging.getLogger("enterprise_console.database")
WorkerSpawn = Callable[[], Awaitable[asyncio.subprocess.Process]]


class NativeWorkerSpawnUnconfirmed(TimeoutError):
    """Startup is unresolved; the caller stopped while the owner retains pending cleanup."""

    def __init__(self):
        super().__init__(STARTUP_UNCONFIRMED)


class NativeWorkerStarter:
    """Own only a prepared credential-free spawn and its deferred kill/reap.

    Cancelling asyncio subprocess creation can enter an untimed transport wait on Windows.
    This owner leaves creation running, stops the caller at its deadline and quarantines
    new starts until a late child can be killed and reaped. It cannot preempt synchronous
    OS process creation or tie a child's lifetime to an OS crash.
    """

    def __init__(self, spawn: WorkerSpawn, *, reap_seconds: float = 1.0):
        self._spawn, self._reap_seconds = spawn, reap_seconds
        self._starts: set[asyncio.Task[asyncio.subprocess.Process]] = set()
        self._abandoned: set[asyncio.Task[asyncio.subprocess.Process]] = set()
        self._cleanup: set[asyncio.Task[None]] = set()
        self._unreaped: set[asyncio.subprocess.Process] = set()
        self._failed_cleanup = False

    @property
    def quarantined(self) -> bool:
        return bool(self._abandoned) or self._failed_cleanup

    @property
    def pending_cleanup(self) -> int:
        return len(self._abandoned)

    @property
    def unconfirmed_processes(self) -> int:
        return sum(process.returncode is None for process in self._unreaped)

    async def start(self, *, seconds: float) -> asyncio.subprocess.Process:
        if self.quarantined:
            raise NativeWorkerSpawnUnconfirmed()
        start = asyncio.create_task(self._spawn(), name="native-metric-worker-start")
        self._starts.add(start)
        try:
            # wait() does not cancel the spawn task on timeout or caller cancellation.
            done, _ = await asyncio.wait({start}, timeout=max(0.0, seconds))
        except BaseException:
            self._abandon(start)
            raise
        if not done:
            self._abandon(start)
            raise NativeWorkerSpawnUnconfirmed()
        self._starts.discard(start)
        return start.result()

    def _abandon(self, start: asyncio.Task[asyncio.subprocess.Process]) -> None:
        self._abandoned.add(start)
        cleanup_log.warning("%s", STARTUP_UNCONFIRMED)
        if start.done():
            self._finish_start(start)
        else:
            start.add_done_callback(self._finish_start)

    def _finish_start(self, start: asyncio.Task[asyncio.subprocess.Process]) -> None:
        try:
            process = start.result()
        except BaseException:
            # No process handle was delivered: keep further starts quarantined and report safely.
            self._failed_cleanup = True
            self._starts.discard(start)
            self._abandoned.discard(start)
            cleanup_log.warning("%s", STARTUP_UNCONFIRMED)
            return
        self._unreaped.add(process)
        with suppress(Exception):
            process.stdin.close()
        if process.returncode is None:
            # A late child is killed synchronously before any cancellation-sensitive wait.
            with suppress(OSError):
                process.kill()
        cleanup = asyncio.create_task(self._reap(start, process), name="native-metric-worker-startup-reap")
        self._cleanup.add(cleanup)
        cleanup.add_done_callback(self._finish_cleanup)

    async def _reap(
        self, start: asyncio.Task[asyncio.subprocess.Process], process: asyncio.subprocess.Process
    ) -> None:
        deadline = asyncio.get_running_loop().time() + self._reap_seconds
        while process.returncode is None and asyncio.get_running_loop().time() < deadline:
            try:
                async with asyncio.timeout_at(deadline):
                    await process.wait()
            except TimeoutError:
                break
            except asyncio.CancelledError:
                continue
            except Exception as error:
                cleanup_log.debug("Worker reap failed: %s", type(error).__name__)
                break
        if process.returncode is None:
            self._failed_cleanup = True
            cleanup_log.warning("%s", EXIT_UNCONFIRMED)
        else:
            self._unreaped.discard(process)
        self._starts.discard(start)
        self._abandoned.discard(start)

    def _finish_cleanup(self, cleanup: asyncio.Task[None]) -> None:
        self._cleanup.discard(cleanup)
        try:
            cleanup.result()
        except BaseException:
            self._failed_cleanup = True
            cleanup_log.warning("%s", EXIT_UNCONFIRMED)
