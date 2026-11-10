"""Small native Win32 driver, with no shell, process listing or host metadata."""

import ctypes
import os
from dataclasses import dataclass
from pathlib import PurePath, PureWindowsPath
from typing import Protocol


@dataclass(frozen=True)
class SystemTimes:
    idle: int
    kernel: int
    user: int


@dataclass(frozen=True)
class PhysicalMemory:
    total: int
    available: int


class WindowsMetricsDriver(Protocol):
    @property
    def supported(self) -> bool: ...

    def system_times(self) -> SystemTimes: ...

    def physical_memory(self) -> PhysicalMemory: ...


class CpuScopeUnavailable(OSError):
    """GetSystemTimes cannot establish whole-host counters across processor groups."""


def configure_volume_api(api) -> None:
    """Declare the two kernel32 signatures used by local volume admission."""
    api.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
    api.GetDriveTypeW.restype = ctypes.c_uint32
    api.QueryDosDeviceW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    api.QueryDosDeviceW.restype = ctypes.c_uint32


class NativeLocalVolumeAdmission:
    """Admit fixed Windows volumes, excluding network drives and redirected drive aliases."""

    def __init__(self, kernel32=None) -> None:
        # An injected library must already be configured with configure_volume_api.
        self._kernel32 = kernel32

    def _api(self):
        if self._kernel32 is None:
            api = ctypes.WinDLL("kernel32", use_last_error=True)
            configure_volume_api(api)
            self._kernel32 = api
        return self._kernel32

    def __call__(self, root: PurePath) -> None:
        self.device(root)

    def device(self, root: PurePath) -> str:
        """Return the admitted native volume device name; callers keep it agent-local."""
        path = PureWindowsPath(str(root))
        if (
            not path.is_absolute()
            or len(path.drive) != 2
            or path.drive[1] != ":"
            or not path.drive[0].isascii()
            or not path.drive[0].isalpha()
        ):
            raise OSError("Configured local volume rejected.")
        api = self._api()
        if api.GetDriveTypeW(path.anchor) != 3:  # DRIVE_FIXED only.
            raise OSError("Configured local volume rejected.")
        # A SUBST/device alias can hide a descendant reparse point even when its
        # reported drive type is fixed. Admit only a direct native volume mapping.
        mapping = ctypes.create_unicode_buffer(32_768)
        written = api.QueryDosDeviceW(path.drive, mapping, len(mapping))
        if not 0 < written <= len(mapping):
            raise OSError("Configured local volume rejected.")
        prefix = "\\Device\\HarddiskVolume"
        suffix = mapping.value.removeprefix(prefix)
        if not mapping.value.startswith(prefix) or not suffix.isascii() or not suffix.isdecimal():
            raise OSError("Configured local volume rejected.")
        return mapping.value


class _FileTime(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]

    def ticks(self) -> int:
        return (self.high << 32) | self.low


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32),
        ("load", ctypes.c_uint32),
        ("total_physical", ctypes.c_uint64),
        ("available_physical", ctypes.c_uint64),
        ("total_page_file", ctypes.c_uint64),
        ("available_page_file", ctypes.c_uint64),
        ("total_virtual", ctypes.c_uint64),
        ("available_virtual", ctypes.c_uint64),
        ("available_extended_virtual", ctypes.c_uint64),
    ]


class NativeWindowsMetricsDriver:
    """Load native APIs lazily; constructing a reader does not sample the host."""

    def __init__(self, *, platform: str | None = None) -> None:
        self._supported = (os.name if platform is None else platform) == "nt"
        self._kernel32 = None

    @property
    def supported(self) -> bool:
        return self._supported

    def _api(self):
        if not self._supported:
            raise OSError("Native Windows metrics are unavailable.")
        if self._kernel32 is None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetSystemTimes.argtypes = [ctypes.POINTER(_FileTime)] * 3
            kernel32.GetSystemTimes.restype = ctypes.c_int
            kernel32.GetActiveProcessorGroupCount.argtypes = []
            kernel32.GetActiveProcessorGroupCount.restype = ctypes.c_uint16
            kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MemoryStatus)]
            kernel32.GlobalMemoryStatusEx.restype = ctypes.c_int
            self._kernel32 = kernel32
        return self._kernel32

    def system_times(self) -> SystemTimes:
        api = self._api()
        self._require_single_group(api)
        idle, kernel, user = _FileTime(), _FileTime(), _FileTime()
        if not api.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            raise OSError("Native CPU read failed.")
        self._require_single_group(api)
        return SystemTimes(idle.ticks(), kernel.ticks(), user.ticks())

    @staticmethod
    def _require_single_group(api) -> None:
        groups = api.GetActiveProcessorGroupCount()
        if groups > 1:
            raise CpuScopeUnavailable("CPU counters do not cover the whole host.")
        if groups != 1:
            raise OSError("Native CPU scope read failed.")

    def physical_memory(self) -> PhysicalMemory:
        status = _MemoryStatus()
        status.length = ctypes.sizeof(status)
        if not self._api().GlobalMemoryStatusEx(ctypes.byref(status)):
            raise OSError("Native memory read failed.")
        return PhysicalMemory(status.total_physical, status.available_physical)
