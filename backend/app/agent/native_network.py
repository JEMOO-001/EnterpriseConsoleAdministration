"""Configured single-interface Win32 counter reads; no enumeration, shell or native identity output."""

import ctypes
import os
import platform as host_platform
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

# Only the documented system copy; never the application or working directory.
_LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800
_IF_TYPE_SOFTWARE_LOOPBACK = 24
_NO_ERROR = 0


@dataclass(frozen=True)
class InterfaceCounters:
    received_bytes: int
    sent_bytes: int
    receive_error_packets: int
    transmit_error_packets: int
    receive_discard_packets: int
    transmit_discard_packets: int


class NetworkInterfaceDriver(Protocol):
    @property
    def supported(self) -> bool: ...

    def interface_counters(self, interface: UUID) -> InterfaceCounters: ...


class NetworkInterfaceUnsupported(OSError):
    """The configured interface type does not maintain usable counters."""


class InterfaceIdentityMismatch(OSError):
    """The native row does not belong to the configured interface."""


class _Guid(ctypes.Structure):
    _fields_ = [
        ("data1", ctypes.c_uint32),
        ("data2", ctypes.c_uint16),
        ("data3", ctypes.c_uint16),
        ("data4", ctypes.c_uint8 * 8),
    ]


_WideString = ctypes.c_uint16 * 257  # WCHAR[IF_MAX_STRING_SIZE + 1]; WCHAR is 16-bit on Windows.
_PhysicalAddress = ctypes.c_uint8 * 32  # IF_MAX_PHYS_ADDRESS_LENGTH


class _MibIfRow2(ctypes.Structure):
    """MIB_IF_ROW2 with explicit fixed-width members; enums are 32-bit."""

    _fields_ = [
        ("InterfaceLuid", ctypes.c_uint64),
        ("InterfaceIndex", ctypes.c_uint32),
        ("InterfaceGuid", _Guid),
        ("Alias", _WideString),
        ("Description", _WideString),
        ("PhysicalAddressLength", ctypes.c_uint32),
        ("PhysicalAddress", _PhysicalAddress),
        ("PermanentPhysicalAddress", _PhysicalAddress),
        ("Mtu", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
        ("TunnelType", ctypes.c_int32),
        ("MediaType", ctypes.c_int32),
        ("PhysicalMediumType", ctypes.c_int32),
        ("AccessType", ctypes.c_int32),
        ("DirectionType", ctypes.c_int32),
        ("InterfaceAndOperStatusFlags", ctypes.c_uint8),  # Eight BOOLEAN bit-fields.
        ("OperStatus", ctypes.c_int32),
        ("AdminStatus", ctypes.c_int32),
        ("MediaConnectState", ctypes.c_int32),
        ("NetworkGuid", _Guid),
        ("ConnectionType", ctypes.c_int32),
        ("TransmitLinkSpeed", ctypes.c_uint64),
        ("ReceiveLinkSpeed", ctypes.c_uint64),
        ("InOctets", ctypes.c_uint64),
        ("InUcastPkts", ctypes.c_uint64),
        ("InNUcastPkts", ctypes.c_uint64),
        ("InDiscards", ctypes.c_uint64),
        ("InErrors", ctypes.c_uint64),
        ("InUnknownProtos", ctypes.c_uint64),
        ("InUcastOctets", ctypes.c_uint64),
        ("InMulticastOctets", ctypes.c_uint64),
        ("InBroadcastOctets", ctypes.c_uint64),
        ("OutOctets", ctypes.c_uint64),
        ("OutUcastPkts", ctypes.c_uint64),
        ("OutNUcastPkts", ctypes.c_uint64),
        ("OutDiscards", ctypes.c_uint64),
        ("OutErrors", ctypes.c_uint64),
        ("OutUcastOctets", ctypes.c_uint64),
        ("OutMulticastOctets", ctypes.c_uint64),
        ("OutBroadcastOctets", ctypes.c_uint64),
        ("OutQLen", ctypes.c_uint64),
    ]


# The x64 Windows layout this boundary interprets; any other result fails closed.
EXPECTED_ROW_SIZE = 1352
EXPECTED_OFFSETS = {
    "InterfaceLuid": 0,
    "InterfaceGuid": 12,
    "Alias": 28,
    "Description": 542,
    "PhysicalAddressLength": 1056,
    "Type": 1128,
    "InterfaceAndOperStatusFlags": 1152,
    "OperStatus": 1156,
    "NetworkGuid": 1168,
    "TransmitLinkSpeed": 1192,
    "InOctets": 1208,
    "InDiscards": 1232,
    "InErrors": 1240,
    "OutOctets": 1280,
    "OutDiscards": 1304,
    "OutErrors": 1312,
    "OutQLen": 1344,
}


def row_layout_verified() -> bool:
    return (
        ctypes.sizeof(_Guid) == 16
        and ctypes.sizeof(_MibIfRow2) == EXPECTED_ROW_SIZE
        and all(getattr(_MibIfRow2, name).offset == offset for name, offset in EXPECTED_OFFSETS.items())
    )


class NativeNetworkInterfaceDriver:
    """Load iphlpapi lazily; constructing a reader does not sample the host."""

    def __init__(self, *, platform: str | None = None, machine: str | None = None) -> None:
        system = os.name if platform is None else platform
        architecture = host_platform.machine() if machine is None else machine
        # Only the x64 ABI layout above is interpreted; other architectures are unsupported.
        self._supported = system == "nt" and architecture.upper() == "AMD64"
        self._iphlpapi = None

    @property
    def supported(self) -> bool:
        return self._supported

    def _api(self):
        if not self._supported:
            raise OSError("Native network counters are unavailable.")
        if not row_layout_verified():
            raise OSError("Native network row layout is unverified.")
        if self._iphlpapi is None:
            api = ctypes.WinDLL("iphlpapi.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
            api.ConvertInterfaceGuidToLuid.argtypes = [ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_uint64)]
            api.ConvertInterfaceGuidToLuid.restype = ctypes.c_uint32
            api.GetIfEntry2.argtypes = [ctypes.POINTER(_MibIfRow2)]
            api.GetIfEntry2.restype = ctypes.c_uint32
            self._iphlpapi = api
        return self._iphlpapi

    def interface_counters(self, interface: UUID) -> InterfaceCounters:
        if not isinstance(interface, UUID):
            raise OSError("A configured interface is required.")
        api = self._api()
        guid = _Guid.from_buffer_copy(interface.bytes_le)
        luid = ctypes.c_uint64(0)
        # The LUID is resolved on every read; no native identity is cached or returned.
        if api.ConvertInterfaceGuidToLuid(ctypes.byref(guid), ctypes.byref(luid)) != _NO_ERROR:
            raise OSError("Configured interface was not resolved.")
        row = _MibIfRow2()
        row.InterfaceLuid = luid.value
        if api.GetIfEntry2(ctypes.byref(row)) != _NO_ERROR:
            raise OSError("Configured interface counters were not read.")
        if row.InterfaceLuid != luid.value or bytes(row.InterfaceGuid) != interface.bytes_le:
            raise InterfaceIdentityMismatch("Native interface identity changed.")
        if row.Type == _IF_TYPE_SOFTWARE_LOOPBACK:
            raise NetworkInterfaceUnsupported("Configured interface type is unsupported.")
        return InterfaceCounters(
            received_bytes=row.InOctets,
            sent_bytes=row.OutOctets,
            receive_error_packets=row.InErrors,
            transmit_error_packets=row.OutErrors,
            receive_discard_packets=row.InDiscards,
            transmit_discard_packets=row.OutDiscards,
        )
