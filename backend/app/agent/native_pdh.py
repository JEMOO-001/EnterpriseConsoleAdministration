"""Shared x64 PDH raw-counter ABI for the fixed local counter drivers; not a query executor."""

import ctypes

# Only the documented system copies; never the application or working directory.
LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800
ERROR_SUCCESS = 0
# PDH_CSTATUS_VALID_DATA and PDH_CSTATUS_NEW_DATA; every other status is unusable.
USABLE_STATUS = frozenset({0x00000000, 0x00000001})


class FileTime(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]

    def ticks(self) -> int:
        return (self.high << 32) | self.low


class PdhRawCounter(ctypes.Structure):
    _fields_ = [
        ("CStatus", ctypes.c_uint32),
        ("TimeStamp", FileTime),
        ("FirstValue", ctypes.c_int64),
        ("SecondValue", ctypes.c_int64),
        ("MultiCount", ctypes.c_uint32),
    ]


# The x64 PDH_RAW_COUNTER layout these drivers interpret; any other result fails closed.
EXPECTED_RAW_SIZE = 40
EXPECTED_RAW_OFFSETS = {"CStatus": 0, "TimeStamp": 4, "FirstValue": 16, "SecondValue": 24, "MultiCount": 32}


def layout_matches(size: int, offsets: dict[str, int]) -> bool:
    return ctypes.sizeof(PdhRawCounter) == size and all(
        getattr(PdhRawCounter, name).offset == offset for name, offset in offsets.items()
    )


def raw_layout_verified() -> bool:
    return layout_matches(EXPECTED_RAW_SIZE, EXPECTED_RAW_OFFSETS)


def configure_raw_pdh(pdh) -> None:
    """Signatures of the query calls both drivers make; each driver loads its own WinDLL instance."""
    handle = ctypes.POINTER(ctypes.c_void_p)
    pdh.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_size_t, handle]
    pdh.PdhOpenQueryW.restype = ctypes.c_uint32
    pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_size_t, handle]
    pdh.PdhAddEnglishCounterW.restype = ctypes.c_uint32
    pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
    pdh.PdhCollectQueryData.restype = ctypes.c_uint32
    pdh.PdhGetRawCounterValue.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(PdhRawCounter),
    ]
    pdh.PdhGetRawCounterValue.restype = ctypes.c_uint32
    pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
    pdh.PdhCloseQuery.restype = ctypes.c_uint32


def load_system_pdh():
    """Load pdh.dll from System32 only, with the shared signatures; called lazily by a driver."""
    pdh = ctypes.WinDLL("pdh.dll", winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
    configure_raw_pdh(pdh)
    return pdh
