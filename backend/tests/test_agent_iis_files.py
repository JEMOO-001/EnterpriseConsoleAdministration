import os
import sys
from datetime import datetime, timezone
from io import BytesIO
from pathlib import PureWindowsPath
from types import SimpleNamespace

import pytest

from app.agent import IisLogSource, IisReadLimits, IisW3cReader, secure_files
from app.agent import iis as iis_module
from app.agent.models import IssueCode
from app.agent.native_windows import NativeLocalVolumeAdmission

DATA = (
    b"#Fields: date time time-taken sc-status sc-substatus sc-win32-status\n2026-10-08 12:00:00 17 200 0 0\n"
)
RESOURCE = "resource-00000001"


def source(root, relative_file="u_ex261008.log", *, trusted=True):
    return IisLogSource(RESOURCE, root, relative_file, trusted_root=trusted)


def test_real_reader_reads_only_explicit_file_and_returns_opaque_projection(tmp_path):
    (tmp_path / "u_ex261008.log").write_bytes(DATA)
    (tmp_path / "not-configured.log").write_text("private unconfigured source")
    checked_at = datetime(2026, 10, 8, tzinfo=timezone.utc)
    result = IisW3cReader((source(tmp_path),), clock=lambda: checked_at).read()
    assert result.checked_at == checked_at
    assert result.files[0].completeness == "complete"
    assert result.files[0].records[0].duration_ms == 17
    assert result.files[0].bytes_read == len(DATA)
    assert str(tmp_path) not in result.model_dump_json()
    assert "u_ex261008" not in result.model_dump_json()


@pytest.mark.parametrize(
    "relative",
    [
        "../escape.log",
        "sub/../../escape.log",
        "/escape.log",
        "C:\\escape.log",
        "C:escape.log",
        "\\\\private-host\\share\\escape.log",
        "\\escape.log",
        "sub\\..\\escape.log",
        "sub//escape.log",
        "private.log:secret",
        "sub/./escape.log",
        "private.log.",
    ],
)
def test_traversal_absolute_and_alternate_stream_paths_rejected_before_open(tmp_path, monkeypatch, relative):
    def forbidden(*_):
        pytest.fail("Rejected path must not open any target.")

    monkeypatch.setattr(secure_files, "_open_windows", forbidden)
    monkeypatch.setattr(secure_files, "_open_posix", forbidden)
    result = IisW3cReader((source(tmp_path, relative),)).read()
    assert result.files[0].records == ()
    assert result.files[0].issues[0].code == IssueCode.FILE_REJECTED
    assert relative not in result.model_dump_json()


def test_untrusted_root_rejected_before_any_open(tmp_path, monkeypatch):
    def forbidden(*_):
        pytest.fail("Untrusted root must not open any target.")

    monkeypatch.setattr(secure_files, "_open_windows", forbidden)
    monkeypatch.setattr(secure_files, "_open_posix", forbidden)
    result = IisW3cReader((source(tmp_path, trusted=False),)).read()
    assert result.files[0].completeness == "unavailable"
    assert result.files[0].issues[0].code == IssueCode.FILE_REJECTED


@pytest.mark.parametrize("link_kind", ["file", "directory", "root"])
def test_symlink_escape_has_no_returned_records(tmp_path, link_kind):
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    (outside / "secret.log").write_bytes(DATA)
    try:
        if link_kind == "file":
            (allowed / "link.log").symlink_to(outside / "secret.log")
            configured = source(allowed, "link.log")
        elif link_kind == "directory":
            (allowed / "link").symlink_to(outside, target_is_directory=True)
            configured = source(allowed, "link/secret.log")
        else:
            (tmp_path / "root-link").symlink_to(outside, target_is_directory=True)
            configured = source(tmp_path / "root-link", "secret.log")
    except OSError:
        pytest.skip("Synthetic symlink creation is unavailable under this Windows account.")
    result = IisW3cReader((configured,)).read()
    assert result.files[0].records == ()
    assert result.files[0].issues[0].code == IssueCode.FILE_REJECTED


def test_changed_and_byte_limited_temporary_file_are_disclosed(tmp_path, monkeypatch):
    (tmp_path / "u_ex261008.log").write_bytes(DATA + DATA)
    real_fstat = os.fstat
    count = 0

    def changed_stat(descriptor):
        nonlocal count
        count += 1
        result = real_fstat(descriptor)
        return SimpleNamespace(st_size=result.st_size, st_mtime_ns=result.st_mtime_ns + count)

    monkeypatch.setattr(iis_module, "os", SimpleNamespace(fstat=changed_stat))
    result = IisW3cReader((source(tmp_path),), limits=IisReadLimits(max_bytes=len(DATA))).read().files[0]
    assert result.bytes_read == len(DATA)
    assert len(result.records) == 1
    assert result.completeness == "partial"
    assert {issue.code for issue in result.issues} == {IssueCode.FILE_CHANGED, IssueCode.INPUT_LIMIT}


def test_missing_file_keeps_other_file_evidence(tmp_path):
    (tmp_path / "valid.log").write_bytes(DATA)
    result = IisW3cReader(
        (source(tmp_path), IisLogSource("resource-00000002", tmp_path, "valid.log", trusted_root=True))
    ).read()
    assert result.files[0].completeness == "unavailable"
    assert result.files[1].completeness == "complete"
    assert result.files[1].records[0].status == 200


def test_unexpected_file_error_is_fixed_and_private(tmp_path, monkeypatch):
    private = "private-token D:/secret/host private-user raw-log-line"

    def failed(_):
        raise RuntimeError(private)

    monkeypatch.setattr(iis_module, "open_trusted_file", failed)
    result = IisW3cReader((source(tmp_path),)).read()
    assert result.files[0].issues[0].code == IssueCode.SOURCE_UNAVAILABLE
    assert private not in result.model_dump_json()


def test_windows_reparse_component_is_rejected_before_descendant_open(monkeypatch, tmp_path):
    """Synthetic handle metadata verifies junction rejection even without symlink privilege."""
    import ctypes

    class Api:
        calls = []

        @classmethod
        def CreateFileW(cls, path, access, share, _, disposition, flags, template):
            cls.calls.append((path, access, share, flags))
            assert share == 3  # no delete sharing
            assert flags & 0x00200000  # do not follow this component
            return 42

        @staticmethod
        def GetFileInformationByHandleEx(handle, info_class, buffer, size):
            assert info_class == 9
            value = ctypes.cast(buffer, ctypes.POINTER(secure_files._AttributeTag)).contents
            value.attributes = 0x410  # directory + reparse point (symlink/junction)
            return 1

        @staticmethod
        def CloseHandle(handle):
            return 1

    file_api = secure_files._WindowsFileApi.__new__(secure_files._WindowsFileApi)
    file_api._api = Api()
    with pytest.raises(secure_files.FileBoundaryError):
        file_api.open(tmp_path / "junction", directory=True)
    assert len(Api.calls) == 1


@pytest.mark.parametrize("drive_type", [0, 1, 2, 4, 5, 6, 7])
def test_windows_nonlocal_volume_is_denied_before_any_file_api(monkeypatch, drive_type):
    calls = []

    class Api:
        def GetDriveTypeW(self, root):
            calls.append(("type", root))
            return drive_type

        def QueryDosDeviceW(self, *_):
            pytest.fail("Rejected drive type must not query another mapping.")

    def forbidden():
        pytest.fail("Rejected volume must not initialize or open a file API.")

    admission = NativeLocalVolumeAdmission()
    admission._kernel32 = Api()
    monkeypatch.setattr(secure_files, "_WindowsFileApi", forbidden)
    root = PureWindowsPath("Z:/private-iis-logs")
    with pytest.raises(secure_files.FileBoundaryError, match="Configured file rejected"):
        with secure_files._open_windows(root, ("private.log",), local_volume=admission):
            pytest.fail("Rejected volume must not yield file content.")
    assert calls == [("type", "Z:\\")]


def test_windows_redirected_fixed_drive_is_denied_before_any_file_api(monkeypatch):
    calls = []

    class Api:
        def GetDriveTypeW(self, root):
            calls.append(("type", root))
            return 3

        def QueryDosDeviceW(self, drive, buffer, size):
            calls.append(("mapping", drive))
            buffer.value = "\\??\\D:\\private\\junction"
            return len(buffer.value) + 2

    def forbidden():
        pytest.fail("Redirected volume must not initialize or open a file API.")

    admission = NativeLocalVolumeAdmission()
    admission._kernel32 = Api()
    monkeypatch.setattr(secure_files, "_WindowsFileApi", forbidden)
    with pytest.raises(secure_files.FileBoundaryError):
        with secure_files._open_windows(
            PureWindowsPath("Z:/private-iis-logs"), ("private.log",), local_volume=admission
        ):
            pytest.fail("Redirected volume must not yield file content.")
    assert calls == [("type", "Z:\\"), ("mapping", "Z:")]


@pytest.mark.parametrize("reparse_component", [False, True])
def test_windows_local_volume_is_admitted_before_pinned_component_opens(monkeypatch, reparse_component):
    root = PureWindowsPath("D:/approved-iis-logs")
    calls = []

    class VolumeApi:
        def GetDriveTypeW(self, volume):
            calls.append(("type", volume))
            return 3

        def QueryDosDeviceW(self, drive, buffer, size):
            calls.append(("mapping", drive))
            buffer.value = "\\Device\\HarddiskVolume1"
            return len(buffer.value) + 2

    class FileApi:
        def __init__(self):
            assert calls == [("type", "D:\\"), ("mapping", "D:")]

        def open(self, path, *, directory):
            calls.append(("open", str(path), directory))
            if reparse_component and str(path) == str(root):
                raise secure_files.FileBoundaryError("Configured file rejected.")
            return len(calls)

        def final_path(self, handle):
            calls.append(("final", handle))
            return os.path.normcase(str(root / "private.log"))

        def close(self, handle):
            calls.append(("close", handle))

    def transfer(handle, flags):
        calls.append(("transfer", handle))
        return 42

    def fdopen(descriptor, mode):
        calls.append(("stream", descriptor))
        assert descriptor == 42 and mode == "rb"
        return BytesIO(DATA)

    admission = NativeLocalVolumeAdmission()
    admission._kernel32 = VolumeApi()
    monkeypatch.setattr(secure_files, "_WindowsFileApi", FileApi)
    monkeypatch.setitem(sys.modules, "msvcrt", SimpleNamespace(open_osfhandle=transfer))
    monkeypatch.setattr(
        secure_files,
        "os",
        SimpleNamespace(
            path=os.path, O_RDONLY=os.O_RDONLY, O_BINARY=getattr(os, "O_BINARY", 0), fdopen=fdopen
        ),
    )
    if reparse_component:
        with pytest.raises(secure_files.FileBoundaryError):
            with secure_files._open_windows(root, ("private.log",), local_volume=admission):
                pytest.fail("Rejected component must not yield file content.")
        assert [call for call in calls if call[0] == "open"] == [
            ("open", "D:\\", True),
            ("open", str(root), True),
        ]
        assert not any(call[0] in {"final", "transfer", "stream"} for call in calls)
        assert calls[-1] == ("close", 3)
    else:
        with secure_files._open_windows(root, ("private.log",), local_volume=admission) as stream:
            assert stream.read() == DATA
        assert [call for call in calls if call[0] == "open"] == [
            ("open", "D:\\", True),
            ("open", str(root), True),
            ("open", str(root / "private.log"), False),
        ]
        assert [call for call in calls if call[0] == "close"] == [("close", 4), ("close", 3)]
