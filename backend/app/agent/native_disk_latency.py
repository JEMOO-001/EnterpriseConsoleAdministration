"""Configured local-volume PDH raw latency counters; no enumeration, shell, registry or setting change."""

import ctypes
import os
import platform as host_platform
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import PureWindowsPath
from typing import Protocol

from . import native_pdh
from .native_windows import NativeLocalVolumeAdmission, configure_volume_api

# The shared PDH ABI, kept under this module's earlier names for existing callers and tests.
_LOAD_LIBRARY_SEARCH_SYSTEM32 = native_pdh.LOAD_LIBRARY_SEARCH_SYSTEM32
_ERROR_SUCCESS = native_pdh.ERROR_SUCCESS
_USABLE_STATUS = native_pdh.USABLE_STATUS
_FileTime = native_pdh.FileTime
_PdhRawCounter = native_pdh.PdhRawCounter
# Timer Algorithm Counter Types: PERF_AVERAGE_TIMER, decimal 805438464.
PERF_AVERAGE_TIMER = 0x30020400
COUNTER_NAMES = ("Avg. Disk sec/Read", "Avg. Disk sec/Write")
MAX_VOLUMES = 8
_DRIVE = re.compile(r"[A-Z]:")
_VOLUME_NAME = re.compile(
    r"\\\\\?\\Volume\{[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\}\\"
)


@dataclass(frozen=True)
class VolumeIdentity:
    """Agent-local volume GUID path and NT device name; never exported or shown in repr."""

    volume_name: str = field(repr=False)
    device: str = field(repr=False)


@dataclass(frozen=True)
class AverageTimerSample:
    """One PDH_RAW_COUNTER for a PERF_AVERAGE_TIMER counter.

    ticks is the accumulated elapsed-time numerator (FirstValue), operations the
    accumulated operation base (SecondValue) and time_base the counter frequency.
    timestamp is the raw PDH FILETIME, documented as local time; it is used only
    to check that the provider sample advanced and is never interpreted as UTC.
    """

    ticks: int
    operations: int
    time_base: int
    timestamp: int


@dataclass(frozen=True)
class VolumeLatencyRaw:
    identity: VolumeIdentity = field(repr=False)
    read: AverageTimerSample
    write: AverageTimerSample


class VolumeFault(Enum):
    UNAVAILABLE = "unavailable"
    UNSUPPORTED = "unsupported"
    IDENTITY_CHANGED = "identity_changed"


@dataclass(frozen=True)
class LatencyBatch:
    """collected_at is the agent monotonic time immediately after one PdhCollectQueryData."""

    collected_at: float
    volumes: tuple[VolumeLatencyRaw | VolumeFault, ...]


class DiskLatencyDriver(Protocol):
    @property
    def supported(self) -> bool: ...

    def sample(self, drives: tuple[str, ...]) -> LatencyBatch: ...


# The x64 PDH_RAW_COUNTER layout this boundary interprets; any other result fails closed.
EXPECTED_RAW_SIZE = native_pdh.EXPECTED_RAW_SIZE
EXPECTED_RAW_OFFSETS = dict(native_pdh.EXPECTED_RAW_OFFSETS)


def raw_layout_verified() -> bool:
    # Reads this module's expectations, so a narrowed expectation here still fails closed.
    return native_pdh.layout_matches(EXPECTED_RAW_SIZE, EXPECTED_RAW_OFFSETS)


def counter_path(drive: str, name: str) -> str:
    """A local, language-neutral path built only from a validated drive letter and fixed name."""
    if _DRIVE.fullmatch(drive) is None or name not in COUNTER_NAMES:
        raise ValueError("Configured volume rejected.")
    return f"\\LogicalDisk({drive})\\{name}"


class NativeDiskLatencyDriver:
    """Load pdh/kernel32 lazily from System32; constructing a reader does not sample the host.

    Every native call is synchronous. Nothing here can interrupt a blocked PDH or
    kernel32 call; the caller's existing single read gate bounds blocked workers.
    """

    def __init__(
        self,
        *,
        platform: str | None = None,
        machine: str | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        system = os.name if platform is None else platform
        architecture = host_platform.machine() if machine is None else machine
        # Only the x64 layout above is interpreted; other architectures are unsupported.
        self._supported = system == "nt" and architecture.upper() == "AMD64"
        self._monotonic = monotonic
        self._pdh = None
        self._kernel32 = None

    @property
    def supported(self) -> bool:
        return self._supported

    def _api(self):
        if not self._supported:
            raise OSError("Native disk latency counters are unavailable.")
        if not raw_layout_verified():
            raise OSError("Native disk latency counter layout is unverified.")
        if self._kernel32 is None:
            kernel32 = ctypes.WinDLL("kernel32.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
            configure_volume_api(kernel32)
            kernel32.GetVolumeNameForVolumeMountPointW.argtypes = [
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_uint32,
            ]
            kernel32.GetVolumeNameForVolumeMountPointW.restype = ctypes.c_int
            self._kernel32 = kernel32
        if self._pdh is None:
            pdh = native_pdh.load_system_pdh()
            pdh.PdhGetCounterTimeBase.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int64)]
            pdh.PdhGetCounterTimeBase.restype = ctypes.c_uint32
            self._pdh = pdh
        return self._pdh, self._kernel32

    @staticmethod
    def _identity(kernel32, drive: str) -> VolumeIdentity:
        root = drive + "\\"
        # The existing admission rule: DRIVE_FIXED and a direct \Device\HarddiskVolumeN mapping.
        device = NativeLocalVolumeAdmission(kernel32).device(PureWindowsPath(root))
        name = ctypes.create_unicode_buffer(50)  # Documented sufficient size for a volume GUID path.
        if not kernel32.GetVolumeNameForVolumeMountPointW(root, name, len(name)):
            raise OSError("Configured volume identity was not read.")
        if _VOLUME_NAME.fullmatch(name.value) is None:
            raise OSError("Configured volume identity was rejected.")
        return VolumeIdentity(name.value.lower(), device)

    def sample(self, drives: tuple[str, ...]) -> LatencyBatch:
        if (
            not isinstance(drives, tuple)
            or len(drives) > MAX_VOLUMES
            or not all(type(drive) is str and _DRIVE.fullmatch(drive) for drive in drives)
            or len(set(drives)) != len(drives)
        ):
            raise OSError("Configured volumes rejected.")
        pdh, kernel32 = self._api()
        results: list[VolumeLatencyRaw | VolumeFault] = [VolumeFault.UNAVAILABLE] * len(drives)
        before: dict[int, VolumeIdentity] = {}
        for index, drive in enumerate(drives):
            try:
                before[index] = self._identity(kernel32, drive)
            except Exception:
                continue  # Not admitted: no counter is added for this volume.
        query = ctypes.c_void_p()
        if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != _ERROR_SUCCESS or not query.value:
            raise OSError("Native disk latency query was not opened.")
        try:
            counters: dict[int, tuple[ctypes.c_void_p, ...]] = {}
            for index in before:
                handles = []
                for name in COUNTER_NAMES:
                    counter = ctypes.c_void_p()
                    status = pdh.PdhAddEnglishCounterW(
                        query, counter_path(drives[index], name), 0, ctypes.byref(counter)
                    )
                    if status != _ERROR_SUCCESS or not counter.value:
                        break
                    handles.append(counter)
                else:
                    counters[index] = tuple(handles)
            if not counters:
                return LatencyBatch(self._monotonic(), tuple(results))
            if pdh.PdhCollectQueryData(query) != _ERROR_SUCCESS:
                raise OSError("Native disk latency counters were not collected.")
            collected_at = self._monotonic()
            for index, handles in counters.items():
                results[index] = self._volume(pdh, kernel32, drives[index], before[index], handles)
            return LatencyBatch(collected_at, tuple(results))
        finally:
            # Closing the query also releases every counter added to it.
            pdh.PdhCloseQuery(query)

    def _volume(self, pdh, kernel32, drive, before, handles) -> VolumeLatencyRaw | VolumeFault:
        samples = []
        for handle in handles:
            counter_type, raw = ctypes.c_uint32(0), _PdhRawCounter()
            # Function success alone does not prove the instance exists; CStatus must be usable.
            if (
                pdh.PdhGetRawCounterValue(handle, ctypes.byref(counter_type), ctypes.byref(raw))
                != _ERROR_SUCCESS
                or raw.CStatus not in _USABLE_STATUS
            ):
                return VolumeFault.UNAVAILABLE
            if counter_type.value != PERF_AVERAGE_TIMER:
                return VolumeFault.UNSUPPORTED
            base = ctypes.c_int64(0)
            if pdh.PdhGetCounterTimeBase(handle, ctypes.byref(base)) != _ERROR_SUCCESS:
                return VolumeFault.UNAVAILABLE
            samples.append(
                AverageTimerSample(raw.FirstValue, raw.SecondValue, base.value, raw.TimeStamp.ticks())
            )
        try:
            after = self._identity(kernel32, drive)
        except Exception:
            return VolumeFault.UNAVAILABLE
        if after != before:
            return VolumeFault.IDENTITY_CHANGED
        return VolumeLatencyRaw(before, *samples)
