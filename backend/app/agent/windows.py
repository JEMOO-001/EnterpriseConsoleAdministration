"""Stateful CPU deltas and independent, safe memory/disk/network/disk-latency/handle/restart evidence."""

import math
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePath, PureWindowsPath
from threading import Lock
from typing import Protocol

from pydantic import TypeAdapter

from .disk_latency import DiskLatencyReader
from .handles import SystemHandleReader
from .models import (
    CpuMeasurement,
    DiskLatencyMeasurement,
    DiskMeasurement,
    IssueCode,
    MemoryMeasurement,
    NetworkInterfaceMeasurement,
    OpaqueResourceId,
    RestartIndicatorMeasurement,
    SystemHandleMeasurement,
    WindowsTelemetry,
    issues,
)
from .native_windows import (
    CpuScopeUnavailable,
    NativeLocalVolumeAdmission,
    NativeWindowsMetricsDriver,
    SystemTimes,
    WindowsMetricsDriver,
)
from .network import NetworkInterfaceReader
from .restart_indicators import RestartIndicatorReader


class DiskUsage(Protocol):
    total: int
    used: int
    free: int


@dataclass(frozen=True)
class DiskSource:
    resource_id: str
    root: Path

    def __post_init__(self) -> None:
        TypeAdapter(OpaqueResourceId).validate_python(self.resource_id)
        windows = PureWindowsPath(str(self.root))
        if (
            not self.root.is_absolute()
            or windows.drive.startswith("\\\\")
            or (windows.drive and (len(windows.drive) != 2 or len(windows.parts) != 1))
        ):
            raise ValueError("A configured local absolute disk root is required.")


def _counter(value: object) -> bool:
    return type(value) is int and 0 <= value <= 2**64 - 1


class WindowsMetricsReader:
    def __init__(
        self,
        driver: WindowsMetricsDriver | None = None,
        *,
        disks: tuple[DiskSource, ...] = (),
        disk_usage: Callable[[Path], DiskUsage] = shutil.disk_usage,
        local_volume: Callable[[PurePath], None] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        max_cpu_interval_seconds: float = 120,
        network: NetworkInterfaceReader | None = None,
        disk_latency: DiskLatencyReader | None = None,
        handles: SystemHandleReader | None = None,
        restart_indicators: RestartIndicatorReader | None = None,
    ) -> None:
        if len(disks) > 16 or len({disk.resource_id for disk in disks}) != len(disks):
            raise ValueError("At most sixteen distinct disk references are allowed.")
        if network is not None and (
            not isinstance(network, NetworkInterfaceReader)
            or network.resource_ids & {disk.resource_id for disk in disks}
        ):
            raise ValueError("Disk and network interface references must be distinct.")
        # Latency aliases are a third disjoint namespace: never a disk or network alias.
        if disk_latency is not None and (
            not isinstance(disk_latency, DiskLatencyReader)
            or disk_latency.resource_ids & {disk.resource_id for disk in disks}
            or (network is not None and disk_latency.resource_ids & network.resource_ids)
        ):
            raise ValueError("Disk latency references must be distinct from disk and network references.")
        if handles is not None and not isinstance(handles, SystemHandleReader):
            raise ValueError("A system handle reader is required.")
        if restart_indicators is not None and not isinstance(restart_indicators, RestartIndicatorReader):
            raise ValueError("A restart indicator reader is required.")
        if not math.isfinite(max_cpu_interval_seconds) or not 0 < max_cpu_interval_seconds <= 3600:
            raise ValueError("The CPU interval limit is invalid.")
        self._driver = driver or NativeWindowsMetricsDriver()
        self._disks = disks
        self._disk_usage = disk_usage
        self._local_volume = local_volume if local_volume is not None else NativeLocalVolumeAdmission()
        self._monotonic = monotonic
        self._clock = clock
        self._max_interval = max_cpu_interval_seconds
        self._network = network
        self._disk_latency = disk_latency
        self._handles = handles
        self._restart_indicators = restart_indicators
        self._previous: tuple[SystemTimes, float] | None = None
        self._lock = Lock()

    def read(self) -> WindowsTelemetry:
        with self._lock:
            checked_at = self._clock()
            if not self._driver.supported:
                self._previous = None
                reason = issues(IssueCode.PLATFORM_UNSUPPORTED)
                return WindowsTelemetry(
                    checked_at=checked_at,
                    cpu=CpuMeasurement(completeness="unavailable", issues=reason),
                    memory=MemoryMeasurement(completeness="unavailable", issues=reason),
                    disks=tuple(
                        DiskMeasurement(
                            resource_id=disk.resource_id, completeness="unavailable", issues=reason
                        )
                        for disk in self._disks
                    ),
                    network=self._interfaces(),
                    disk_latency=self._latency(),
                    handles=self._handle_count(),
                    restart_indicators=self._restart(),
                )
            return WindowsTelemetry(
                checked_at=checked_at,
                cpu=self._cpu(),
                memory=self._memory(),
                disks=tuple(self._disk(disk) for disk in self._disks),
                network=self._interfaces(),
                disk_latency=self._latency(),
                handles=self._handle_count(),
                restart_indicators=self._restart(),
            )

    def _interfaces(self) -> tuple[NetworkInterfaceMeasurement, ...]:
        # The network reader owns its native support check and per-interface failures.
        return self._network.read() if self._network is not None else ()

    def _latency(self) -> tuple[DiskLatencyMeasurement, ...]:
        # The latency reader owns its native support check, baselines and per-volume failures.
        return self._disk_latency.read() if self._disk_latency is not None else ()

    def _handle_count(self) -> SystemHandleMeasurement | None:
        # The handle reader owns its native support check and failure; None stays unreported.
        return self._handles.read() if self._handles is not None else None

    def _restart(self) -> RestartIndicatorMeasurement | None:
        # The restart reader owns its native support check and per-check failures; None stays unreported.
        return self._restart_indicators.read() if self._restart_indicators is not None else None

    def _cpu(self) -> CpuMeasurement:
        try:
            sample = self._driver.system_times()
            sampled_at = self._monotonic()
            if (
                not all(_counter(value) for value in (sample.idle, sample.kernel, sample.user))
                or sample.idle > sample.kernel
                or not math.isfinite(sampled_at)
            ):
                self._previous = None
                return CpuMeasurement(completeness="unavailable", issues=issues(IssueCode.INVALID_CPU_SAMPLE))
        except CpuScopeUnavailable:
            self._previous = None
            return CpuMeasurement(completeness="unavailable", issues=issues(IssueCode.CPU_SCOPE_UNSUPPORTED))
        except Exception:
            self._previous = None
            return CpuMeasurement(completeness="unavailable", issues=issues(IssueCode.SOURCE_UNAVAILABLE))
        previous, self._previous = self._previous, (sample, sampled_at)
        if previous is None:
            return CpuMeasurement(completeness="partial", issues=issues(IssueCode.FIRST_CPU_SAMPLE))
        old, old_at = previous
        elapsed = sampled_at - old_at
        if elapsed > self._max_interval:
            return CpuMeasurement(completeness="partial", issues=issues(IssueCode.STALE_CPU_SAMPLE))
        deltas = (sample.idle - old.idle, sample.kernel - old.kernel, sample.user - old.user)
        idle_delta, kernel_delta, user_delta = deltas
        total_delta = kernel_delta + user_delta
        if (
            elapsed <= 0
            or not math.isfinite(elapsed)
            or min(deltas) < 0
            or total_delta <= 0
            or idle_delta > kernel_delta
        ):
            return CpuMeasurement(completeness="partial", issues=issues(IssueCode.INVALID_CPU_SAMPLE))
        return CpuMeasurement(
            completeness="complete",
            utilization_percent=100 * (total_delta - idle_delta) / total_delta,
            window_seconds=elapsed,
        )

    def _memory(self) -> MemoryMeasurement:
        try:
            memory = self._driver.physical_memory()
            if (
                not _counter(memory.total)
                or not _counter(memory.available)
                or memory.total <= 0
                or memory.available > memory.total
            ):
                return MemoryMeasurement(
                    completeness="unavailable", issues=issues(IssueCode.INVALID_MEMORY_SAMPLE)
                )
            return MemoryMeasurement(
                completeness="complete",
                total_bytes=memory.total,
                available_bytes=memory.available,
                used_bytes=memory.total - memory.available,
            )
        except Exception:
            return MemoryMeasurement(completeness="unavailable", issues=issues(IssueCode.SOURCE_UNAVAILABLE))

    def _disk(self, source: DiskSource) -> DiskMeasurement:
        try:
            if PureWindowsPath(str(source.root)).drive:
                self._local_volume(source.root)
            usage = self._disk_usage(source.root)
            if (
                not all(_counter(value) for value in (usage.total, usage.used, usage.free))
                or usage.total <= 0
                or usage.used + usage.free != usage.total
            ):
                return DiskMeasurement(
                    resource_id=source.resource_id,
                    completeness="unavailable",
                    issues=issues(IssueCode.INVALID_DISK_SAMPLE),
                )
            return DiskMeasurement(
                resource_id=source.resource_id,
                completeness="complete",
                total_bytes=usage.total,
                free_bytes=usage.free,
                used_bytes=usage.used,
            )
        except Exception:
            return DiskMeasurement(
                resource_id=source.resource_id,
                completeness="unavailable",
                issues=issues(IssueCode.SOURCE_UNAVAILABLE),
            )
