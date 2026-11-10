"""Configured local-volume latency from two native raw samples; private per-alias baselines only."""

import math
import re
from dataclasses import dataclass, field
from threading import Lock

from pydantic import TypeAdapter, ValidationError

from .models import MAX_DISK_LATENCY_MS, DiskLatencyMeasurement, IssueCode, OpaqueResourceId, issues
from .native_disk_latency import (
    AverageTimerSample,
    DiskLatencyDriver,
    LatencyBatch,
    NativeDiskLatencyDriver,
    VolumeFault,
    VolumeIdentity,
    VolumeLatencyRaw,
)

# Microsoft documents one second as the minimum interval between samples.
MIN_INTERVAL_SECONDS = 1.0
_I64_MAX = 2**63 - 1
_DRIVE = re.compile(r"[A-Za-z]:[\\/]?")
_FAULTS = {
    VolumeFault.UNAVAILABLE: IssueCode.SOURCE_UNAVAILABLE,
    VolumeFault.UNSUPPORTED: IssueCode.DISK_LATENCY_UNSUPPORTED,
    VolumeFault.IDENTITY_CHANGED: IssueCode.VOLUME_IDENTITY_CHANGED,
}


def _opaque_alias(value: str) -> bool:
    # The validation error embeds its input, so only a boolean leaves this helper; the
    # caller raises a fixed error with no rejected value or exception chain attached.
    try:
        TypeAdapter(OpaqueResourceId).validate_python(value, strict=True)
    except ValidationError:
        return False
    return True


@dataclass(frozen=True)
class DiskLatencySource:
    """An opaque exported alias for one backend-only local drive selector such as ``D:``."""

    resource_id: str
    drive: str = field(repr=False)

    def __post_init__(self) -> None:
        # Exactly str values: no bytes or subclass coercion. Errors never echo the drive.
        if type(self.resource_id) is not str or not _opaque_alias(self.resource_id):
            raise ValueError("A configured opaque disk latency alias is required.")
        if type(self.drive) is not str or not self.drive.isascii() or _DRIVE.fullmatch(self.drive) is None:
            raise ValueError("A configured local drive selector is required.")
        object.__setattr__(self, "drive", self.drive[0].upper() + ":")


@dataclass(frozen=True)
class _Baseline:
    identity: VolumeIdentity = field(repr=False)
    read: AverageTimerSample
    write: AverageTimerSample
    collected_at: float


def _raw_value(value: object) -> bool:
    return type(value) is int and 0 <= value <= _I64_MAX


def _valid_sample(sample: object) -> bool:
    return (
        isinstance(sample, AverageTimerSample)
        and _raw_value(sample.ticks)
        and _raw_value(sample.operations)
        and _raw_value(sample.time_base)
        and sample.time_base > 0
        and type(sample.timestamp) is int
        and 0 < sample.timestamp <= 2**64 - 1
    )


def _valid_raw(entry: VolumeLatencyRaw) -> bool:
    identity = entry.identity
    return (
        isinstance(identity, VolumeIdentity)
        and type(identity.volume_name) is str
        and type(identity.device) is str
        and bool(identity.volume_name)
        and bool(identity.device)
        and _valid_sample(entry.read)
        and _valid_sample(entry.write)
        # Both counters come from one collection; a split provider sample is incoherent.
        and entry.read.timestamp == entry.write.timestamp
    )


class DiskLatencyReader:
    MAX_VOLUMES = 8

    def __init__(
        self,
        sources: tuple[DiskLatencySource, ...] = (),
        driver: DiskLatencyDriver | None = None,
        *,
        max_interval_seconds: float = 120,
    ) -> None:
        if (
            not isinstance(sources, tuple)
            or not all(isinstance(source, DiskLatencySource) for source in sources)
            or len(sources) > self.MAX_VOLUMES
            or len({source.resource_id for source in sources}) != len(sources)
            or len({source.drive for source in sources}) != len(sources)
        ):
            raise ValueError("At most eight distinct configured disk latency volumes are allowed.")
        if (
            type(max_interval_seconds) not in (int, float)
            or not math.isfinite(max_interval_seconds)
            or not MIN_INTERVAL_SECONDS < max_interval_seconds <= 3600
        ):
            raise ValueError("The disk latency interval limit is invalid.")
        self._sources = sources
        self._driver = driver or NativeDiskLatencyDriver()
        self._max_interval = float(max_interval_seconds)
        self._baselines: dict[str, _Baseline] = {}
        self._lock = Lock()

    @property
    def resource_ids(self) -> frozenset[str]:
        return frozenset(source.resource_id for source in self._sources)

    def read(self) -> tuple[DiskLatencyMeasurement, ...]:
        if not self._sources:
            return ()
        with self._lock:
            if not self._driver.supported:
                return self._all_unavailable(IssueCode.PLATFORM_UNSUPPORTED)
            try:
                batch = self._driver.sample(tuple(source.drive for source in self._sources))
            except Exception:
                return self._all_unavailable(IssueCode.SOURCE_UNAVAILABLE)
            if (
                not isinstance(batch, LatencyBatch)
                or type(batch.collected_at) is not float
                or not math.isfinite(batch.collected_at)
                or not isinstance(batch.volumes, tuple)
                or len(batch.volumes) != len(self._sources)
            ):
                return self._all_unavailable(IssueCode.INVALID_DISK_LATENCY_SAMPLE)
            return tuple(
                self._volume(source, entry, batch.collected_at)
                for source, entry in zip(self._sources, batch.volumes, strict=True)
            )

    def _all_unavailable(self, code: IssueCode) -> tuple[DiskLatencyMeasurement, ...]:
        # A failed batch cannot bind continuity for any volume.
        self._baselines.clear()
        return tuple(self._unavailable(source, code) for source in self._sources)

    @staticmethod
    def _unavailable(source: DiskLatencySource, code: IssueCode) -> DiskLatencyMeasurement:
        return DiskLatencyMeasurement(
            resource_id=source.resource_id, completeness="unavailable", issues=issues(code)
        )

    @staticmethod
    def _baseline_only(source: DiskLatencySource, code: IssueCode) -> DiskLatencyMeasurement:
        return DiskLatencyMeasurement(
            resource_id=source.resource_id, completeness="partial", issues=issues(code)
        )

    def _volume(self, source: DiskLatencySource, entry: object, now: float) -> DiskLatencyMeasurement:
        alias = source.resource_id
        if isinstance(entry, VolumeFault):
            self._baselines.pop(alias, None)
            return self._unavailable(source, _FAULTS[entry])
        if not isinstance(entry, VolumeLatencyRaw) or not _valid_raw(entry):
            self._baselines.pop(alias, None)
            return self._unavailable(source, IssueCode.INVALID_DISK_LATENCY_SAMPLE)
        current = _Baseline(entry.identity, entry.read, entry.write, now)
        previous = self._baselines.get(alias)
        if previous is None:
            self._baselines[alias] = current
            return self._baseline_only(source, IssueCode.FIRST_DISK_LATENCY_SAMPLE)
        elapsed = now - previous.collected_at
        if not math.isfinite(elapsed) or elapsed <= 0:
            # Nonpositive or backwards timing is not usable evidence for either sample.
            self._baselines.pop(alias, None)
            return self._unavailable(source, IssueCode.INVALID_DISK_LATENCY_SAMPLE)
        if (
            current.identity != previous.identity
            or current.read.time_base != previous.read.time_base
            or current.write.time_base != previous.write.time_base
        ):
            self._baselines[alias] = current
            return self._baseline_only(source, IssueCode.VOLUME_IDENTITY_CHANGED)
        if elapsed > self._max_interval:
            self._baselines[alias] = current
            return self._baseline_only(source, IssueCode.STALE_DISK_LATENCY_SAMPLE)
        deltas = []
        for old, new in ((previous.read, current.read), (previous.write, current.write)):
            ticks, operations = new.ticks - old.ticks, new.operations - old.operations
            if ticks < 0 or operations < 0 or (ticks > 0 and operations == 0):
                self._baselines[alias] = current
                return self._baseline_only(source, IssueCode.DISK_LATENCY_COUNTER_RESET)
            deltas.append((ticks, operations, new.time_base))
        if current.read.timestamp <= previous.read.timestamp:
            # The provider sample did not advance although agent time did.
            self._baselines[alias] = current
            return self._baseline_only(source, IssueCode.DISK_LATENCY_TIMING_INCOHERENT)
        if elapsed < MIN_INTERVAL_SECONDS:
            # The earlier validated baseline stays usable for a later, longer window.
            return self._baseline_only(source, IssueCode.SHORT_DISK_LATENCY_INTERVAL)
        latencies = []
        for ticks, operations, time_base in deltas:
            if operations == 0:
                latencies.append(None)
                continue
            # Real division of exact integers: delta numerator / frequency / delta base, in ms.
            latency = (ticks * 1000) / (time_base * operations)
            if not math.isfinite(latency) or latency > MAX_DISK_LATENCY_MS or (ticks > 0 and latency <= 0):
                self._baselines.pop(alias, None)
                return self._unavailable(source, IssueCode.INVALID_DISK_LATENCY_SAMPLE)
            latencies.append(latency)
        self._baselines[alias] = current
        (_, reads, _), (_, writes, _) = deltas
        idle = [
            code
            for count, code in (
                (reads, IssueCode.NO_COMPLETED_READS),
                (writes, IssueCode.NO_COMPLETED_WRITES),
            )
            if count == 0
        ]
        return DiskLatencyMeasurement(
            resource_id=alias,
            completeness="partial" if idle else "complete",
            issues=issues(*idle),
            window_seconds=elapsed,
            completed_reads=str(reads),
            completed_writes=str(writes),
            read_latency_ms=latencies[0],
            write_latency_ms=latencies[1],
        )
