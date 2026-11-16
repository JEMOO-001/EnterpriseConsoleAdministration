"""System handle count: synthetic native ABI, reader validation, closed states and agent composition."""

import ctypes
import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.agent import (
    LocalAgentReader,
    NativeSystemHandleDriver,
    PhysicalMemory,
    SystemHandleReader,
    SystemTimes,
    WindowsMetricsReader,
    create_agent_app,
    native_handles,
)
from app.agent.models import IssueCode, SystemHandleMeasurement, WindowsTelemetry
from app.agent.native_handles import (
    EXPECTED_OFFSETS,
    EXPECTED_SIZE,
    _PerformanceInformation,
    layout_verified,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime

KEY = "synthetic-handle-agent-read-key-000000000000000000"
CHECKED_AT = datetime(2026, 10, 21, 8, 0, tzinfo=UTC)
# Distinctive values in members that must never leave the native boundary.
PRIVATE_COUNTS = {"ProcessCount": 3_141_592_653, "ThreadCount": 2_718_281_828}
PRIVATE_SIZES = {"CommitTotal": 0x5EC12E7_0000_0001, "PhysicalTotal": 0x5EC12E7_0000_0002}
SIZE_FIELDS = (
    "CommitTotal",
    "CommitLimit",
    "CommitPeak",
    "PhysicalTotal",
    "PhysicalAvailable",
    "SystemCache",
    "KernelTotal",
    "KernelPaged",
    "KernelNonpaged",
    "PageSize",
)


def codes(item):
    return [issue.code for issue in item.issues]


# Native ABI ---------------------------------------------------------------------------------------


def test_structure_declares_one_dword_ten_size_t_and_three_dwords_in_published_order():
    fields = _PerformanceInformation._fields_
    assert [name for name, _ in fields] == ["cb", *SIZE_FIELDS, "HandleCount", "ProcessCount", "ThreadCount"]
    assert fields[0][1] is ctypes.c_uint32
    assert [kind for _, kind in fields[1:11]] == [ctypes.c_size_t] * 10
    assert [kind for _, kind in fields[11:]] == [ctypes.c_uint32] * 3


@pytest.mark.skipif(ctypes.sizeof(ctypes.c_void_p) != 8, reason="The interpreted layout is the x64 ABI.")
def test_x64_layout_matches_every_published_offset_and_member_size():
    assert layout_verified() and ctypes.sizeof(_PerformanceInformation) == EXPECTED_SIZE == 104
    for name, offset in EXPECTED_OFFSETS.items():
        assert getattr(_PerformanceInformation, name).offset == offset
    assert _PerformanceInformation.PageSize.offset == 80 and _PerformanceInformation.HandleCount.offset == 88
    assert _PerformanceInformation.HandleCount.size == 4 and _PerformanceInformation.PageSize.size == 8


def _variant(fields):
    return type("Variant", (ctypes.Structure,), {"_fields_": fields})


def test_32_bit_and_miscounted_layouts_fail_verification():
    # A 32-bit interpreter on an AMD64 host still reports AMD64; its SIZE_T is four bytes.
    thirty_two = _variant(
        [
            (name, ctypes.c_uint32 if kind is ctypes.c_size_t else kind)
            for name, kind in _PerformanceInformation._fields_
        ]
    )
    nine = _variant([field for field in _PerformanceInformation._fields_ if field[0] != "PageSize"])
    narrow_count = _variant(
        [
            (name, ctypes.c_uint16 if name == "HandleCount" else kind)
            for name, kind in _PerformanceInformation._fields_
        ]
    )
    assert ctypes.sizeof(thirty_two) == 56
    assert not layout_verified(thirty_two) and not layout_verified(nine) and not layout_verified(narrow_count)


class FakeGetPerformanceInfo:
    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, []
        self.argtypes = self.restype = None

    def __call__(self, pointer, size):
        info = pointer._obj
        self.calls.append((size, info.cb))
        return self.behaviour(info)


def filled(count, *, result=1, cb=None):
    def behaviour(info):
        info.HandleCount = count
        for name, value in {**PRIVATE_COUNTS, **PRIVATE_SIZES}.items():
            setattr(info, name, value)
        if cb is not None:
            info.cb = cb
        return result

    return behaviour


class FakeLibraries:
    def __init__(self, behaviour):
        self.loads = []
        self.function = FakeGetPerformanceInfo(behaviour)

    def __call__(self, name, *, winmode=None):
        self.loads.append((name, winmode))
        library = type("Psapi", (), {})()
        library.GetPerformanceInfo = self.function
        return library


@pytest.fixture
def libraries(monkeypatch):
    def install(behaviour):
        fake = FakeLibraries(behaviour)
        monkeypatch.setattr(native_handles.ctypes, "WinDLL", fake, raising=False)
        monkeypatch.setattr(native_handles, "layout_verified", lambda: True)
        return fake

    return install


def native(**kwargs):
    return NativeSystemHandleDriver(platform="nt", machine="AMD64", **kwargs)


def test_system32_psapi_loads_lazily_once_and_exports_only_handle_count(libraries):
    fake = libraries(filled(48_213))
    driver = native()
    assert driver.supported and fake.loads == []  # Construction never loads or samples.
    assert driver.handle_count() == 48_213 and driver.handle_count() == 48_213
    assert fake.loads == [("psapi.dll", 0x00000800)]
    assert fake.function.calls == [(EXPECTED_SIZE, EXPECTED_SIZE)] * 2
    assert fake.function.argtypes == [ctypes.POINTER(_PerformanceInformation), ctypes.c_uint32]
    assert fake.function.restype is ctypes.c_int
    text = SystemHandleReader(native_driver := native()).read().model_dump_json()
    assert native_driver.supported and '"handle_count":48213' in text
    for value in (*PRIVATE_COUNTS.values(), *PRIVATE_SIZES.values()):
        assert str(value) not in text
    assert "process" not in text.lower() and "thread" not in text.lower() and "commit" not in text.lower()


@pytest.mark.parametrize("count", [0, 2**32 - 1])
def test_exact_dword_boundaries_are_read_from_the_handle_field(libraries, count):
    libraries(filled(count))
    assert native().handle_count() == count


@pytest.mark.parametrize("behaviour", [filled(7, result=0), filled(7, cb=EXPECTED_SIZE - 8), filled(7, cb=0)])
def test_false_bool_or_changed_buffer_size_fails_closed_without_detail(libraries, behaviour):
    libraries(behaviour)
    with pytest.raises(OSError) as error:
        native().handle_count()
    assert "7" not in str(error.value)
    measurement = SystemHandleReader(native()).read()
    assert measurement.completeness == "unavailable" and codes(measurement) == [IssueCode.SOURCE_UNAVAILABLE]


@pytest.mark.parametrize("platform,machine", [("posix", "AMD64"), ("nt", "ARM64"), ("nt", "x86")])
def test_unsupported_platform_or_architecture_never_loads_psapi(libraries, platform, machine):
    fake = libraries(filled(1))
    driver = NativeSystemHandleDriver(platform=platform, machine=machine)
    assert not driver.supported
    with pytest.raises(OSError):
        driver.handle_count()
    measurement = SystemHandleReader(driver).read()
    assert codes(measurement) == [IssueCode.PLATFORM_UNSUPPORTED] and measurement.handle_count is None
    assert fake.loads == [] and fake.function.calls == []


def test_unverified_layout_fails_before_loading_psapi(libraries, monkeypatch):
    fake = libraries(filled(1))
    monkeypatch.setattr(native_handles, "layout_verified", lambda: False)
    with pytest.raises(OSError):
        native().handle_count()
    assert fake.loads == []
    assert codes(SystemHandleReader(native()).read()) == [IssueCode.SOURCE_UNAVAILABLE]


# Reader validation --------------------------------------------------------------------------------


class SyntheticHandleDriver:
    def __init__(self, value=1024, *, supported=True, fault=None):
        self.value, self.supported, self.fault, self.calls = value, supported, fault, 0

    def handle_count(self):
        self.calls += 1
        if self.fault is not None:
            raise self.fault
        return self.value


class IntLike(int):
    pass


@pytest.mark.parametrize("value", [0, 1, 2**31, 2**32 - 1])
def test_genuine_counts_including_zero_are_complete(value):
    measurement = SystemHandleReader(SyntheticHandleDriver(value)).read()
    assert measurement.completeness == "complete" and measurement.handle_count == value
    assert measurement.issues == () and measurement.scope == "system"
    assert measurement.count_semantics == "native_point_observation" and measurement.unit == "handles"


@pytest.mark.parametrize("value", [2**32, -1, True, False, 1.0, "5", None, IntLike(5), b"5"])
def test_invalid_counts_are_unknown_with_a_fixed_reason(value):
    measurement = SystemHandleReader(SyntheticHandleDriver(value)).read()
    assert measurement.completeness == "unavailable" and measurement.handle_count is None
    assert codes(measurement) == [IssueCode.INVALID_HANDLE_SAMPLE]


def test_driver_exception_text_never_reaches_the_measurement():
    secret = "PRIVATE_HANDLE_FAULT_SENTINEL"
    measurement = SystemHandleReader(SyntheticHandleDriver(fault=RuntimeError(secret))).read()
    assert (
        codes(measurement) == [IssueCode.SOURCE_UNAVAILABLE] and secret not in measurement.model_dump_json()
    )


def test_each_read_is_an_independent_point_observation():
    driver = SyntheticHandleDriver(10)
    reader = SystemHandleReader(driver)
    assert reader.read().handle_count == 10
    driver.fault = OSError("synthetic")
    assert reader.read().completeness == "unavailable"
    driver.fault, driver.value = None, 3
    # No baseline, first-sample or interval meaning survives a failure.
    assert reader.read() == SystemHandleMeasurement(completeness="complete", handle_count=3)
    assert driver.calls == 3


# Closed DTO states --------------------------------------------------------------------------------

COMPLETE = {"completeness": "complete", "issues": [], "handle_count": 77}
VALID = [
    COMPLETE,
    COMPLETE | {"handle_count": 0},
    COMPLETE | {"handle_count": 2**32 - 1},
    *(
        {"completeness": "unavailable", "issues": [{"code": code}], "handle_count": None}
        for code in ("platform_unsupported", "source_unavailable", "invalid_handle_sample")
    ),
]
INVALID = [
    COMPLETE | {"issues": [{"code": "source_unavailable"}]},
    COMPLETE | {"handle_count": None},
    COMPLETE | {"handle_count": True},
    COMPLETE | {"handle_count": 1.0},
    COMPLETE | {"handle_count": "77"},
    COMPLETE | {"handle_count": -1},
    COMPLETE | {"handle_count": 2**32},
    COMPLETE | {"completeness": "partial"},
    COMPLETE | {"completeness": "partial", "issues": [{"code": "first_cpu_sample"}], "handle_count": None},
    COMPLETE | {"scope": "process"},
    COMPLETE | {"unit": "objects"},
    COMPLETE | {"count_semantics": "rate"},
    COMPLETE | {"process_count": 3},
    COMPLETE | {"window_seconds": 1.0},
    {"completeness": "unavailable", "issues": [], "handle_count": None},
    {"completeness": "unavailable", "issues": [{"code": "source_unavailable"}], "handle_count": 0},
    {"completeness": "unavailable", "issues": [{"code": "first_cpu_sample"}], "handle_count": None},
    {"completeness": "unavailable", "issues": [{"code": "invalid_network_sample"}], "handle_count": None},
    {
        "completeness": "unavailable",
        "issues": [{"code": "source_unavailable"}, {"code": "invalid_handle_sample"}],
        "handle_count": None,
    },
]


@pytest.mark.parametrize("fields", VALID)
def test_each_closed_state_is_accepted(fields):
    SystemHandleMeasurement.model_validate(fields)
    SystemHandleMeasurement.model_validate_json(json.dumps(fields), strict=True)


@pytest.mark.parametrize("fields", INVALID)
def test_contradictory_or_malformed_states_are_refused_on_both_paths(fields):
    with pytest.raises(ValidationError):
        SystemHandleMeasurement.model_validate(fields)
    with pytest.raises(ValidationError):
        SystemHandleMeasurement.model_validate_json(json.dumps(fields), strict=True)


# Windows composition ------------------------------------------------------------------------------


class SyntheticWindowsDriver:
    def __init__(self, *, supported=True, memory_fault=False):
        self.supported, self.memory_fault = supported, memory_fault

    def system_times(self):
        return SystemTimes(10, 20, 20)

    def physical_memory(self):
        if self.memory_fault:
            raise OSError("synthetic memory fault")
        return PhysicalMemory(1000, 250)


def windows(handles=None, **driver):
    return WindowsMetricsReader(SyntheticWindowsDriver(**driver), clock=lambda: CHECKED_AT, handles=handles)


def test_disabled_handle_reader_keeps_the_earlier_wire_shape():
    legacy = {"checked_at", "cpu", "memory", "disks"}
    report = windows().read()
    assert report.handles is None and set(json.loads(report.model_dump_json())) == legacy
    enabled = windows(SystemHandleReader(SyntheticHandleDriver(5))).read()
    assert set(json.loads(enabled.model_dump_json())) == legacy | {"handles"}
    reopened = WindowsTelemetry.model_validate_json(enabled.model_dump_json(exclude_computed_fields=True))
    assert reopened == enabled and reopened.handles.handle_count == 5


def test_handle_failure_and_other_failures_stay_independent():
    failed = windows(SystemHandleReader(SyntheticHandleDriver(fault=OSError("x")))).read()
    assert failed.memory.completeness == "complete" and failed.memory.used_bytes == 750
    assert failed.cpu.completeness == "partial" and codes(failed.handles) == [IssueCode.SOURCE_UNAVAILABLE]
    memory_failed = windows(SystemHandleReader(SyntheticHandleDriver(9)), memory_fault=True).read()
    assert memory_failed.memory.completeness == "unavailable" and memory_failed.handles.handle_count == 9


def test_unsupported_windows_driver_still_consults_the_independent_handle_reader():
    report = windows(SystemHandleReader(SyntheticHandleDriver(12)), supported=False).read()
    assert codes(report.cpu) == [IssueCode.PLATFORM_UNSUPPORTED] and report.handles.handle_count == 12


def test_only_a_typed_handle_reader_is_accepted():
    with pytest.raises(ValueError):
        WindowsMetricsReader(SyntheticWindowsDriver(), handles=SyntheticHandleDriver())


def test_production_agent_app_serves_handles_the_console_parser_accepts(libraries):
    libraries(filled(2**32 - 1))
    reader = windows(SystemHandleReader(native()))
    agent = LocalAgentReader(windows=reader, clock=lambda: CHECKED_AT)
    with TestClient(create_agent_app(agent, SecretStr(KEY))) as client:
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert response.status_code == 200 and f'"handle_count":{2**32 - 1}' in response.text
    for value in (*PRIVATE_COUNTS.values(), *PRIVATE_SIZES.values()):
        assert str(value) not in response.text
    parsed = HostMetricRuntime._parse(response.content).windows.handles
    assert parsed.completeness == "complete" and parsed.handle_count == 2**32 - 1
