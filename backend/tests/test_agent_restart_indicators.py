"""Restart indicators: synthetic advapi32 ABI, fixed paths, closed states and agent composition.

Every native peer here is a fake library; no registry or host is ever read.
"""

import ctypes
import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.agent import (
    LocalAgentReader,
    NativeRestartIndicatorDriver,
    PhysicalMemory,
    RegistryProbe,
    RestartIndicatorReader,
    SystemHandleReader,
    SystemTimes,
    WindowsMetricsReader,
    create_agent_app,
    native_restart_indicators,
)
from app.agent.models import IssueCode, RestartIndicatorMeasurement, WindowsTelemetry
from app.agent.native_restart_indicators import ACCESS_MASK, HKEY_LOCAL_MACHINE
from app.monitoring.hosts.host_runtime import HostMetricRuntime

KEY = "synthetic-restart-agent-read-key-0000000000000000"
CHECKED_AT = datetime(2026, 10, 21, 8, 0, tzinfo=UTC)
SERVICING = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Component Based Servicing\\RebootPending"
UPDATE = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired"
SESSION = "SYSTEM\\CurrentControlSet\\Control\\Session Manager"
VALUE = "PendingFileRenameOperations"
NAMES = ("component_servicing", "windows_update", "delayed_file_operations")
# Raw location text that must never leave the native boundary, compared case-insensitively.
RAW = (
    "rebootpending",
    "rebootrequired",
    "pendingfilerenameoperations",
    "session manager",
    "component based servicing",
    "currentcontrolset",
    "software\\",
    "hkey",
    "advapi",
)


def codes(item):
    return [issue.code for issue in item.issues]


def assert_private(text):
    lowered = text.lower()
    assert not [raw for raw in RAW if raw in lowered]


# Fake advapi32 ------------------------------------------------------------------------------------


class FakeFunction:
    def __init__(self, name, library):
        self.name, self.library = name, library
        self.argtypes = self.restype = None

    def __call__(self, *args):
        return self.library.dispatch(self.name, args)


class FakeAdvapi:
    """Records every call; any other registry entry point is refused and recorded."""

    def __init__(self, *, opens=None, query=0, close=0, null_handle=False, query_fault=None):
        self.opens, self.query, self.close = opens or {}, query, close
        self.null_handle, self.query_fault = null_handle, query_fault
        self.calls, self.refused = [], []
        self.next_handle = 0x4000
        self.RegOpenKeyExW = FakeFunction("RegOpenKeyExW", self)
        self.RegQueryValueExW = FakeFunction("RegQueryValueExW", self)
        self.RegCloseKey = FakeFunction("RegCloseKey", self)

    def __getattr__(self, name):
        # Only reached for undeclared names: enumeration, set, delete, flush, connect and so on.
        self.__dict__.setdefault("refused", []).append(name)
        raise AttributeError(name)

    def dispatch(self, name, args):
        if name == "RegOpenKeyExW":
            root, path, options, access, out = args
            self.calls.append((name, root.value, path, options, access))
            status = self.opens.get(path, 0)
            if status == 0 and not self.null_handle:
                self.next_handle += 8
                out._obj.value = self.next_handle
            return status
        if name == "RegQueryValueExW":
            handle, value_name, *outputs = args
            self.calls.append((name, handle.value, value_name, *outputs))
            if self.query_fault is not None:
                raise self.query_fault
            return self.query
        (handle,) = args
        self.calls.append((name, handle.value))
        if isinstance(self.close, Exception):
            raise self.close
        return self.close

    def named(self, name):
        return [call for call in self.calls if call[0] == name]


class FakeLoader:
    def __init__(self, library):
        self.library, self.loads = library, []

    def __call__(self, name, *, winmode=None):
        self.loads.append((name, winmode))
        return self.library


@pytest.fixture
def advapi(monkeypatch):
    def install(**behaviour):
        loader = FakeLoader(FakeAdvapi(**behaviour))
        monkeypatch.setattr(native_restart_indicators.ctypes, "WinDLL", loader, raising=False)
        return loader

    return install


def native(**kwargs):
    return NativeRestartIndicatorDriver(platform="nt", machine="AMD64", pointer_bytes=8, **kwargs)


# Native ABI ---------------------------------------------------------------------------------------


def test_least_access_mask_and_sign_extended_predefined_root():
    assert ACCESS_MASK == 0x0101  # KEY_QUERY_VALUE | KEY_WOW64_64KEY only.
    width = ctypes.sizeof(ctypes.c_void_p) * 8
    # ((HKEY)(ULONG_PTR)((LONG)0x80000002)) at the interpreter's pointer width.
    assert ctypes.c_void_p(HKEY_LOCAL_MACHINE).value == 2**width - 0x7FFFFFFE
    if width == 64:
        assert ctypes.c_void_p(HKEY_LOCAL_MACHINE).value == 0xFFFFFFFF80000002


def test_construction_and_default_disabled_composition_never_load_advapi32(advapi):
    loader = advapi()
    driver = native()
    RestartIndicatorReader(driver)
    RestartIndicatorReader()
    WindowsMetricsReader(SyntheticWindowsDriver(), clock=lambda: CHECKED_AT).read()
    assert driver.supported and loader.loads == [] and loader.library.calls == []


def test_system32_advapi32_loads_lazily_once_with_fixed_width_signatures(advapi):
    loader = advapi()
    driver = native()
    for name in NAMES:
        assert driver.probe(name) is RegistryProbe.PRESENT
    driver.probe(NAMES[0])
    assert loader.loads == [("advapi32.dll", 0x00000800)]
    library = loader.library
    assert library.RegOpenKeyExW.argtypes == [
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    assert library.RegQueryValueExW.argtypes == [ctypes.c_void_p, ctypes.c_wchar_p] + [ctypes.c_void_p] * 4
    assert library.RegCloseKey.argtypes == [ctypes.c_void_p]
    for function in (library.RegOpenKeyExW, library.RegQueryValueExW, library.RegCloseKey):
        assert function.restype is ctypes.c_int32  # LSTATUS is a 32-bit LONG.


def test_one_read_makes_exactly_seven_fixed_calls_with_null_value_outputs(advapi):
    loader = advapi()
    measurement = RestartIndicatorReader(native()).read()
    assert measurement.completeness == "complete"
    assert [item.state for item in measurement.indicators] == ["observed"] * 3
    library = loader.library
    root = ctypes.c_void_p(HKEY_LOCAL_MACHINE).value
    assert library.named("RegOpenKeyExW") == [
        ("RegOpenKeyExW", root, path, 0, 0x0101) for path in (SERVICING, UPDATE, SESSION)
    ]
    # Reserved, type, data and size are all NULL: nothing about the value is copied out. The
    # query uses the third (Session Manager) handle.
    assert library.named("RegQueryValueExW") == [("RegQueryValueExW", 0x4018, VALUE, None, None, None, None)]
    # Every successfully opened handle is closed exactly once, in order.
    assert [call[1] for call in library.named("RegCloseKey")] == [0x4008, 0x4010, 0x4018]
    assert len(library.calls) == 7 and library.refused == []
    assert_private(measurement.model_dump_json())


def test_missing_selected_keys_and_value_are_only_not_observed(advapi):
    loader = advapi(opens={SERVICING: 2, UPDATE: 2}, query=2)
    measurement = RestartIndicatorReader(native()).read()
    assert [item.state for item in measurement.indicators] == ["not_observed"] * 3
    assert measurement.completeness == "complete" and all(not item.issues for item in measurement.indicators)
    # Absent keys were never opened, so only the Session Manager handle is closed.
    assert len(loader.library.named("RegCloseKey")) == 1 and len(loader.library.calls) == 5


def test_access_denial_is_unknown_and_query_denial_still_closes(advapi):
    loader = advapi(opens={SERVICING: 5}, query=5)
    measurement = RestartIndicatorReader(native()).read()
    servicing, update, delayed = measurement.indicators
    assert servicing.state == delayed.state == "unknown" and update.state == "observed"
    assert codes(servicing) == codes(delayed) == [IssueCode.RESTART_INDICATOR_ACCESS_DENIED]
    assert measurement.completeness == "partial"
    assert len(loader.library.named("RegCloseKey")) == 2


def test_denied_session_manager_parent_is_unknown_without_a_query(advapi):
    loader = advapi(opens={SESSION: 5})
    delayed = RestartIndicatorReader(native()).read().indicators[2]
    assert codes(delayed) == [IssueCode.RESTART_INDICATOR_ACCESS_DENIED]
    assert loader.library.named("RegQueryValueExW") == []


def test_missing_session_manager_parent_is_unknown_never_negative(advapi):
    loader = advapi(opens={SESSION: 2})
    measurement = RestartIndicatorReader(native()).read()
    delayed = measurement.indicators[2]
    assert delayed.state == "unknown" and codes(delayed) == [IssueCode.SOURCE_UNAVAILABLE]
    assert [item.state for item in measurement.indicators[:2]] == ["observed", "observed"]
    assert loader.library.named("RegQueryValueExW") == []


@pytest.mark.parametrize("status", [1, 3, 6, 87, 234, 1018, -1, 2**31 - 1])
def test_other_statuses_fail_closed_and_close_after_a_failed_query(advapi, status):
    loader = advapi(opens={UPDATE: status}, query=status)
    measurement = RestartIndicatorReader(native()).read()
    servicing, update, delayed = measurement.indicators
    assert servicing.state == "observed"
    assert codes(update) == codes(delayed) == [IssueCode.SOURCE_UNAVAILABLE]
    # Servicing and Session Manager were opened; each was closed once.
    assert len(loader.library.named("RegCloseKey")) == 2


@pytest.mark.parametrize("status", [True, 0.0, None, "0"])
def test_non_integer_native_statuses_are_refused(advapi, status):
    advapi(opens={SERVICING: status}, query=status)
    measurement = RestartIndicatorReader(native()).read()
    assert (
        codes(measurement.indicators[0]) == codes(measurement.indicators[2]) == [IssueCode.SOURCE_UNAVAILABLE]
    )
    assert measurement.indicators[1].state == "observed"


def test_query_exception_closes_once_and_leaks_nothing(advapi):
    secret = "PRIVATE_RESTART_FAULT_SENTINEL"
    loader = advapi(query_fault=ctypes.ArgumentError(secret))
    measurement = RestartIndicatorReader(native()).read()
    assert codes(measurement.indicators[2]) == [IssueCode.SOURCE_UNAVAILABLE]
    assert len(loader.library.named("RegCloseKey")) == 3
    assert secret not in measurement.model_dump_json()


@pytest.mark.parametrize("close", [1, 6, OSError("PRIVATE_CLOSE_SENTINEL")])
def test_close_failure_is_a_fixed_unknown_for_that_check(advapi, close):
    loader = advapi(close=close)
    measurement = RestartIndicatorReader(native()).read()
    assert all(codes(item) == [IssueCode.SOURCE_UNAVAILABLE] for item in measurement.indicators)
    assert measurement.completeness == "unavailable"
    assert len(loader.library.named("RegCloseKey")) == 3 and "PRIVATE" not in measurement.model_dump_json()


def test_success_without_a_handle_is_refused_and_nothing_is_closed(advapi):
    loader = advapi(null_handle=True)
    measurement = RestartIndicatorReader(native()).read()
    assert all(codes(item) == [IssueCode.SOURCE_UNAVAILABLE] for item in measurement.indicators)
    assert loader.library.named("RegCloseKey") == [] and loader.library.named("RegQueryValueExW") == []


def test_no_caller_selected_location_reaches_the_native_api(advapi):
    loader = advapi()
    for selected in (SERVICING, "HKLM\\" + VALUE, "../other", "", "COMPONENT_SERVICING"):
        with pytest.raises(OSError):
            native().probe(selected)
    assert loader.loads == [] and loader.library.calls == []


@pytest.mark.parametrize(
    "platform,machine,pointer_bytes",
    [("posix", "AMD64", 8), ("nt", "ARM64", 8), ("nt", "x86", 4), ("nt", "AMD64", 4)],
)
def test_unsupported_platform_or_pointer_abi_never_loads_advapi32(advapi, platform, machine, pointer_bytes):
    loader = advapi()
    driver = NativeRestartIndicatorDriver(platform=platform, machine=machine, pointer_bytes=pointer_bytes)
    assert not driver.supported
    with pytest.raises(OSError):
        driver.probe(NAMES[0])
    measurement = RestartIndicatorReader(driver).read()
    assert measurement.completeness == "unavailable"
    assert all(codes(item) == [IssueCode.PLATFORM_UNSUPPORTED] for item in measurement.indicators)
    assert loader.loads == [] and loader.library.calls == []


# Reader validation --------------------------------------------------------------------------------


class SyntheticRestartDriver:
    def __init__(self, outcomes=None, *, supported=True):
        self.outcomes, self.supported, self.calls = outcomes or {}, supported, []

    def probe(self, indicator):
        self.calls.append(indicator)
        outcome = self.outcomes.get(indicator, RegistryProbe.ABSENT)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def states(measurement):
    return [item.state for item in measurement.indicators]


def test_reader_checks_each_fixed_indicator_once_in_order():
    driver = SyntheticRestartDriver({"windows_update": RegistryProbe.PRESENT})
    measurement = RestartIndicatorReader(driver).read()
    assert driver.calls == list(NAMES) and states(measurement) == ["not_observed", "observed", "not_observed"]
    assert measurement.completeness == "complete" and measurement.issues == ()
    assert measurement.presence_semantics == "sequential_native_presence_checks"
    assert measurement.coverage == "selected_indicators_only"


@pytest.mark.parametrize("probe", ["present", "PRESENT", True, 1, None, object()])
def test_substituted_probe_values_are_invalid_samples(probe):
    measurement = RestartIndicatorReader(SyntheticRestartDriver({"component_servicing": probe})).read()
    assert codes(measurement.indicators[0]) == [IssueCode.INVALID_RESTART_INDICATOR_SAMPLE]
    assert states(measurement)[1:] == ["not_observed", "not_observed"]


def test_independent_failures_keep_other_observed_values_and_leak_no_text():
    secret = "PRIVATE_RESTART_DRIVER_SENTINEL"
    driver = SyntheticRestartDriver(
        {
            "component_servicing": RegistryProbe.PRESENT,
            "windows_update": RuntimeError(secret),
            "delayed_file_operations": RegistryProbe.DENIED,
        }
    )
    measurement = RestartIndicatorReader(driver).read()
    assert states(measurement) == ["observed", "unknown", "unknown"]
    assert codes(measurement.indicators[1]) == [IssueCode.SOURCE_UNAVAILABLE]
    assert codes(measurement.indicators[2]) == [IssueCode.RESTART_INDICATOR_ACCESS_DENIED]
    assert measurement.completeness == "partial" and secret not in measurement.model_dump_json()


def test_unsupported_driver_is_never_probed():
    driver = SyntheticRestartDriver(supported=False)
    measurement = RestartIndicatorReader(driver).read()
    assert driver.calls == [] and measurement.completeness == "unavailable"


def test_each_read_stands_alone():
    driver = SyntheticRestartDriver({"component_servicing": RegistryProbe.PRESENT})
    reader = RestartIndicatorReader(driver)
    assert states(reader.read())[0] == "observed"
    driver.outcomes["component_servicing"] = OSError("synthetic")
    assert states(reader.read())[0] == "unknown"
    driver.outcomes["component_servicing"] = RegistryProbe.ABSENT
    assert reader.read().completeness == "complete" and len(driver.calls) == 9


# Closed DTO states --------------------------------------------------------------------------------


def known(name, state="not_observed"):
    return {"completeness": "complete", "issues": [], "indicator": name, "state": state}


def unknown(name, code="source_unavailable"):
    return {"completeness": "unavailable", "issues": [{"code": code}], "indicator": name, "state": "unknown"}


def measurement(*items, completeness=None):
    items = items or tuple(known(name) for name in NAMES)
    if completeness is None:
        count = sum(item["state"] != "unknown" for item in items)
        completeness = "complete" if count == len(items) else "unavailable" if count == 0 else "partial"
    return {"completeness": completeness, "issues": [], "indicators": list(items)}


VALID = [
    measurement(),
    measurement(*(known(name, "observed") for name in NAMES)),
    measurement(known(NAMES[0], "observed"), unknown(NAMES[1]), known(NAMES[2])),
    *(
        measurement(*(unknown(name, code) for name in NAMES))
        for code in (
            "platform_unsupported",
            "source_unavailable",
            "restart_indicator_access_denied",
            "invalid_restart_indicator_sample",
        )
    ),
]
INVALID = [
    measurement(*(known(name) for name in NAMES[:2]), completeness="complete"),
    {"completeness": "complete", "issues": [], "indicators": []},
    {"completeness": "unavailable", "issues": [], "indicators": []},
    measurement(known(NAMES[0]), known(NAMES[0]), known(NAMES[2])),
    measurement(known(NAMES[1]), known(NAMES[0]), known(NAMES[2])),
    measurement(*(known(name) for name in NAMES), known(NAMES[0]), completeness="complete"),
    measurement(known(NAMES[0]), known(NAMES[1]), known("pending_reboot")),
    measurement(completeness="partial"),
    measurement(completeness="unavailable"),
    measurement(known(NAMES[0]), unknown(NAMES[1]), known(NAMES[2]), completeness="complete"),
    measurement(*(unknown(name) for name in NAMES), completeness="partial"),
    measurement() | {"issues": [{"code": "source_unavailable"}]},
    measurement() | {"scope": "whole_host"},
    measurement() | {"coverage": "all_restart_requirements"},
    measurement() | {"presence_semantics": "native_point_observation"},
    measurement() | {"restart_required": True},
    measurement() | {"observed_count": 1},
    measurement(known(NAMES[0], "restart_required"), known(NAMES[1]), known(NAMES[2])),
    measurement(known(NAMES[0], True), known(NAMES[1]), known(NAMES[2])),
    measurement(
        known(NAMES[0]) | {"state": "unknown"}, known(NAMES[1]), known(NAMES[2]), completeness="partial"
    ),
    measurement(
        known(NAMES[0]) | {"issues": [{"code": "source_unavailable"}]}, known(NAMES[1]), known(NAMES[2])
    ),
    measurement(unknown(NAMES[0]) | {"issues": []}, known(NAMES[1]), known(NAMES[2])),
    measurement(unknown(NAMES[0]) | {"completeness": "partial"}, known(NAMES[1]), known(NAMES[2])),
    measurement(unknown(NAMES[0], "first_cpu_sample"), known(NAMES[1]), known(NAMES[2])),
    measurement(unknown(NAMES[0], "invalid_handle_sample"), known(NAMES[1]), known(NAMES[2])),
    measurement(
        unknown(NAMES[0]) | {"issues": [{"code": "source_unavailable"}, {"code": "platform_unsupported"}]},
        known(NAMES[1]),
        known(NAMES[2]),
    ),
    measurement(known(NAMES[0]) | {"path": "private"}, known(NAMES[1]), known(NAMES[2])),
    measurement(known(NAMES[0]) | {"value_type": 7}, known(NAMES[1]), known(NAMES[2])),
    measurement(known(NAMES[0]) | {"file_names": []}, known(NAMES[1]), known(NAMES[2])),
]


@pytest.mark.parametrize("fields", VALID)
def test_each_closed_state_is_accepted_on_both_paths(fields):
    RestartIndicatorMeasurement.model_validate(fields)
    RestartIndicatorMeasurement.model_validate_json(json.dumps(fields), strict=True)


@pytest.mark.parametrize("fields", INVALID)
def test_contradictory_partial_or_disclosing_states_are_refused_on_both_paths(fields):
    with pytest.raises(ValidationError):
        RestartIndicatorMeasurement.model_validate(fields)
    with pytest.raises(ValidationError):
        RestartIndicatorMeasurement.model_validate_json(json.dumps(fields), strict=True)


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


class SyntheticHandleDriver:
    supported = True

    def handle_count(self):
        return 9


def windows(restart=None, *, handles=None, **driver):
    return WindowsMetricsReader(
        SyntheticWindowsDriver(**driver),
        clock=lambda: CHECKED_AT,
        handles=handles,
        restart_indicators=restart,
    )


def test_disabled_reader_keeps_the_earlier_wire_shape():
    legacy = {"checked_at", "cpu", "memory", "disks"}
    report = windows().read()
    assert report.restart_indicators is None and set(json.loads(report.model_dump_json())) == legacy
    enabled = windows(RestartIndicatorReader(SyntheticRestartDriver())).read()
    assert set(json.loads(enabled.model_dump_json())) == legacy | {"restart_indicators"}
    reopened = WindowsTelemetry.model_validate_json(enabled.model_dump_json(exclude_computed_fields=True))
    assert reopened == enabled and states(reopened.restart_indicators) == ["not_observed"] * 3


def test_restart_failure_and_other_failures_stay_independent():
    failed = windows(
        RestartIndicatorReader(SyntheticRestartDriver({name: OSError("x") for name in NAMES})),
        handles=SystemHandleReader(SyntheticHandleDriver()),
    ).read()
    assert failed.restart_indicators.completeness == "unavailable"
    assert failed.memory.completeness == "complete" and failed.memory.used_bytes == 750
    assert failed.handles.handle_count == 9 and failed.cpu.completeness == "partial"
    memory_failed = windows(
        RestartIndicatorReader(SyntheticRestartDriver({"windows_update": RegistryProbe.PRESENT})),
        memory_fault=True,
    ).read()
    assert memory_failed.memory.completeness == "unavailable"
    assert states(memory_failed.restart_indicators) == ["not_observed", "observed", "not_observed"]


def test_unsupported_windows_driver_still_consults_the_independent_reader():
    report = windows(
        RestartIndicatorReader(SyntheticRestartDriver({"component_servicing": RegistryProbe.PRESENT})),
        supported=False,
    ).read()
    assert codes(report.cpu) == [IssueCode.PLATFORM_UNSUPPORTED]
    assert states(report.restart_indicators)[0] == "observed"


def test_only_a_typed_restart_reader_is_accepted():
    with pytest.raises(ValueError):
        WindowsMetricsReader(SyntheticWindowsDriver(), restart_indicators=SyntheticRestartDriver())


def test_production_agent_app_serves_indicators_the_console_parser_accepts(advapi):
    advapi(opens={UPDATE: 2}, query=5)
    agent = LocalAgentReader(windows=windows(RestartIndicatorReader(native())), clock=lambda: CHECKED_AT)
    with TestClient(create_agent_app(agent, SecretStr(KEY))) as client:
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert (
        response.status_code == 200
        and '"presence_semantics":"sequential_native_presence_checks"' in response.text
    )
    assert_private(response.text)
    parsed = HostMetricRuntime._parse(response.content).windows.restart_indicators
    assert states(parsed) == ["observed", "not_observed", "unknown"] and parsed.completeness == "partial"
    assert codes(parsed.indicators[2]) == [IssueCode.RESTART_INDICATOR_ACCESS_DENIED]
