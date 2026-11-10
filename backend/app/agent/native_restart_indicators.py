"""Fixed local HKLM 64-bit-view presence checks; no contents, type, size, enumeration or shell."""

import ctypes
import os
import platform as host_platform
from enum import Enum
from typing import Protocol

# Only the documented system copy; never the application or working directory.
_LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800
# HKEY_LOCAL_MACHINE is ((HKEY)(ULONG_PTR)((LONG)0x80000002)): sign-extended to pointer width.
HKEY_LOCAL_MACHINE = -0x7FFFFFFE
KEY_QUERY_VALUE = 0x0001
KEY_WOW64_64KEY = 0x0100
# Least documented right for these reads, in the explicit 64-bit view.
ACCESS_MASK = KEY_QUERY_VALUE | KEY_WOW64_64KEY
ERROR_SUCCESS = 0
ERROR_FILE_NOT_FOUND = 2
ERROR_ACCESS_DENIED = 5

# Private fixed locations. They never leave this module: no caller can select a path.
_KEY_CHECKS = {
    "component_servicing": "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Component Based Servicing\\RebootPending",
    "windows_update": "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired",
}
_VALUE_INDICATOR = "delayed_file_operations"
_VALUE_PARENT = "SYSTEM\\CurrentControlSet\\Control\\Session Manager"
_VALUE_NAME = "PendingFileRenameOperations"


class RegistryProbe(Enum):
    """Closed presence outcome; a plain Enum so no string or truthy value can stand in."""

    PRESENT = "present"
    ABSENT = "absent"
    DENIED = "denied"


class RestartIndicatorDriver(Protocol):
    @property
    def supported(self) -> bool: ...

    def probe(self, indicator: str) -> RegistryProbe: ...


def _status(value: object) -> int:
    if type(value) is not int:
        raise OSError("Native restart indicator status is invalid.")
    return value


class NativeRestartIndicatorDriver:
    """Load advapi32 lazily from System32; constructing a reader never touches the registry.

    Each probe is at most one open, one existence-only value query and one close, all
    synchronous. Nothing here, nor the Console deadline, can interrupt a blocked native
    call; the agent's single read gate only limits concurrent readers.
    """

    def __init__(
        self, *, platform: str | None = None, machine: str | None = None, pointer_bytes: int | None = None
    ) -> None:
        system = os.name if platform is None else platform
        architecture = host_platform.machine() if machine is None else machine
        width = ctypes.sizeof(ctypes.c_void_p) if pointer_bytes is None else pointer_bytes
        # The claimed 64-bit view is established only for native x64 Windows with 64-bit pointers.
        self._supported = system == "nt" and architecture.upper() == "AMD64" and width == 8
        self._advapi32 = None

    @property
    def supported(self) -> bool:
        return self._supported

    def _api(self):
        if not self._supported:
            raise OSError("Native restart indicators are unavailable.")
        if self._advapi32 is None:
            api = ctypes.WinDLL("advapi32.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
            # LSTATUS(HKEY, LPCWSTR, DWORD ulOptions, REGSAM, PHKEY)
            api.RegOpenKeyExW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            api.RegOpenKeyExW.restype = ctypes.c_int32
            # LSTATUS(HKEY, LPCWSTR, LPDWORD reserved, LPDWORD type, LPBYTE data, LPDWORD size);
            # every output is passed as NULL, so nothing about the value is copied out.
            api.RegQueryValueExW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
            ]
            api.RegQueryValueExW.restype = ctypes.c_int32
            api.RegCloseKey.argtypes = [ctypes.c_void_p]
            api.RegCloseKey.restype = ctypes.c_int32
            self._advapi32 = api
        return self._advapi32

    @staticmethod
    def _open(api, path: str) -> ctypes.c_void_p | int:
        """Return an open non-null handle, or the fixed failure status of the open."""
        handle = ctypes.c_void_p()
        status = _status(
            api.RegOpenKeyExW(ctypes.c_void_p(HKEY_LOCAL_MACHINE), path, 0, ACCESS_MASK, ctypes.byref(handle))
        )
        if status != ERROR_SUCCESS:
            return status
        if not handle.value:
            raise OSError("Native restart indicator open returned no handle.")
        return handle

    @staticmethod
    def _close(api, handle: ctypes.c_void_p) -> None:
        if _status(api.RegCloseKey(handle)) != ERROR_SUCCESS:
            raise OSError("Native restart indicator close failed.")

    @staticmethod
    def _absence(status: int) -> RegistryProbe:
        if status == ERROR_FILE_NOT_FOUND:
            return RegistryProbe.ABSENT
        if status == ERROR_ACCESS_DENIED:
            return RegistryProbe.DENIED
        raise OSError("Native restart indicator read failed.")

    def probe(self, indicator: str) -> RegistryProbe:
        if indicator not in _KEY_CHECKS and indicator != _VALUE_INDICATOR:
            raise OSError("Unknown fixed restart indicator.")
        api = self._api()
        if indicator in _KEY_CHECKS:
            opened = self._open(api, _KEY_CHECKS[indicator])
            if isinstance(opened, int):
                return self._absence(opened)
            self._close(api, opened)
            return RegistryProbe.PRESENT
        opened = self._open(api, _VALUE_PARENT)
        if isinstance(opened, int):
            # The parent always exists on a functioning host: its absence is unknown, never negative.
            if opened == ERROR_ACCESS_DENIED:
                return RegistryProbe.DENIED
            raise OSError("Native restart indicator parent was not readable.")
        try:
            status = _status(api.RegQueryValueExW(opened, _VALUE_NAME, None, None, None, None))
        finally:
            self._close(api, opened)
        return RegistryProbe.PRESENT if status == ERROR_SUCCESS else self._absence(status)
