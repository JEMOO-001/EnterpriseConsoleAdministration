"""Configured network counters through a synthetic native boundary; no host DLL or interface is touched."""

import ctypes
import json
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.agent import (
    DiskSource,
    InterfaceCounters,
    LocalAgentReader,
    NativeNetworkInterfaceDriver,
    NativeWindowsMetricsDriver,
    NetworkInterfaceReader,
    NetworkInterfaceSource,
    PhysicalMemory,
    SystemTimes,
    WindowsMetricsReader,
    create_agent_app,
    native_network,
)
from app.agent.models import IssueCode, NetworkInterfaceMeasurement, WindowsTelemetry
from app.agent.native_network import (
    InterfaceIdentityMismatch,
    NetworkInterfaceUnsupported,
    _Guid,
    _MibIfRow2,
    row_layout_verified,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime

CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
KEY = "synthetic-agent-read-key-00000000000000000000"
GUID = UUID("0f1e2d3c-4b5a-4968-8778-a1b2c3d4e5f6")
OTHER_GUID = UUID("1f1e2d3c-4b5a-4968-8778-a1b2c3d4e5f6")
LUID = 0x0006_0000_0123_4567
MAX = 2**64 - 1
SENTINEL = "PRIVATE-NIC-ALIAS-DESCRIPTION-SENTINEL"
MAC = bytes((0x02, 0xAB, 0xCD, 0xEF, 0x12, 0x34))
NATIVE_PRIVATE = (SENTINEL, str(GUID), str(GUID).upper(), str(LUID), hex(LUID), MAC.hex())
Usage = namedtuple("Usage", "total used free")


class SyntheticIpHelperApi:
    """Mimics only the two documented calls, filling private native fields with sentinels."""

    def __init__(
        self,
        *,
        convert_status=0,
        entry_status=0,
        returned_luid=None,
        returned_guid=None,
        interface_type=6,
        counters=(MAX, 0, 3, 4, 5, 2**53 + 1),
    ):
        self.convert_status, self.entry_status = convert_status, entry_status
        self.returned_luid, self.returned_guid = returned_luid, returned_guid
        self.interface_type, self.counters = interface_type, counters
        self.calls = []

    def ConvertInterfaceGuidToLuid(self, guid, luid):
        self.calls.append(("convert", bytes(ctypes.cast(guid, ctypes.POINTER(_Guid)).contents)))
        ctypes.cast(luid, ctypes.POINTER(ctypes.c_uint64)).contents.value = LUID
        return self.convert_status

    def GetIfEntry2(self, pointer):
        row = ctypes.cast(pointer, ctypes.POINTER(_MibIfRow2)).contents
        self.calls.append(("entry", row.InterfaceLuid))
        guid = self.returned_guid or GUID
        row.InterfaceLuid = LUID if self.returned_luid is None else self.returned_luid
        ctypes.memmove(ctypes.byref(row.InterfaceGuid), guid.bytes_le, 16)
        row.InterfaceIndex = 17
        for index, char in enumerate(SENTINEL):
            row.Alias[index] = ord(char)
            row.Description[index] = ord(char)
        row.PhysicalAddressLength = len(MAC)
        for index, value in enumerate(MAC):
            row.PhysicalAddress[index] = value
        row.Type = self.interface_type
        row.InOctets, row.OutOctets, row.InErrors, row.OutErrors, row.InDiscards, row.OutDiscards = (
            self.counters
        )
        row.InUcastPkts = row.OutQLen = 99
        return self.entry_status


class ForbiddenApi:
    def __getattr__(self, name):
        pytest.fail("The native network API must not be called.")


def native_driver(api):
    driver = NativeNetworkInterfaceDriver(platform="nt", machine="AMD64")
    driver._iphlpapi = api  # Replace only the loaded DLL; production row/identity checks remain.
    return driver


class SyntheticNetworkDriver:
    supported = True

    def __init__(self, results):
        self.results = dict(results)
        self.calls = []

    def interface_counters(self, interface):
        self.calls.append(interface)
        result = self.results[interface]
        if isinstance(result, Exception):
            raise result
        if isinstance(result, list):
            result = result.pop(0)
            if isinstance(result, Exception):
                raise result
        return result


def source(resource_id="resource-0a000001", guid=GUID):
    return NetworkInterfaceSource(resource_id, guid)


def counters(*values):
    return InterfaceCounters(*values)


class SyntheticWindowsDriver:
    supported = True

    def __init__(self, memory=PhysicalMemory(1000, 250)):  # noqa: B008  # frozen dataclass; the shared default is immutable
        self.memory = memory

    def system_times(self):
        return SystemTimes(0, 10, 10)

    def physical_memory(self):
        if isinstance(self.memory, Exception):
            raise self.memory
        return self.memory


def test_row_layout_uses_fixed_width_members_and_documented_x64_offsets():
    assert row_layout_verified()
    assert ctypes.sizeof(_MibIfRow2) == 1352 and ctypes.sizeof(_Guid) == 16
    # WCHAR[257] is pinned to 16-bit units, independent of the platform wchar_t width.
    assert _MibIfRow2.Alias.size == _MibIfRow2.Description.size == 514
    assert _MibIfRow2.PhysicalAddress.size == _MibIfRow2.PermanentPhysicalAddress.size == 32
    for name, offset in {
        "InterfaceLuid": 0,
        "InterfaceIndex": 8,
        "InterfaceGuid": 12,
        "Alias": 28,
        "Description": 542,
        "PhysicalAddress": 1060,
        "Mtu": 1124,
        "Type": 1128,
        "InterfaceAndOperStatusFlags": 1152,
        "OperStatus": 1156,
        "MediaConnectState": 1164,
        "NetworkGuid": 1168,
        "ConnectionType": 1184,
        "TransmitLinkSpeed": 1192,
        "ReceiveLinkSpeed": 1200,
        "InOctets": 1208,
        "InDiscards": 1232,
        "InErrors": 1240,
        "OutOctets": 1280,
        "OutDiscards": 1304,
        "OutErrors": 1312,
        "OutQLen": 1344,
    }.items():
        assert getattr(_MibIfRow2, name).offset == offset, name


def test_unverified_row_layout_fails_closed_before_any_native_call(monkeypatch):
    monkeypatch.setattr(native_network, "EXPECTED_ROW_SIZE", 1351)
    assert not row_layout_verified()
    reader = NetworkInterfaceReader((source(),), native_driver(ForbiddenApi()))
    [result] = reader.read()
    assert result.completeness == "unavailable" and result.received_bytes is None
    assert result.issues[0].code == IssueCode.SOURCE_UNAVAILABLE


def test_native_driver_resolves_configured_guid_every_read_and_returns_only_counters():
    api = SyntheticIpHelperApi()
    driver = native_driver(api)
    first = driver.interface_counters(GUID)
    assert first == InterfaceCounters(MAX, 0, 3, 4, 5, 2**53 + 1)
    assert driver.interface_counters(GUID) == first
    # No cached LUID: each read resolves the configured GUID again; nothing enumerates.
    assert api.calls == [("convert", GUID.bytes_le), ("entry", LUID)] * 2
    assert all(private not in repr(first) for private in NATIVE_PRIVATE)


@pytest.mark.parametrize(
    ("api", "error"),
    [
        (SyntheticIpHelperApi(convert_status=2), OSError),
        (SyntheticIpHelperApi(entry_status=2), OSError),
        (SyntheticIpHelperApi(entry_status=87), OSError),
        (SyntheticIpHelperApi(entry_status=50), OSError),
        (SyntheticIpHelperApi(returned_luid=LUID + 1), InterfaceIdentityMismatch),
        (SyntheticIpHelperApi(returned_guid=OTHER_GUID), InterfaceIdentityMismatch),
        (SyntheticIpHelperApi(interface_type=24), NetworkInterfaceUnsupported),
    ],
)
def test_native_failures_identity_changes_and_loopback_raise_fixed_errors(api, error):
    with pytest.raises(error) as raised:
        native_driver(api).interface_counters(GUID)
    assert all(private not in str(raised.value) for private in NATIVE_PRIVATE)
    if api.convert_status:
        assert [call[0] for call in api.calls] == ["convert"]


@pytest.mark.parametrize(
    ("api", "code"),
    [
        (SyntheticIpHelperApi(entry_status=2), IssueCode.SOURCE_UNAVAILABLE),
        (SyntheticIpHelperApi(returned_guid=OTHER_GUID), IssueCode.INVALID_NETWORK_SAMPLE),
        (SyntheticIpHelperApi(interface_type=24), IssueCode.NETWORK_INTERFACE_UNSUPPORTED),
    ],
)
def test_reader_maps_native_failures_to_unknown_never_zero(api, code):
    [result] = NetworkInterfaceReader((source(),), native_driver(api)).read()
    assert result.completeness == "unavailable" and result.issues[0].code == code
    assert all(
        getattr(result, name) is None
        for name in ("received_bytes", "sent_bytes", "receive_error_packets", "transmit_discard_packets")
    )
    assert all(private not in result.model_dump_json() for private in NATIVE_PRIVATE)


@pytest.mark.parametrize(
    ("platform", "machine"), [("posix", "AMD64"), ("nt", "ARM64"), ("nt", "x86"), ("nt", "")]
)
def test_unsupported_platform_or_unverified_architecture_never_loads_native_api(platform, machine):
    driver = NativeNetworkInterfaceDriver(platform=platform, machine=machine)
    driver._iphlpapi = ForbiddenApi()
    assert not driver.supported
    results = NetworkInterfaceReader((source(), source("resource-0a000002", OTHER_GUID)), driver).read()
    assert [item.issues[0].code for item in results] == [IssueCode.PLATFORM_UNSUPPORTED] * 2
    assert all(item.completeness == "unavailable" for item in results)


def test_exact_maximum_and_measured_zero_are_canonical_decimal_text():
    [result] = NetworkInterfaceReader(
        (source(),), SyntheticNetworkDriver({GUID: counters(MAX, 0, 0, 1, 2**53 + 1, 0)})
    ).read()
    assert result.completeness == "complete" and not result.issues
    assert result.received_bytes == "18446744073709551615"
    assert result.sent_bytes == result.receive_error_packets == result.transmit_discard_packets == "0"
    assert result.receive_discard_packets == "9007199254740993"
    assert result.counter_semantics == "native_cumulative_counter"
    body = json.loads(result.model_dump_json())
    assert body["received_bytes"] == "18446744073709551615"


@pytest.mark.parametrize("bad", [-1, 2**64, True, 1.0, None, "5", float("nan")])
def test_invalid_native_counters_remain_unknown(bad):
    [result] = NetworkInterfaceReader(
        (source(),), SyntheticNetworkDriver({GUID: counters(10, 20, 0, 0, bad, 0)})
    ).read()
    assert result.completeness == "unavailable"
    assert result.issues[0].code == IssueCode.INVALID_NETWORK_SAMPLE
    assert result.received_bytes is None and result.sent_bytes is None


def test_failures_are_independent_across_interfaces_cpu_memory_and_disks(tmp_path):
    network = NetworkInterfaceReader(
        (source(), source("resource-0a000002", OTHER_GUID)),
        SyntheticNetworkDriver({GUID: OSError(SENTINEL), OTHER_GUID: counters(1, 2, 3, 4, 5, 6)}),
    )
    result = WindowsMetricsReader(
        SyntheticWindowsDriver(memory=OSError(SENTINEL)),
        disks=(DiskSource("resource-0b000001", Path(tmp_path.anchor)),),
        disk_usage=lambda _: Usage(100, 70, 30),
        local_volume=lambda _: None,
        clock=lambda: CHECKED_AT,
        network=network,
    ).read()
    assert result.memory.completeness == "unavailable"
    assert result.disks[0].free_bytes == 30
    assert result.cpu.issues[0].code == IssueCode.FIRST_CPU_SAMPLE
    first, second = result.network
    assert first.completeness == "unavailable" and first.issues[0].code == IssueCode.SOURCE_UNAVAILABLE
    assert second.completeness == "complete" and second.transmit_discard_packets == "6"
    assert SENTINEL not in result.model_dump_json()


def test_unsupported_windows_driver_still_reports_configured_interfaces_independently():
    network = NetworkInterfaceReader((source(),), SyntheticNetworkDriver({GUID: counters(0, 0, 0, 0, 0, 0)}))
    result = WindowsMetricsReader(NativeWindowsMetricsDriver(platform="posix"), network=network).read()
    assert result.cpu.issues[0].code == IssueCode.PLATFORM_UNSUPPORTED
    assert result.network[0].completeness == "complete" and result.network[0].received_bytes == "0"


def test_reads_report_raw_values_without_baseline_delta_or_continuity():
    driver = SyntheticNetworkDriver(
        {GUID: [counters(500, 500, 0, 0, 0, 0), OSError("gone"), counters(7, 8, 0, 0, 0, 0)]}
    )
    reader = NetworkInterfaceReader((source(),), driver)
    assert reader.read()[0].received_bytes == "500"
    assert reader.read()[0].completeness == "unavailable"
    after_restart = reader.read()[0]
    # A smaller later value is reported as observed; no reset, delta or rate is inferred.
    assert after_restart.received_bytes == "7" and after_restart.completeness == "complete"
    assert set(after_restart.model_dump()) == {
        "completeness",
        "issues",
        "resource_id",
        "received_bytes",
        "sent_bytes",
        "receive_error_packets",
        "transmit_error_packets",
        "receive_discard_packets",
        "transmit_discard_packets",
        "counter_semantics",
    }
    assert driver.calls == [GUID] * 3


@pytest.mark.parametrize(
    "build",
    [
        lambda: NetworkInterfaceReader(
            tuple(source(f"resource-0a00000{n}", UUID(int=n + 1)) for n in range(9))
        ),
        lambda: NetworkInterfaceReader((source(), source(guid=OTHER_GUID))),
        lambda: NetworkInterfaceReader((source(), source("resource-0a000002", str(GUID).upper()))),
        lambda: NetworkInterfaceReader((source(), source("resource-0a000002", "{" + str(GUID) + "}"))),
        lambda: NetworkInterfaceReader([source()]),
        lambda: NetworkInterfaceReader(("resource-0a000001",)),
        lambda: WindowsMetricsReader(
            SyntheticWindowsDriver(),
            disks=(DiskSource("resource-0a000001", Path(Path(__file__).anchor)),),
            network=NetworkInterfaceReader((source(),), SyntheticNetworkDriver({})),
        ),
        lambda: WindowsMetricsReader(SyntheticWindowsDriver(), network=object()),
    ],
)
def test_configuration_bounds_duplicates_and_disk_collisions_are_rejected(build):
    with pytest.raises(ValueError) as raised:
        build()
    assert str(GUID) not in str(raised.value) and str(GUID).upper() not in str(raised.value)


@pytest.mark.parametrize(
    "guid",
    [
        "00000000-0000-0000-0000-000000000000",
        UUID(int=0),
        "0f1e2d3c4b5a49688778a1b2c3d4e5f6",
        "{" + str(GUID),
        str(GUID) + "}",
        " " + str(GUID),
        str(GUID) + "\n",
        str(GUID).replace("0", "０"),
        "urn:uuid:" + str(GUID),
        7,
        None,
    ],
)
def test_invalid_or_nil_guid_is_rejected_without_echo(guid):
    with pytest.raises(ValueError) as raised:
        source(guid=guid)
    assert str(GUID) not in str(raised.value) and SENTINEL not in str(raised.value)


def test_guid_variants_normalize_and_never_appear_in_repr_or_output():
    configured = source(guid="{" + str(GUID).upper() + "}")
    assert configured.interface_guid == GUID
    assert all(private not in repr(configured) for private in NATIVE_PRIVATE)
    reader = NetworkInterfaceReader((configured,), SyntheticNetworkDriver({GUID: counters(1, 1, 1, 1, 1, 1)}))
    assert all(private not in repr(reader) + reader.read()[0].model_dump_json() for private in NATIVE_PRIVATE)
    with pytest.raises(ValidationError):
        source(resource_id="interface-ethernet0")


class _AliasText(str):
    pass


@pytest.mark.parametrize(
    "alias", [b"resource-0a000001", bytearray(b"resource-0a000001"), _AliasText("resource-0a000001"), None]
)
def test_non_string_aliases_are_refused_without_coercion(alias):
    with pytest.raises(ValueError) as raised:
        NetworkInterfaceSource(alias, GUID)
    assert str(GUID) not in str(raised.value)
    # The exact string alias remains valid and still collides with a disk alias.
    assert source().resource_id == "resource-0a000001" and type(source().resource_id) is str
    with pytest.raises(ValueError):
        WindowsMetricsReader(
            SyntheticWindowsDriver(),
            disks=(DiskSource("resource-0a000001", Path(Path(__file__).anchor)),),
            network=NetworkInterfaceReader((source(),), SyntheticNetworkDriver({})),
        )


@pytest.mark.parametrize(
    "value", ["01", "-1", "+1", " 1", "1 ", "1\n", "１", "1.0", "1e3", "", "18446744073709551616", 5, True]
)
def test_counter_text_accepts_only_canonical_unsigned_64_bit_strings(value):
    with pytest.raises(ValidationError):
        NetworkInterfaceMeasurement(
            resource_id="resource-0a000001",
            completeness="complete",
            received_bytes=value,
            sent_bytes="0",
            receive_error_packets="0",
            transmit_error_packets="0",
            receive_discard_packets="0",
            transmit_discard_packets="0",
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"completeness": "partial", "issues": ({"code": "source_unavailable"},)},
        {"issues": ({"code": "source_unavailable"},)},
        {"sent_bytes": None},
        {"completeness": "unavailable", "issues": ({"code": "source_unavailable"},)},
        {"completeness": "unavailable", **dict.fromkeys(("received_bytes", "sent_bytes"), None)},
        {"counter_semantics": "cumulative_since_interface_start"},
        {"alias": SENTINEL},
    ],
)
def test_measurement_completeness_and_fields_are_strictly_consistent(changes):
    values = dict.fromkeys(
        (
            "received_bytes",
            "sent_bytes",
            "receive_error_packets",
            "transmit_error_packets",
            "receive_discard_packets",
            "transmit_discard_packets",
        ),
        "1",
    )
    fields = {"resource_id": "resource-0a000001", "completeness": "complete", **values} | changes
    # The unchanged complete baseline is valid; each single change must be refused.
    NetworkInterfaceMeasurement(resource_id="resource-0a000001", completeness="complete", **values)
    with pytest.raises(ValidationError):
        NetworkInterfaceMeasurement(**fields)


def windows(network=()):
    reader = NetworkInterfaceReader(
        tuple(source(f"resource-0a00000{n + 1}", guid) for n, guid in enumerate(network)),
        SyntheticNetworkDriver({guid: counters(MAX, 0, 0, 0, 0, 0) for guid in network}),
    )
    return WindowsMetricsReader(SyntheticWindowsDriver(), clock=lambda: CHECKED_AT, network=reader)


def test_disabled_network_keeps_the_pre_network_wire_shape_for_older_consoles():
    report = windows().read()
    legacy = {"checked_at", "cpu", "memory", "disks"}
    assert set(json.loads(report.model_dump_json())) == legacy
    assert set(report.model_dump()) == set(report.model_dump(mode="json")) == legacy
    assert report.network == ()
    # Reopening the legacy shape yields the same unknown/empty network evidence.
    # Retention stores without computed issue messages, then reopens strictly.
    reopened = WindowsTelemetry.model_validate_json(report.model_dump_json(exclude_computed_fields=True))
    assert "network" not in report.model_dump_json(exclude_computed_fields=True)
    assert reopened == report and reopened.network == ()
    enabled = json.loads(windows((GUID,)).read().model_dump_json())
    assert set(enabled) == legacy | {"network"}
    assert enabled["network"][0]["received_bytes"] == str(MAX)


def test_production_agent_app_composition_serves_exact_counters_accepted_by_console_parser():
    reader = LocalAgentReader(windows=windows((GUID, OTHER_GUID)), clock=lambda: CHECKED_AT)
    with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert response.status_code == 200
    assert '"received_bytes":"18446744073709551615"' in response.text
    assert all(private not in response.text for private in NATIVE_PRIVATE)
    telemetry = HostMetricRuntime._parse(response.content)
    assert [item.resource_id for item in telemetry.windows.network] == [
        "resource-0a000001",
        "resource-0a000002",
    ]
    assert telemetry.windows.network[1].received_bytes == str(MAX)

    disabled = LocalAgentReader(windows=windows(), clock=lambda: CHECKED_AT)
    with TestClient(create_agent_app(disabled, SecretStr(KEY))) as client:
        legacy = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert legacy.status_code == 200 and "network" not in legacy.text
    assert HostMetricRuntime._parse(legacy.content).windows.network == ()
