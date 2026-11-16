from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

import pytest

from app.agent import (
    DiskSource,
    NativeWindowsMetricsDriver,
    PhysicalMemory,
    SystemTimes,
    WindowsMetricsReader,
)
from app.agent.models import IssueCode
from app.agent.native_windows import NativeLocalVolumeAdmission

CHECKED_AT = datetime(2026, 10, 8, tzinfo=timezone.utc)
SENTINEL = "private-host user-name D:/secret/root token-secret"
Usage = namedtuple("Usage", "total used free")


class SyntheticVolumeApi:
    def __init__(self, drive_type=3, device="\\Device\\HarddiskVolume1"):
        self.drive_type = drive_type
        self.device = device
        self.calls = []

    def GetDriveTypeW(self, root):
        self.calls.append(("type", root))
        return self.drive_type

    def QueryDosDeviceW(self, drive, buffer, size):
        self.calls.append(("mapping", drive))
        assert size == len(buffer)
        if self.device is None:
            return 0
        buffer.value = self.device
        return len(self.device) + 2


def synthetic_volume_admission(api=None):
    admission = NativeLocalVolumeAdmission()
    admission._kernel32 = api if api is not None else SyntheticVolumeApi()
    return admission


class SyntheticDriver:
    supported = True

    def __init__(
        self,
        samples=(),
        memory=PhysicalMemory(1000, 250),  # noqa: B008  # frozen dataclass; the shared default is immutable
    ):
        self.samples = iter(samples)
        self.memory = memory
        self.cpu_reads = 0

    def system_times(self):
        self.cpu_reads += 1
        sample = next(self.samples)
        if isinstance(sample, Exception):
            raise sample
        return sample

    def physical_memory(self):
        if isinstance(self.memory, Exception):
            raise self.memory
        return self.memory


def reader_for(samples, ticks, **kwargs):
    iterator = iter(ticks)
    driver = SyntheticDriver(samples)
    return WindowsMetricsReader(driver, monotonic=lambda: next(iterator), clock=lambda: CHECKED_AT, **kwargs)


def test_cpu_is_actual_delta_with_kernel_including_idle_and_no_first_delay():
    reader = reader_for([SystemTimes(20, 60, 40), SystemTimes(30, 110, 90)], [1.0, 3.5])
    first = reader.read()
    assert first.cpu.utilization_percent is None
    assert first.cpu.window_seconds is None
    assert first.cpu.issues[0].code == IssueCode.FIRST_CPU_SAMPLE
    actual = reader.read()
    assert actual.cpu.utilization_percent == 90
    assert actual.cpu.window_seconds == 2.5
    assert actual.cpu.completeness == "complete"
    assert actual.checked_at == CHECKED_AT
    assert actual.memory.used_bytes == 750
    assert actual.memory.unit == "bytes"


@pytest.mark.parametrize(
    ("second", "elapsed", "reason"),
    [
        (SystemTimes(20, 60, 40), 2, IssueCode.INVALID_CPU_SAMPLE),
        (SystemTimes(10, 50, 30), 2, IssueCode.INVALID_CPU_SAMPLE),
        (SystemTimes(40, 70, 50), 2, IssueCode.INVALID_CPU_SAMPLE),
        (SystemTimes(30, 110, 90), 0, IssueCode.INVALID_CPU_SAMPLE),
        (SystemTimes(30, 110, 90), -1, IssueCode.INVALID_CPU_SAMPLE),
        (SystemTimes(30, 110, 90), 121, IssueCode.STALE_CPU_SAMPLE),
        (SystemTimes(True, 110, 90), 2, IssueCode.INVALID_CPU_SAMPLE),
        (SystemTimes(-1, 110, 90), 2, IssueCode.INVALID_CPU_SAMPLE),
        (SystemTimes(30, 2**64, 90), 2, IssueCode.INVALID_CPU_SAMPLE),
    ],
)
def test_cpu_invalid_reset_stale_and_nonpositive_deltas_stay_unknown(second, elapsed, reason):
    reader = reader_for([SystemTimes(20, 60, 40), second], [10.0, 10.0 + elapsed])
    reader.read()
    cpu = reader.read().cpu
    assert cpu.utilization_percent is None
    assert cpu.window_seconds is None
    assert cpu.completeness != "complete"
    assert cpu.issues[0].code == reason


def test_observed_idle_can_be_zero_but_failed_cpu_clears_baseline():
    reader = reader_for(
        [SystemTimes(20, 60, 40), SystemTimes(120, 160, 40), OSError(SENTINEL), SystemTimes(130, 170, 50)],
        [1.0, 2.0, 4.0],
    )
    reader.read()
    assert reader.read().cpu.utilization_percent == 0
    failed = reader.read()
    assert failed.cpu.utilization_percent is None
    assert SENTINEL not in failed.model_dump_json()
    assert reader.read().cpu.issues[0].code == IssueCode.FIRST_CPU_SAMPLE


@pytest.mark.parametrize("tick", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_sample_time_is_unknown(tick):
    cpu = reader_for([SystemTimes(20, 60, 40)], [tick]).read().cpu
    assert cpu.utilization_percent is None
    assert cpu.issues[0].code == IssueCode.INVALID_CPU_SAMPLE


@pytest.mark.parametrize(
    "memory",
    [
        PhysicalMemory(0, 0),
        PhysicalMemory(10, 11),
        PhysicalMemory(-1, 0),
        PhysicalMemory(True, 0),
        PhysicalMemory(2**64, 0),
        PhysicalMemory(10, float("nan")),
    ],
)
def test_invalid_memory_is_unknown_without_fabricated_zero(memory):
    result = WindowsMetricsReader(SyntheticDriver([SystemTimes(0, 0, 0)], memory=memory)).read()
    assert result.memory.total_bytes is None
    assert result.memory.available_bytes is None
    assert result.memory.used_bytes is None
    assert result.memory.issues[0].code == IssueCode.INVALID_MEMORY_SAMPLE


def test_disk_and_memory_failures_preserve_independent_sources_and_omit_paths(tmp_path):
    driver = SyntheticDriver([SystemTimes(0, 10, 10)], memory=OSError(SENTINEL))
    calls = []

    def disk_usage(path):
        calls.append(path)
        if len(calls) == 1:
            raise OSError(SENTINEL)
        return Usage(100, 70, 30)

    result = WindowsMetricsReader(
        driver,
        disks=(
            DiskSource("resource-00000001", Path(tmp_path.anchor)),
            DiskSource("resource-00000002", Path(tmp_path.anchor)),
        ),
        disk_usage=disk_usage,
        local_volume=synthetic_volume_admission(),
    ).read()
    assert result.cpu.issues[0].code == IssueCode.FIRST_CPU_SAMPLE
    assert result.memory.completeness == "unavailable"
    assert result.disks[0].total_bytes is None
    assert result.disks[1].free_bytes == 30
    assert result.disks[1].completeness == "complete"
    serialized = result.model_dump_json()
    assert SENTINEL not in serialized
    assert str(tmp_path) not in serialized
    assert "private" not in serialized


@pytest.mark.parametrize(
    "usage",
    [
        Usage(0, 0, 0),
        Usage(100, 60, 50),
        Usage(100, -1, 101),
        Usage(100, 60, float("inf")),
        Usage(100, True, 99),
    ],
)
def test_invalid_disk_counters_remain_unknown(tmp_path, usage):
    result = WindowsMetricsReader(
        SyntheticDriver([SystemTimes(0, 0, 0)]),
        disks=(DiskSource("resource-00000001", Path(tmp_path.anchor)),),
        disk_usage=lambda _: usage,
        local_volume=synthetic_volume_admission(),
    ).read()
    assert result.disks[0].used_bytes is None
    assert result.disks[0].issues[0].code == IssueCode.INVALID_DISK_SAMPLE


def test_unsupported_platform_never_samples_disk_or_native_api(tmp_path):
    def forbidden(_):
        pytest.fail("Unsupported platform must not read a disk.")

    result = WindowsMetricsReader(
        NativeWindowsMetricsDriver(platform="posix"),
        disks=(DiskSource("resource-00000001", Path(tmp_path.anchor)),),
        disk_usage=forbidden,
        local_volume=forbidden,
    ).read()
    assert result.cpu.utilization_percent is None
    assert result.memory.total_bytes is None
    assert result.disks[0].total_bytes is None
    assert result.cpu.issues[0].code == IssueCode.PLATFORM_UNSUPPORTED


def test_native_driver_uses_win32_structures_without_sampling_host():
    import ctypes

    from app.agent.native_windows import _FileTime, _MemoryStatus

    class Api:
        @staticmethod
        def GetActiveProcessorGroupCount():
            return 1

        @staticmethod
        def GetSystemTimes(idle, kernel, user):
            for pointer, low, high in ((idle, 4, 1), (kernel, 8, 2), (user, 16, 3)):
                result = ctypes.cast(pointer, ctypes.POINTER(_FileTime)).contents
                result.low, result.high = low, high
            return 1

        @staticmethod
        def GlobalMemoryStatusEx(pointer):
            result = ctypes.cast(pointer, ctypes.POINTER(_MemoryStatus)).contents
            assert result.length == 64
            result.total_physical, result.available_physical = 4096, 1024
            return 1

    driver = NativeWindowsMetricsDriver(platform="nt")
    driver._kernel32 = Api()
    assert driver.system_times() == SystemTimes((1 << 32) + 4, (2 << 32) + 8, (3 << 32) + 16)
    assert driver.physical_memory() == PhysicalMemory(4096, 1024)


@pytest.mark.parametrize("group_counts", [(2,), (1, 2), (0,)])
def test_native_processor_group_scope_is_fail_closed_with_independent_memory_and_disks(
    tmp_path, group_counts
):
    import ctypes

    from app.agent.native_windows import _FileTime, _MemoryStatus

    class Api:
        def __init__(self):
            self.groups = iter(group_counts)
            self.cpu_calls = 0

        def GetActiveProcessorGroupCount(self):
            return next(self.groups)

        def GetSystemTimes(self, idle, kernel, user):
            self.cpu_calls += 1
            for pointer in (idle, kernel, user):
                ctypes.cast(pointer, ctypes.POINTER(_FileTime)).contents.low = 10
            return 1

        @staticmethod
        def GlobalMemoryStatusEx(pointer):
            status = ctypes.cast(pointer, ctypes.POINTER(_MemoryStatus)).contents
            status.total_physical, status.available_physical = 4096, 1024
            return 1

    api = Api()
    driver = NativeWindowsMetricsDriver(platform="nt")
    driver._kernel32 = api
    result = WindowsMetricsReader(
        driver,
        disks=(DiskSource("resource-00000001", Path(tmp_path.anchor)),),
        disk_usage=lambda _: Usage(100, 70, 30),
        local_volume=synthetic_volume_admission(),
        clock=lambda: CHECKED_AT,
    ).read()
    assert api.cpu_calls == (1 if group_counts == (1, 2) else 0)
    assert result.cpu.utilization_percent is None
    assert result.cpu.window_seconds is None
    assert result.cpu.completeness == "unavailable"
    expected = IssueCode.SOURCE_UNAVAILABLE if group_counts == (0,) else IssueCode.CPU_SCOPE_UNSUPPORTED
    assert result.cpu.issues[0].code == expected
    assert result.memory.used_bytes == 3072
    assert result.memory.completeness == "complete"
    assert result.disks[0].free_bytes == 30
    assert result.disks[0].completeness == "complete"


def test_cpu_scope_failure_discards_existing_baseline():
    from app.agent.native_windows import CpuScopeUnavailable

    reader = reader_for(
        [SystemTimes(20, 60, 40), CpuScopeUnavailable(SENTINEL), SystemTimes(30, 110, 90)],
        [1.0, 3.0],
    )
    reader.read()
    unavailable = reader.read()
    assert unavailable.cpu.issues[0].code == IssueCode.CPU_SCOPE_UNSUPPORTED
    assert SENTINEL not in unavailable.model_dump_json()
    assert reader.read().cpu.issues[0].code == IssueCode.FIRST_CPU_SAMPLE


@pytest.mark.parametrize("drive_type", [0, 1, 2, 4, 5, 6, 7])
def test_nonlocal_volume_is_denied_before_disk_io(drive_type):
    api = SyntheticVolumeApi(drive_type)
    disk_calls = []
    root = PureWindowsPath("Z:/")
    result = WindowsMetricsReader(
        SyntheticDriver([SystemTimes(0, 10, 10)]),
        disks=(DiskSource("resource-00000001", root),),
        local_volume=synthetic_volume_admission(api),
        disk_usage=lambda path: disk_calls.append(path),
    ).read()
    assert disk_calls == []
    assert api.calls == [("type", "Z:\\")]
    assert result.disks[0].completeness == "unavailable"
    assert result.disks[0].total_bytes is None
    assert result.disks[0].issues[0].code == IssueCode.SOURCE_UNAVAILABLE
    assert str(root) not in result.model_dump_json()


@pytest.mark.parametrize("device", [None, "\\??\\D:\\private\\junction", "\\Device\\Mup\\host\\share"])
def test_redirected_or_unverified_fixed_volume_is_denied_before_disk_io(device):
    api = SyntheticVolumeApi(device=device)
    disk_calls = []
    result = WindowsMetricsReader(
        SyntheticDriver([SystemTimes(0, 10, 10)]),
        disks=(DiskSource("resource-00000001", PureWindowsPath("Z:/")),),
        local_volume=synthetic_volume_admission(api),
        disk_usage=lambda path: disk_calls.append(path),
    ).read()
    assert disk_calls == []
    assert api.calls == [("type", "Z:\\"), ("mapping", "Z:")]
    assert result.disks[0].completeness == "unavailable"
    assert device is None or device not in result.model_dump_json()


@pytest.mark.parametrize("root", ["D:/private/junction", "D:/private/..", "//private-host/share/"])
def test_windows_disk_descendants_and_unc_roots_are_rejected_lexically(root):
    with pytest.raises(ValueError, match="configured local absolute disk root"):
        DiskSource("resource-00000001", PureWindowsPath(root))


def test_fixed_volume_admission_precedes_disk_io_and_is_rechecked_each_sample():
    api = SyntheticVolumeApi()
    root = PureWindowsPath("D:/")
    disk_calls = []

    def disk_usage(path):
        assert api.calls[-2:] == [("type", "D:\\"), ("mapping", "D:")]
        disk_calls.append(path)
        return Usage(100, 70, 30)

    reader = WindowsMetricsReader(
        SyntheticDriver([SystemTimes(0, 10, 10), SystemTimes(0, 20, 20)]),
        disks=(DiskSource("resource-00000001", root),),
        local_volume=synthetic_volume_admission(api),
        disk_usage=disk_usage,
    )
    assert reader.read().disks[0].free_bytes == 30
    api.drive_type = 4
    denied = reader.read().disks[0]
    assert denied.completeness == "unavailable"
    assert denied.total_bytes is None
    assert disk_calls == [root]
    assert api.calls[-1] == ("type", "D:\\")
