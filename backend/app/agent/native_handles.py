"""System-wide open-handle count through GetPerformanceInfo; no enumeration, process data or shell."""

import ctypes
import os
import platform as host_platform
from typing import Protocol

# Only the documented system copy; never the application or working directory.
_LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800


class SystemHandleDriver(Protocol):
    @property
    def supported(self) -> bool: ...

    def handle_count(self) -> int: ...


class _PerformanceInformation(ctypes.Structure):
    """PERFORMANCE_INFORMATION: DWORD cb, ten SIZE_T fields, then three DWORD counts.

    Only HandleCount is read. The other members are never copied, returned or logged.
    """

    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("CommitTotal", ctypes.c_size_t),
        ("CommitLimit", ctypes.c_size_t),
        ("CommitPeak", ctypes.c_size_t),
        ("PhysicalTotal", ctypes.c_size_t),
        ("PhysicalAvailable", ctypes.c_size_t),
        ("SystemCache", ctypes.c_size_t),
        ("KernelTotal", ctypes.c_size_t),
        ("KernelPaged", ctypes.c_size_t),
        ("KernelNonpaged", ctypes.c_size_t),
        ("PageSize", ctypes.c_size_t),
        ("HandleCount", ctypes.c_uint32),
        ("ProcessCount", ctypes.c_uint32),
        ("ThreadCount", ctypes.c_uint32),
    ]


# The x64 layout this boundary interprets; a 32-bit interpreter or any other result fails closed.
EXPECTED_SIZE = 104
EXPECTED_OFFSETS = {
    "cb": 0,
    "CommitTotal": 8,
    "CommitLimit": 16,
    "CommitPeak": 24,
    "PhysicalTotal": 32,
    "PhysicalAvailable": 40,
    "SystemCache": 48,
    "KernelTotal": 56,
    "KernelPaged": 64,
    "KernelNonpaged": 72,
    "PageSize": 80,
    "HandleCount": 88,
    "ProcessCount": 92,
    "ThreadCount": 96,
}
EXPECTED_FIELD_SIZES = {"cb": 4, "HandleCount": 4, "PageSize": 8}


def layout_verified(structure: type[ctypes.Structure] = _PerformanceInformation) -> bool:
    return (
        ctypes.sizeof(ctypes.c_size_t) == 8
        and ctypes.sizeof(structure) == EXPECTED_SIZE
        and all(getattr(structure, name).offset == offset for name, offset in EXPECTED_OFFSETS.items())
        and all(getattr(structure, name).size == size for name, size in EXPECTED_FIELD_SIZES.items())
    )


class NativeSystemHandleDriver:
    """Load psapi lazily from System32; constructing a reader does not sample the host.

    Each read is one synchronous GetPerformanceInfo call. Nothing here, nor the Console
    deadline, can interrupt or bound a blocked native call; the agent's single read gate
    only limits concurrent readers.
    """

    def __init__(self, *, platform: str | None = None, machine: str | None = None) -> None:
        system = os.name if platform is None else platform
        architecture = host_platform.machine() if machine is None else machine
        # Only the x64 layout above is interpreted; other architectures are unsupported.
        self._supported = system == "nt" and architecture.upper() == "AMD64"
        self._psapi = None

    @property
    def supported(self) -> bool:
        return self._supported

    def _api(self):
        if not self._supported:
            raise OSError("Native handle count is unavailable.")
        if not layout_verified():
            raise OSError("Native performance information layout is unverified.")
        if self._psapi is None:
            api = ctypes.WinDLL("psapi.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
            api.GetPerformanceInfo.argtypes = [ctypes.POINTER(_PerformanceInformation), ctypes.c_uint32]
            api.GetPerformanceInfo.restype = ctypes.c_int
            self._psapi = api
        return self._psapi

    def handle_count(self) -> int:
        api = self._api()
        info = _PerformanceInformation()
        info.cb = EXPECTED_SIZE
        if not api.GetPerformanceInfo(ctypes.byref(info), EXPECTED_SIZE):
            raise OSError("Native handle count read failed.")
        # The filled buffer must still describe the structure this boundary interprets.
        if info.cb != EXPECTED_SIZE:
            raise OSError("Native performance information size changed.")
        return int(info.HandleCount)
