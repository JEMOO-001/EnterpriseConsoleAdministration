"""Configured disk latency through synthetic native boundaries; no host DLL, volume or counter is touched."""

import ctypes
import json
import math
import traceback
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.agent import (
    AverageTimerSample,
    DiskLatencyReader,
    DiskLatencySource,
    DiskSource,
    InterfaceCounters,
    LatencyBatch,
    LocalAgentReader,
    NativeDiskLatencyDriver,
    NativeWindowsMetricsDriver,
    NetworkInterfaceReader,
    NetworkInterfaceSource,
    PhysicalMemory,
    SystemTimes,
    VolumeFault,
    VolumeIdentity,
    VolumeLatencyRaw,
    WindowsMetricsReader,
    create_agent_app,
    native_disk_latency,
)
from app.agent.models import DiskLatencyMeasurement, IssueCode, WindowsTelemetry
from app.agent.native_disk_latency import PERF_AVERAGE_TIMER, _PdhRawCounter, raw_layout_verified
from app.monitoring.hosts.host_runtime import HostMetricRuntime

CHECKED_AT = datetime(2026, 10, 20, tzinfo=timezone.utc)
KEY = "synthetic-agent-read-key-00000000000000000000"
FREQUENCY = 10_000_000
GUID_PATH = "\\\\?\\Volume{0f1e2d3c-4b5a-4968-8778-a1b2c3d4e5f6}\\"
OTHER_GUID_PATH = "\\\\?\\Volume{1f1e2d3c-4b5a-4968-8778-a1b2c3d4e5f6}\\"
DEVICE = "\\Device\\HarddiskVolume7"
OTHER_DEVICE = "\\Device\\HarddiskVolume8"
QUERY = 0x5150
NO_INSTANCE = 0x800007D1
NATIVE_PRIVATE = (
    GUID_PATH,
    GUID_PATH.lower(),
    "0f1e2d3c-4b5a-4968-8778-a1b2c3d4e5f6",
    DEVICE,
    "HarddiskVolume7",
    "LogicalDisk",
    "Avg. Disk sec",
    '"D:',
    "'D:",
)
Usage = namedtuple("Usage", "total used free")


def identity(name=GUID_PATH, device=DEVICE):
    return VolumeIdentity(name.lower(), device)


def timer(ticks, operations, *, base=FREQUENCY, stamp=1_000):
    return AverageTimerSample(ticks, operations, base, stamp)


def raw(read=(0, 0), write=(0, 0), *, stamp=1_000, base=FREQUENCY, volume=None):
    return VolumeLatencyRaw(
        volume or identity(),
        timer(*read, base=base, stamp=stamp),
        timer(*write, base=base, stamp=stamp),
    )


class ScriptedLatencyDriver:
    """Returns scripted batches; each entry is (collected_at, volumes) or an exception."""

    supported = True

    def __init__(self, *batches):
        self.batches = list(batches)
        self.calls = []

    def sample(self, drives):
        self.calls.append(drives)
        batch = self.batches.pop(0)
        if isinstance(batch, Exception):
            raise batch
        if isinstance(batch, LatencyBatch) or not isinstance(batch, tuple):
            return batch
        collected_at, volumes = batch
        return LatencyBatch(collected_at, volumes)


def source(resource_id="resource-0d000001", drive="D:"):
    return DiskLatencySource(resource_id, drive)


def reader(*batches, sources=None, max_interval_seconds=120):
    return DiskLatencyReader(
        sources or (source(),), ScriptedLatencyDriver(*batches), max_interval_seconds=max_interval_seconds
    )


def codes(measurement):
    return [issue.code for issue in measurement.issues]


def values(measurement):
    return (
        measurement.window_seconds,
        measurement.completed_reads,
        measurement.completed_writes,
        measurement.read_latency_ms,
        measurement.write_latency_ms,
    )


# Native boundary ------------------------------------------------------------------------------


class SyntheticKernel32:
    """Fixed-volume admission plus volume GUID paths; per-drive values may change per call."""

    def __init__(self, *, drive_type=3, devices=None, names=None, name_status=1):
        self.drive_type = drive_type
        self.devices = devices or {}
        self.names = names or {}
        self.name_status = name_status
        self.calls = []

    @staticmethod
    def _next(table, key, default):
        value = table.get(key, default)
        if isinstance(value, list):
            return value.pop(0) if len(value) > 1 else value[0]
        return value

    def GetDriveTypeW(self, root):
        self.calls.append(("type", root))
        return self.drive_type

    def QueryDosDeviceW(self, drive, buffer, size):
        self.calls.append(("device", drive))
        buffer.value = self._next(self.devices, drive, DEVICE)
        return len(buffer.value) + 2

    def GetVolumeNameForVolumeMountPointW(self, root, buffer, size):
        self.calls.append(("name", root, size))
        assert size == len(buffer) == 50
        buffer.value = self._next(self.names, root, GUID_PATH)
        return self.name_status


class SyntheticPdhApi:
    """Mimics only the documented calls. Raw values are keyed by exact counter path."""

    def __init__(
        self,
        *,
        open_status=0,
        add_status=None,
        collect_status=0,
        raw_values=None,
        base_status=0,
        base=FREQUENCY,
        fail_raw=False,
    ):
        self.open_status, self.collect_status = open_status, collect_status
        self.add_status = add_status or {}
        self.raw_values = raw_values or {}
        self.base_status, self.base = base_status, base
        self.fail_raw = fail_raw
        self.calls = []
        self.paths = {}

    def PdhOpenQueryW(self, data_source, user, query):
        self.calls.append(("open", data_source, user))
        ctypes.cast(query, ctypes.POINTER(ctypes.c_void_p)).contents.value = QUERY
        return self.open_status

    def PdhAddEnglishCounterW(self, query, path, user, counter):
        self.calls.append(("add", query.value, path, user))
        status = self.add_status.get(path, 0)
        if status == 0:
            handle = 0x1000 + len(self.paths)
            self.paths[handle] = path
            ctypes.cast(counter, ctypes.POINTER(ctypes.c_void_p)).contents.value = handle
        return status

    def PdhCollectQueryData(self, query):
        self.calls.append(("collect", query.value))
        return self.collect_status

    def PdhGetRawCounterValue(self, counter, counter_type, value):
        path = self.paths[counter.value]
        self.calls.append(("raw", path))
        if self.fail_raw:
            raise RuntimeError(GUID_PATH)
        status, cstatus, kind, first, second, stamp = self.raw_values.get(
            path, (0, 0, PERF_AVERAGE_TIMER, 2_000, 4, 9_000)
        )
        ctypes.cast(counter_type, ctypes.POINTER(ctypes.c_uint32)).contents.value = kind
        entry = ctypes.cast(value, ctypes.POINTER(_PdhRawCounter)).contents
        entry.CStatus, entry.FirstValue, entry.SecondValue, entry.MultiCount = cstatus, first, second, 0
        entry.TimeStamp.low, entry.TimeStamp.high = stamp & 0xFFFFFFFF, stamp >> 32
        return status

    def PdhGetCounterTimeBase(self, counter, base):
        path = self.paths[counter.value]
        self.calls.append(("base", path))
        ctypes.cast(base, ctypes.POINTER(ctypes.c_int64)).contents.value = self.base
        return self.base_status if path.startswith("\\LogicalDisk(D:)") else 0

    def PdhCloseQuery(self, query):
        self.calls.append(("close", query.value))
        return 0

    def closes(self):
        return [call for call in self.calls if call[0] == "close"]


class ForbiddenApi:
    def __getattr__(self, name):
        pytest.fail("The native disk latency API must not be called.")


def native_driver(pdh, kernel32=None, ticks=(5.0,)):
    clock = iter(ticks)
    driver = NativeDiskLatencyDriver(platform="nt", machine="AMD64", monotonic=lambda: next(clock))
    # Replace only the loaded DLLs; production admission, path, status and identity checks remain.
    driver._pdh, driver._kernel32 = pdh, kernel32 or SyntheticKernel32()
    return driver


READ_D = "\\LogicalDisk(D:)\\Avg. Disk sec/Read"
WRITE_D = "\\LogicalDisk(D:)\\Avg. Disk sec/Write"
READ_E = "\\LogicalDisk(E:)\\Avg. Disk sec/Read"


def test_raw_counter_layout_is_pinned_to_documented_x64_offsets():
    assert raw_layout_verified() and ctypes.sizeof(_PdhRawCounter) == 40
    for name, offset in {
        "CStatus": 0,
        "TimeStamp": 4,
        "FirstValue": 16,
        "SecondValue": 24,
        "MultiCount": 32,
    }.items():
        assert getattr(_PdhRawCounter, name).offset == offset, name
    assert PERF_AVERAGE_TIMER == 805438464


def test_unverified_layout_fails_closed_before_any_native_call(monkeypatch):
    monkeypatch.setattr(native_disk_latency, "EXPECTED_RAW_SIZE", 39)
    assert not raw_layout_verified()
    driver = NativeDiskLatencyDriver(platform="nt", machine="AMD64")
    driver._pdh, driver._kernel32 = ForbiddenApi(), ForbiddenApi()
    [result] = DiskLatencyReader((source(),), driver).read()
    assert result.completeness == "unavailable" and codes(result) == [IssueCode.SOURCE_UNAVAILABLE]


def test_native_batch_uses_local_english_paths_one_collect_and_closes_once():
    pdh = SyntheticPdhApi(
        raw_values={
            READ_D: (0, 0, PERF_AVERAGE_TIMER, 2**62, 2**61, 77),
            WRITE_D: (0, 1, PERF_AVERAGE_TIMER, 0, 0, 77),
        }
    )
    kernel32 = SyntheticKernel32()
    batch = native_driver(pdh, kernel32).sample(("D:",))
    assert batch.collected_at == 5.0
    [volume] = batch.volumes
    assert volume == VolumeLatencyRaw(identity(), timer(2**62, 2**61, stamp=77), timer(0, 0, stamp=77))
    assert pdh.calls[0] == ("open", None, 0)  # NULL data source: local real-time counters only.
    assert [call[2] for call in pdh.calls if call[0] == "add"] == [READ_D, WRITE_D]
    assert [call[0] for call in pdh.calls].count("collect") == 1
    assert pdh.closes() == [("close", QUERY)] and pdh.calls[-1] == ("close", QUERY)
    # Identity is read before and after the collection; no enumeration call exists.
    assert [call[0] for call in kernel32.calls].count("name") == 2
    assert all(private not in repr(batch) for private in NATIVE_PRIVATE)


def test_open_failure_raises_without_close_and_collect_failure_still_closes():
    pdh = SyntheticPdhApi(open_status=0xC0000BB8)
    with pytest.raises(OSError) as raised:
        native_driver(pdh).sample(("D:",))
    assert not pdh.closes() and "D:" not in str(raised.value)
    pdh = SyntheticPdhApi(collect_status=0x800007D5)
    with pytest.raises(OSError) as raised:
        native_driver(pdh).sample(("D:",))
    assert pdh.closes() == [("close", QUERY)] and "D:" not in str(raised.value)


def test_unexpected_native_exception_still_closes_the_query():
    pdh = SyntheticPdhApi(fail_raw=True)
    with pytest.raises(RuntimeError):
        native_driver(pdh).sample(("D:",))
    assert pdh.closes() == [("close", QUERY)]
    [result] = DiskLatencyReader((source(),), native_driver(SyntheticPdhApi(fail_raw=True))).read()
    assert codes(result) == [IssueCode.SOURCE_UNAVAILABLE]
    assert all(private not in result.model_dump_json() for private in NATIVE_PRIVATE)


@pytest.mark.parametrize(
    ("pdh", "fault"),
    [
        (SyntheticPdhApi(add_status={WRITE_D: 0xC0000BB9}), VolumeFault.UNAVAILABLE),
        (
            SyntheticPdhApi(raw_values={READ_D: (0xC0000BC6, 0, PERF_AVERAGE_TIMER, 1, 1, 9)}),
            VolumeFault.UNAVAILABLE,
        ),
        # Function success with a NO_INSTANCE counter status is still unusable evidence.
        (
            SyntheticPdhApi(raw_values={READ_D: (0, NO_INSTANCE, PERF_AVERAGE_TIMER, 1, 1, 9)}),
            VolumeFault.UNAVAILABLE,
        ),
        (
            SyntheticPdhApi(raw_values={WRITE_D: (0, 0xC0000BBA, PERF_AVERAGE_TIMER, 1, 1, 9)}),
            VolumeFault.UNAVAILABLE,
        ),
        (SyntheticPdhApi(raw_values={READ_D: (0, 0, 0x00010410, 1, 1, 9)}), VolumeFault.UNSUPPORTED),
        (SyntheticPdhApi(base_status=0xC0000BBB), VolumeFault.UNAVAILABLE),
    ],
)
def test_per_counter_status_type_and_frequency_failures_are_independent_per_volume(pdh, fault):
    batch = native_driver(pdh).sample(("D:", "E:"))
    assert batch.volumes[0] is fault
    assert isinstance(batch.volumes[1], VolumeLatencyRaw)
    assert pdh.closes() == [("close", QUERY)]


@pytest.mark.parametrize(
    ("kernel32", "fault"),
    [
        (SyntheticKernel32(names={"D:\\": [GUID_PATH, OTHER_GUID_PATH]}), VolumeFault.IDENTITY_CHANGED),
        (SyntheticKernel32(devices={"D:": [DEVICE, OTHER_DEVICE]}), VolumeFault.IDENTITY_CHANGED),
        (SyntheticKernel32(devices={"D:": [DEVICE, "\\Device\\Mup"]}), VolumeFault.UNAVAILABLE),
    ],
)
def test_identity_is_bound_before_and_after_the_collection(kernel32, fault):
    pdh = SyntheticPdhApi()
    [result] = native_driver(pdh, kernel32).sample(("D:",)).volumes
    assert result is fault and pdh.closes() == [("close", QUERY)]


@pytest.mark.parametrize(
    "kernel32",
    [
        SyntheticKernel32(drive_type=4),  # Remote drive.
        SyntheticKernel32(drive_type=2),  # Removable.
        SyntheticKernel32(devices={"D:": "\\??\\C:\\redirected"}),  # SUBST alias.
        SyntheticKernel32(name_status=0),
        SyntheticKernel32(names={"D:\\": "\\\\?\\Volume{not-a-guid}\\"}),
        SyntheticKernel32(names={"D:\\": "D:\\"}),
    ],
)
def test_unadmitted_volumes_add_no_counter_and_skip_collection(kernel32):
    pdh = SyntheticPdhApi()
    batch = native_driver(pdh, kernel32).sample(("D:",))
    assert batch.volumes == (VolumeFault.UNAVAILABLE,)
    assert [call[0] for call in pdh.calls] == ["open", "close"]


@pytest.mark.parametrize(
    "drives",
    [("d:",), ("D:\\",), ("D:", "D:"), tuple(f"{letter}:" for letter in "DEFGHIJKL"), ["D:"], ("*",)],
)
def test_native_driver_refuses_unvalidated_selectors_before_loading(drives):
    driver = NativeDiskLatencyDriver(platform="nt", machine="AMD64")
    driver._pdh, driver._kernel32 = ForbiddenApi(), ForbiddenApi()
    with pytest.raises(OSError):
        driver.sample(drives)


@pytest.mark.parametrize(
    ("platform", "machine"), [("posix", "AMD64"), ("nt", "ARM64"), ("nt", "x86"), ("nt", "")]
)
def test_unsupported_platform_or_architecture_never_loads_native_api(platform, machine):
    driver = NativeDiskLatencyDriver(platform=platform, machine=machine)
    driver._pdh, driver._kernel32 = ForbiddenApi(), ForbiddenApi()
    assert not driver.supported
    results = DiskLatencyReader((source(), source("resource-0d000002", "E:")), driver).read()
    assert [codes(item) for item in results] == [[IssueCode.PLATFORM_UNSUPPORTED]] * 2


def test_native_driver_values_flow_through_the_domain_reader():
    pdh = SyntheticPdhApi(
        raw_values={
            READ_D: (0, 0, PERF_AVERAGE_TIMER, 0, 0, 100),
            WRITE_D: (0, 0, PERF_AVERAGE_TIMER, 0, 0, 100),
        }
    )
    latency = DiskLatencyReader((source(),), native_driver(pdh, ticks=(1.0, 3.0)))
    assert codes(latency.read()[0]) == [IssueCode.FIRST_DISK_LATENCY_SAMPLE]
    pdh.raw_values = {
        READ_D: (0, 0, PERF_AVERAGE_TIMER, 30_000, 3, 200),
        WRITE_D: (0, 0, PERF_AVERAGE_TIMER, 2_000, 4, 200),
    }
    result = latency.read()[0]
    assert result.completeness == "complete" and result.window_seconds == 2.0
    assert result.completed_reads == "3" and result.read_latency_ms == 1.0
    assert result.completed_writes == "4" and result.write_latency_ms == 0.05
    assert len(pdh.closes()) == 2


# Domain ---------------------------------------------------------------------------------------


def test_first_then_valid_window_reports_exact_counts_and_real_division_means():
    latency = reader(
        (10.0, (raw(read=(5, 10), write=(0, 0), stamp=1),)),
        (12.5, (raw(read=(5 + 1, 10 + 3), write=(2**62, 2**53 + 1), stamp=2),)),
    )
    first = latency.read()[0]
    assert first.completeness == "partial" and codes(first) == [IssueCode.FIRST_DISK_LATENCY_SAMPLE]
    assert values(first) == (None,) * 5
    result = latency.read()[0]
    assert result.completeness == "complete" and not result.issues
    assert result.window_seconds == 2.5
    assert result.completed_reads == "3" and result.completed_writes == "9007199254740993"
    # Exact rational mean, not floor division or truncated intermediate ratios.
    assert result.read_latency_ms == 1000 / 30_000_000 and result.read_latency_ms > 0
    assert result.write_latency_ms == (2**62 * 1000) / (FREQUENCY * (2**53 + 1))
    assert result.unit == "milliseconds" and result.latency_semantics == "native_counter_delta_mean"
    assert '"completed_writes":"9007199254740993"' in result.model_dump_json()


def test_measured_zero_tiny_positive_and_unknown_stay_distinct():
    latency = reader(
        (1.0, (raw(read=(100, 5), write=(100, 5), stamp=1),)),
        (3.0, (raw(read=(100, 6), write=(101, 5 + 10**9), stamp=2),)),
    )
    latency.read()
    result = latency.read()[0]
    assert result.read_latency_ms == 0.0 and result.completed_reads == "1"
    assert 0 < result.write_latency_ms < 1e-9  # Sub-microsecond yet positive.
    idle = reader(
        (1.0, (raw(read=(100, 5), write=(100, 5), stamp=1),)),
        (3.0, (raw(read=(100, 5), write=(100, 5), stamp=2),)),
    )
    idle.read()
    unknown = idle.read()[0]
    assert unknown.read_latency_ms is None and unknown.completed_reads == "0"


@pytest.mark.parametrize(
    ("read", "write", "expected"),
    [
        ((0, 0), (40, 2), [IssueCode.NO_COMPLETED_READS]),
        ((40, 2), (0, 0), [IssueCode.NO_COMPLETED_WRITES]),
        ((0, 0), (0, 0), [IssueCode.NO_COMPLETED_READS, IssueCode.NO_COMPLETED_WRITES]),
    ],
)
def test_idle_directions_are_partial_with_exact_reasons_and_never_zero_latency(read, write, expected):
    latency = reader((1.0, (raw(stamp=1),)), (2.0, (raw(read=read, write=write, stamp=2),)))
    latency.read()
    result = latency.read()[0]
    assert result.completeness == "partial" and codes(result) == expected
    assert result.window_seconds == 1.0
    assert (result.read_latency_ms is None) == (read[1] == 0)
    assert (result.write_latency_ms is None) == (write[1] == 0)
    assert result.completed_reads == str(read[1]) and result.completed_writes == str(write[1])


def test_stale_interval_starts_a_new_baseline():
    latency = reader(
        (1.0, (raw(stamp=1),)),
        (200.0, (raw(read=(10, 1), write=(10, 1), stamp=2),)),
        (202.0, (raw(read=(20, 2), write=(20, 2), stamp=3),)),
    )
    latency.read()
    stale = latency.read()[0]
    assert codes(stale) == [IssueCode.STALE_DISK_LATENCY_SAMPLE] and values(stale) == (None,) * 5
    result = latency.read()[0]
    assert result.completeness == "complete" and result.window_seconds == 2.0
    assert result.completed_reads == "1"


def test_short_positive_interval_keeps_the_earlier_validated_baseline():
    latency = reader(
        (1.0, (raw(stamp=1),)),
        (1.5, (raw(read=(10, 1), write=(10, 1), stamp=2),)),
        (3.0, (raw(read=(30, 3), write=(20, 2), stamp=3),)),
    )
    latency.read()
    short = latency.read()[0]
    assert codes(short) == [IssueCode.SHORT_DISK_LATENCY_INTERVAL] and values(short) == (None,) * 5
    result = latency.read()[0]
    assert result.window_seconds == 2.0 and result.completed_reads == "3" and result.completed_writes == "2"


@pytest.mark.parametrize("later", [1.0, 0.5, float("nan"), float("inf")])
def test_nonadvancing_backwards_or_nonfinite_timing_never_keeps_a_baseline(later):
    latency = reader(
        (1.0, (raw(stamp=1),)),
        (later, (raw(read=(10, 1), write=(10, 1), stamp=2),)),
        (5.0, (raw(read=(20, 2), write=(20, 2), stamp=3),)),
    )
    latency.read()
    invalid = latency.read()[0]
    assert invalid.completeness == "unavailable"
    assert codes(invalid) == [IssueCode.INVALID_DISK_LATENCY_SAMPLE] and values(invalid) == (None,) * 5
    # The next valid sample has no baseline to reuse.
    assert codes(latency.read()[0]) == [IssueCode.FIRST_DISK_LATENCY_SAMPLE]


@pytest.mark.parametrize(
    ("read", "write"),
    [((9, 5), (10, 5)), ((10, 4), (10, 5)), ((10, 5), (9, 5)), ((11, 5), (10, 5)), ((10, 5), (12, 5))],
)
def test_counter_resets_and_ticks_without_operations_start_a_new_baseline(read, write):
    latency = reader(
        (1.0, (raw(read=(10, 5), write=(10, 5), stamp=1),)),
        (3.0, (raw(read=read, write=write, stamp=2),)),
        (5.0, (raw(read=(read[0] + 10, read[1] + 1), write=(write[0] + 10, write[1] + 1), stamp=3),)),
    )
    latency.read()
    reset = latency.read()[0]
    assert codes(reset) == [IssueCode.DISK_LATENCY_COUNTER_RESET] and values(reset) == (None,) * 5
    result = latency.read()[0]
    assert result.completeness == "complete" and result.completed_reads == "1"


@pytest.mark.parametrize(
    "changed",
    [
        raw(read=(20, 2), write=(20, 2), stamp=2, volume=identity(OTHER_GUID_PATH)),
        raw(read=(20, 2), write=(20, 2), stamp=2, volume=identity(device=OTHER_DEVICE)),
        raw(read=(20, 2), write=(20, 2), stamp=2, base=FREQUENCY * 2),
    ],
)
def test_reassigned_volume_or_frequency_change_starts_a_new_baseline(changed):
    latency = reader(
        (1.0, (raw(read=(10, 1), write=(10, 1), stamp=1),)),
        (3.0, (changed,)),
        (
            5.0,
            (
                VolumeLatencyRaw(
                    changed.identity,
                    *(
                        AverageTimerSample(sample.ticks + 5, sample.operations + 1, sample.time_base, 3)
                        for sample in (changed.read, changed.write)
                    ),
                ),
            ),
        ),
    )
    latency.read()
    moved = latency.read()[0]
    assert codes(moved) == [IssueCode.VOLUME_IDENTITY_CHANGED] and moved.completeness == "partial"
    assert values(moved) == (None,) * 5
    assert latency.read()[0].completeness == "complete"


def test_nonadvancing_provider_timestamp_is_incoherent_and_rebaselines():
    latency = reader(
        (1.0, (raw(read=(10, 1), write=(10, 1), stamp=50),)),
        (3.0, (raw(read=(20, 2), write=(20, 2), stamp=50),)),
        (5.0, (raw(read=(30, 3), write=(30, 3), stamp=40),)),
        (7.0, (raw(read=(40, 4), write=(40, 4), stamp=41),)),
    )
    latency.read()
    assert codes(latency.read()[0]) == [IssueCode.DISK_LATENCY_TIMING_INCOHERENT]
    # A local-time FILETIME moving backwards is never interpreted as a valid window.
    assert codes(latency.read()[0]) == [IssueCode.DISK_LATENCY_TIMING_INCOHERENT]
    assert latency.read()[0].completeness == "complete"


def test_split_provider_timestamps_within_one_sample_are_invalid():
    split = VolumeLatencyRaw(identity(), timer(1, 1, stamp=10), timer(1, 1, stamp=11))
    [result] = reader((1.0, (split,))).read()
    assert codes(result) == [IssueCode.INVALID_DISK_LATENCY_SAMPLE]


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        (VolumeFault.UNAVAILABLE, IssueCode.SOURCE_UNAVAILABLE),
        (VolumeFault.UNSUPPORTED, IssueCode.DISK_LATENCY_UNSUPPORTED),
        (VolumeFault.IDENTITY_CHANGED, IssueCode.VOLUME_IDENTITY_CHANGED),
    ],
)
def test_disappearance_drops_the_baseline_and_reappearance_is_a_first_sample(fault, code):
    latency = reader(
        (1.0, (raw(stamp=1),)),
        (3.0, (fault,)),
        (5.0, (raw(read=(10, 1), write=(10, 1), stamp=3),)),
    )
    latency.read()
    missing = latency.read()[0]
    assert missing.completeness == "unavailable" and codes(missing) == [code]
    assert values(missing) == (None,) * 5
    assert codes(latency.read()[0]) == [IssueCode.FIRST_DISK_LATENCY_SAMPLE]


@pytest.mark.parametrize(
    "batch",
    [
        OSError(GUID_PATH),
        LatencyBatch(float("nan"), (raw(stamp=2),)),
        LatencyBatch(3, (raw(stamp=2),)),
        LatencyBatch(True, (raw(stamp=2),)),
        LatencyBatch(3.0, ()),
        LatencyBatch(3.0, [raw(stamp=2)]),
        "PRIVATE",
    ],
)
def test_failed_or_malformed_batches_clear_every_baseline(batch):
    sources = (source(), source("resource-0d000002", "E:"))
    latency = reader(
        (1.0, (raw(stamp=1), raw(stamp=1))),
        batch,
        (5.0, (raw(read=(10, 1), write=(10, 1), stamp=3), raw(stamp=3))),
        sources=sources,
    )
    latency.read()
    failed = latency.read()
    assert all(item.completeness == "unavailable" and len(item.issues) == 1 for item in failed)
    assert all(
        codes(item)[0] in {IssueCode.SOURCE_UNAVAILABLE, IssueCode.INVALID_DISK_LATENCY_SAMPLE}
        for item in failed
    )
    assert [codes(item) for item in latency.read()] == [[IssueCode.FIRST_DISK_LATENCY_SAMPLE]] * 2
    assert all(GUID_PATH not in item.model_dump_json() for item in failed)


@pytest.mark.parametrize("bad", [True, -1, 2**63, 1.0, None, "5", float("nan")])
@pytest.mark.parametrize("field", ["ticks", "operations", "time_base", "timestamp"])
def test_invalid_native_values_are_unknown_and_never_retained(bad, field):
    if field == "timestamp" and bad == 2**63:
        bad = 2**64  # A raw FILETIME is unsigned 64-bit; only values beyond it are out of range.
    fields = {"ticks": 1, "operations": 1, "time_base": FREQUENCY, "timestamp": 1} | {field: bad}
    broken = VolumeLatencyRaw(
        identity(), AverageTimerSample(**fields), timer(1, 1, stamp=fields["timestamp"])
    )
    latency = reader(
        (1.0, (raw(stamp=1),)), (3.0, (broken,)), (5.0, (raw(read=(5, 2), write=(5, 2), stamp=3),))
    )
    latency.read()
    result = latency.read()[0]
    assert result.completeness == "unavailable" and codes(result) == [IssueCode.INVALID_DISK_LATENCY_SAMPLE]
    assert codes(latency.read()[0]) == [IssueCode.FIRST_DISK_LATENCY_SAMPLE]


@pytest.mark.parametrize(
    "broken",
    [
        raw(base=0),
        VolumeLatencyRaw(identity(), timer(1, 1, stamp=0), timer(1, 1, stamp=0)),
        VolumeLatencyRaw(VolumeIdentity("", DEVICE), timer(1, 1), timer(1, 1)),
        VolumeLatencyRaw(GUID_PATH, timer(1, 1), timer(1, 1)),
        object(),
    ],
)
def test_zero_frequency_timestamp_or_identity_is_invalid(broken):
    [result] = reader((1.0, (broken,))).read()
    assert codes(result) == [IssueCode.INVALID_DISK_LATENCY_SAMPLE]


def test_latency_beyond_the_contract_bound_is_invalid_not_clamped():
    latency = reader((1.0, (raw(stamp=1),)), (3.0, (raw(read=(2**62, 1), write=(1, 1), stamp=2),)))
    latency.read()
    [result] = latency.read()
    assert result.completeness == "unavailable" and codes(result) == [IssueCode.INVALID_DISK_LATENCY_SAMPLE]


def test_restart_has_no_baseline_and_volumes_are_independent():
    sources = (source(), source("resource-0d000002", "E:"))
    batches = [
        (1.0, (raw(stamp=1), raw(stamp=1))),
        (3.0, (raw(read=(10, 1), write=(10, 1), stamp=2), VolumeFault.UNAVAILABLE)),
    ]
    latency = reader(*batches, sources=sources)
    latency.read()
    complete, missing = latency.read()
    assert complete.completeness == "complete" and missing.completeness == "unavailable"
    restarted = reader((5.0, (raw(stamp=3), raw(stamp=3))), sources=sources)
    assert [codes(item) for item in restarted.read()] == [[IssueCode.FIRST_DISK_LATENCY_SAMPLE]] * 2


def test_unconfigured_reader_never_samples():
    driver = ScriptedLatencyDriver()
    assert DiskLatencyReader((), driver).read() == () and not driver.calls


# Configuration and privacy ----------------------------------------------------------------------


class _Text(str):
    pass


@pytest.mark.parametrize(
    "drive",
    [
        "D",
        "D:/x",
        "D:\\x",
        "\\\\server\\share",
        "1:",
        "DD:",
        "D:\n",
        " D:",
        "Ｄ:",
        "*:",
        "",
        None,
        b"D:",
        _Text("D:"),
    ],
)
def test_malformed_drive_selectors_are_refused_without_echo(drive):
    with pytest.raises(ValueError) as raised:
        DiskLatencySource("resource-0d000001", drive)
    assert "D:" not in str(raised.value) and "server" not in str(raised.value)


@pytest.mark.parametrize("alias", [b"resource-0d000001", _Text("resource-0d000001"), "disk-d", None])
def test_non_string_or_non_opaque_aliases_are_refused(alias):
    with pytest.raises((ValueError, ValidationError)):
        DiskLatencySource(alias, "D:")


@pytest.mark.parametrize(
    "alias",
    [
        GUID_PATH,
        GUID_PATH.lower(),
        DEVICE,
        "D:",
        "D:\\",
        "\\LogicalDisk(D:)\\Avg. Disk sec/Read",
        "resource-PRIVATE",
    ],
)
def test_invalid_string_alias_fails_with_a_fixed_error_that_renders_no_private_input(alias):
    with pytest.raises(ValueError) as raised:
        DiskLatencySource(alias, "D:")
    error = raised.value
    assert type(error) is ValueError and str(error) == "A configured opaque disk latency alias is required."
    # Neither a cause nor an implicit context carries the validation error that embeds the input.
    assert error.__cause__ is None and error.__context__ is None
    # Render the exception and any chain without stack frames, whose source lines are test code.
    rendered = "".join(traceback.format_exception(type(error), error, None)) + repr(error)
    for private in (*NATIVE_PRIVATE, alias, "HarddiskVolume", "Volume{", "PRIVATE", "validation error"):
        assert private not in rendered
    # Valid exact-string aliases remain accepted unchanged.
    assert DiskLatencySource("resource-0d000001", "D:").resource_id == "resource-0d000001"


def test_drive_selector_normalizes_and_stays_out_of_repr():
    for drive in ("d:", "D:/", "d:\\"):
        assert source(drive=drive).drive == "D:"
    configured = source()
    latency = DiskLatencyReader((configured,), ScriptedLatencyDriver())
    assert "D:" not in repr(configured) and "D:" not in repr(latency)


@pytest.mark.parametrize(
    "build",
    [
        lambda: DiskLatencyReader(
            tuple(source(f"resource-0d00000{n}", f"{'DEFGHIJKL'[n]}:") for n in range(9))
        ),
        lambda: DiskLatencyReader((source(), source(drive="E:"))),
        lambda: DiskLatencyReader((source(), source("resource-0d000002", "d:/"))),
        lambda: DiskLatencyReader([source()]),
        lambda: DiskLatencyReader(("resource-0d000001",)),
        lambda: DiskLatencyReader((source(),), max_interval_seconds=1),
        lambda: DiskLatencyReader((source(),), max_interval_seconds=3601),
        lambda: DiskLatencyReader((source(),), max_interval_seconds=float("nan")),
        lambda: DiskLatencyReader((source(),), max_interval_seconds=True),
    ],
)
def test_configuration_bounds_and_duplicates_are_rejected(build):
    with pytest.raises(ValueError) as raised:
        build()
    assert "D:" not in str(raised.value)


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


class SyntheticNetworkDriver:
    supported = True

    def interface_counters(self, interface):
        return InterfaceCounters(1, 2, 3, 4, 5, 6)


GUID = UUID("0f1e2d3c-4b5a-4968-8778-a1b2c3d4e5f6")


@pytest.mark.parametrize(
    "build",
    [
        lambda: WindowsMetricsReader(
            SyntheticWindowsDriver(),
            disks=(DiskSource("resource-0d000001", Path(Path(__file__).anchor)),),
            disk_latency=reader(),
        ),
        lambda: WindowsMetricsReader(
            SyntheticWindowsDriver(),
            network=NetworkInterfaceReader(
                (NetworkInterfaceSource("resource-0d000001", GUID),), SyntheticNetworkDriver()
            ),
            disk_latency=reader(),
        ),
        lambda: WindowsMetricsReader(SyntheticWindowsDriver(), disk_latency=object()),
    ],
)
def test_latency_aliases_are_a_third_disjoint_namespace(build):
    with pytest.raises(ValueError):
        build()


def test_latency_failure_is_independent_of_cpu_memory_disks_and_network(tmp_path):
    result = WindowsMetricsReader(
        SyntheticWindowsDriver(memory=OSError(GUID_PATH)),
        disks=(DiskSource("resource-0b000001", Path(tmp_path.anchor)),),
        disk_usage=lambda _: Usage(100, 70, 30),
        local_volume=lambda _: None,
        clock=lambda: CHECKED_AT,
        network=NetworkInterfaceReader(
            (NetworkInterfaceSource("resource-0a000001", GUID),), SyntheticNetworkDriver()
        ),
        disk_latency=reader(OSError(GUID_PATH)),
    ).read()
    assert result.memory.completeness == "unavailable" and result.disks[0].free_bytes == 30
    assert result.network[0].completeness == "complete"
    assert codes(result.disk_latency[0]) == [IssueCode.SOURCE_UNAVAILABLE]
    assert all(private not in result.model_dump_json() for private in NATIVE_PRIVATE)


def test_unsupported_windows_driver_still_reports_configured_latency_independently():
    latency = reader((1.0, (raw(stamp=1),)))
    result = WindowsMetricsReader(NativeWindowsMetricsDriver(platform="posix"), disk_latency=latency).read()
    assert codes(result.cpu)[0] == IssueCode.PLATFORM_UNSUPPORTED
    assert codes(result.disk_latency[0]) == [IssueCode.FIRST_DISK_LATENCY_SAMPLE]


def windows(*, latency=None, network=False):
    return WindowsMetricsReader(
        SyntheticWindowsDriver(),
        clock=lambda: CHECKED_AT,
        network=NetworkInterfaceReader(
            (NetworkInterfaceSource("resource-0a000001", GUID),), SyntheticNetworkDriver()
        )
        if network
        else None,
        disk_latency=latency,
    )


def test_disabled_latency_keeps_earlier_wire_shapes_for_older_consoles():
    legacy = {"checked_at", "cpu", "memory", "disks"}
    report = windows().read()
    assert set(json.loads(report.model_dump_json())) == legacy == set(report.model_dump())
    assert set(json.loads(windows(network=True).read().model_dump_json())) == legacy | {"network"}
    reopened = WindowsTelemetry.model_validate_json(report.model_dump_json(exclude_computed_fields=True))
    assert reopened == report and reopened.disk_latency == ()
    enabled = json.loads(windows(latency=reader((1.0, (raw(stamp=1),)))).read().model_dump_json())
    assert set(enabled) == legacy | {"disk_latency"}


def test_production_agent_app_composition_serves_latency_accepted_by_console_parser():
    latency = reader(
        (1.0, (raw(stamp=1), raw(stamp=1))),
        (
            3.0,
            (
                raw(read=(30_000, 3), write=(2**53 + 1, 2**53 + 1), stamp=2),
                raw(read=(0, 0), write=(9, 1), stamp=2),
            ),
        ),
        sources=(source(), source("resource-0d000002", "E:")),
    )
    agent = LocalAgentReader(windows=windows(latency=latency), clock=lambda: CHECKED_AT)
    with TestClient(create_agent_app(agent, SecretStr(KEY))) as client:
        first = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
        second = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert first.status_code == second.status_code == 200
    assert '"completed_writes":"9007199254740993"' in second.text
    assert all(private not in first.text + second.text for private in NATIVE_PRIVATE)
    parsed = HostMetricRuntime._parse(second.content).windows.disk_latency
    assert [item.resource_id for item in parsed] == ["resource-0d000001", "resource-0d000002"]
    assert parsed[0].completeness == "complete" and parsed[0].read_latency_ms == 1.0
    assert parsed[1].completeness == "partial" and codes(parsed[1]) == [IssueCode.NO_COMPLETED_READS]
    assert HostMetricRuntime._parse(first.content).windows.disk_latency[0].window_seconds is None


# Closed DTO states ------------------------------------------------------------------------------

COMPLETE = {
    "resource_id": "resource-0d000001",
    "completeness": "complete",
    "window_seconds": 2.0,
    "completed_reads": "3",
    "completed_writes": "4",
    "read_latency_ms": 1.5,
    "write_latency_ms": 0.0,
}
NULLS = dict.fromkeys(
    ("window_seconds", "completed_reads", "completed_writes", "read_latency_ms", "write_latency_ms")
)


def issue(*names):
    return tuple({"code": name} for name in names)


VALID = [
    COMPLETE,
    COMPLETE
    | {
        "completeness": "partial",
        "completed_reads": "0",
        "read_latency_ms": None,
        "issues": issue("no_completed_reads"),
    },
    COMPLETE
    | {
        "completeness": "partial",
        "completed_reads": "0",
        "completed_writes": "0",
        "read_latency_ms": None,
        "write_latency_ms": None,
        "issues": issue("no_completed_reads", "no_completed_writes"),
    },
    *(
        COMPLETE | NULLS | {"completeness": "partial", "issues": issue(code)}
        for code in (
            "first_disk_latency_sample",
            "stale_disk_latency_sample",
            "short_disk_latency_interval",
            "disk_latency_counter_reset",
            "disk_latency_timing_incoherent",
            "volume_identity_changed",
        )
    ),
    *(
        COMPLETE | NULLS | {"completeness": "unavailable", "issues": issue(code)}
        for code in (
            "platform_unsupported",
            "source_unavailable",
            "invalid_disk_latency_sample",
            "disk_latency_unsupported",
            "volume_identity_changed",
        )
    ),
]
INVALID = [
    COMPLETE | {"issues": issue("source_unavailable")},
    COMPLETE | {"read_latency_ms": None},
    COMPLETE | {"completed_reads": "0"},
    COMPLETE | {"completed_reads": None},
    COMPLETE | {"window_seconds": None},
    COMPLETE | {"window_seconds": 0.5},
    COMPLETE | {"window_seconds": 3601},
    COMPLETE | {"read_latency_ms": -0.1},
    COMPLETE | {"read_latency_ms": 3_600_000.5},
    COMPLETE | {"read_latency_ms": True},
    COMPLETE | {"completed_reads": 3},
    COMPLETE | {"completed_reads": "03"},
    COMPLETE | {"completed_reads": "-1"},
    COMPLETE | {"completed_reads": str(2**64)},
    COMPLETE | {"unit": "seconds"},
    COMPLETE | {"latency_semantics": "mean_of_all_io"},
    COMPLETE | {"drive": "D:"},
    COMPLETE | {"completeness": "partial"},
    COMPLETE | {"completeness": "partial", "issues": issue("no_completed_reads")},
    COMPLETE | {"completeness": "partial", "completed_reads": "0", "read_latency_ms": None},
    COMPLETE
    | {
        "completeness": "partial",
        "completed_reads": "0",
        "read_latency_ms": None,
        "issues": issue("no_completed_writes"),
    },
    COMPLETE
    | {
        "completeness": "partial",
        "completed_reads": "0",
        "read_latency_ms": None,
        "issues": issue("no_completed_reads", "source_unavailable"),
    },
    COMPLETE | {"completeness": "partial", "completed_reads": "0", "issues": issue("no_completed_reads")},
    COMPLETE | {"completeness": "unavailable", "issues": issue("source_unavailable")},
    COMPLETE | NULLS | {"completeness": "partial", "issues": ()},
    COMPLETE | NULLS | {"completeness": "partial", "issues": issue("source_unavailable")},
    COMPLETE
    | NULLS
    | {"completeness": "partial", "issues": issue("first_disk_latency_sample", "stale_disk_latency_sample")},
    COMPLETE | NULLS | {"completeness": "partial", "issues": issue("no_completed_reads")},
    COMPLETE | NULLS | {"completeness": "unavailable", "issues": ()},
    COMPLETE | NULLS | {"completeness": "unavailable", "issues": issue("first_disk_latency_sample")},
    COMPLETE | NULLS | {"completeness": "unavailable", "issues": issue("invalid_network_sample")},
    COMPLETE
    | NULLS
    | {"completeness": "unavailable", "issues": issue("source_unavailable"), "completed_reads": "0"},
    COMPLETE | NULLS | {"completeness": "complete"},
]


@pytest.mark.parametrize("fields", VALID)
def test_each_closed_state_is_accepted(fields):
    DiskLatencyMeasurement.model_validate(fields)
    DiskLatencyMeasurement.model_validate_json(json.dumps(fields), strict=True)


@pytest.mark.parametrize("fields", INVALID)
def test_contradictory_states_and_values_are_refused(fields):
    with pytest.raises(ValidationError):
        DiskLatencyMeasurement.model_validate_json(json.dumps(fields), strict=True)


def test_nonfinite_latency_is_refused_by_the_model():
    for value in (math.inf, math.nan):
        with pytest.raises(ValidationError):
            DiskLatencyMeasurement.model_validate(COMPLETE | {"read_latency_ms": value})
