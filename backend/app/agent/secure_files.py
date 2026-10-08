"""Read-only opens anchored to trusted local directories, rejecting link traversal."""

import ctypes
import os
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePath, PureWindowsPath
from typing import BinaryIO

from pydantic import TypeAdapter

from .models import OpaqueResourceId
from .native_windows import NativeLocalVolumeAdmission


class FileBoundaryError(OSError):
    """Only the fixed file-rejected code may cross the response boundary."""


@dataclass(frozen=True)
class IisLogSource:
    resource_id: str
    root: Path
    relative_file: str
    trusted_root: bool = False

    def __post_init__(self) -> None:
        TypeAdapter(OpaqueResourceId).validate_python(self.resource_id)

    def components(self) -> tuple[str, ...]:
        """Validate lexically before opening any directory or file."""
        windows = PureWindowsPath(self.relative_file)
        parts = self.relative_file.replace("\\", "/").split("/")
        if (
            not self.trusted_root
            or not self.root.is_absolute()
            or PureWindowsPath(str(self.root)).drive.startswith("\\\\")
            or windows.drive
            or windows.root
            or len(parts) > 16
            or any(
                not part
                or part in {".", ".."}
                or len(part) > 128
                or part.endswith((".", " "))
                or ":" in part
                or any(ord(char) < 32 for char in part)
                for part in parts
            )
        ):
            raise FileBoundaryError("Configured file rejected.")
        return tuple(parts)


@contextmanager
def open_trusted_file(source: IisLogSource) -> Iterator[BinaryIO]:
    """No contents are read until every directory and the final handle is verified."""
    parts = source.components()
    if os.name == "nt":
        with _open_windows(source.root, parts) as stream:
            yield stream
    else:
        with _open_posix(source.root, parts) as stream:
            yield stream


@contextmanager
def _open_posix(root: Path, parts: tuple[str, ...]) -> Iterator[BinaryIO]:
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise FileBoundaryError("Safe file opens are unsupported.")
    handles: list[int] = []
    try:
        directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        handles.append(os.open(root.anchor, directory_flags))
        for component in (*root.parts[1:], *parts[:-1]):
            if component in {".", ".."}:
                raise FileBoundaryError("Configured file rejected.")
            handles.append(os.open(component, directory_flags, dir_fd=handles[-1]))
        handle = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=handles[-1])
        handles.append(handle)
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise FileBoundaryError("Configured file rejected.")
        handles.pop()
        with os.fdopen(handle, "rb") as stream:
            yield stream
    except OSError as exc:
        raise FileBoundaryError("Configured file rejected.") from exc
    finally:
        for handle in reversed(handles):
            os.close(handle)


class _AttributeTag(ctypes.Structure):
    _fields_ = [("attributes", ctypes.c_uint32), ("reparse_tag", ctypes.c_uint32)]


class _WindowsFileApi:
    def __init__(self) -> None:
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateFileW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        api.CreateFileW.restype = ctypes.c_void_p
        api.GetFileInformationByHandleEx.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_uint32,
        ]
        api.GetFileInformationByHandleEx.restype = ctypes.c_int
        api.GetFinalPathNameByHandleW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
        ]
        api.GetFinalPathNameByHandleW.restype = ctypes.c_uint32
        api.CloseHandle.argtypes = [ctypes.c_void_p]
        api.CloseHandle.restype = ctypes.c_int
        self._api = api

    def open(self, path: Path, *, directory: bool) -> int:
        # OPEN_REPARSE_POINT prevents following this component. No FILE_SHARE_DELETE
        # pins each directory against replacement while descendants are opened.
        handle = self._api.CreateFileW(
            str(path), 0x80 if directory else 0x80000000, 0x3, None, 3, 0x02200000, None
        )
        if handle == ctypes.c_void_p(-1).value or handle is None:
            raise FileBoundaryError("Configured file rejected.")
        try:
            tag = _AttributeTag()
            if not self._api.GetFileInformationByHandleEx(handle, 9, ctypes.byref(tag), ctypes.sizeof(tag)):
                raise FileBoundaryError("Configured file rejected.")
            if tag.attributes & 0x400 or bool(tag.attributes & 0x10) != directory:
                raise FileBoundaryError("Configured file rejected.")
            return handle
        except Exception:
            self.close(handle)
            raise

    def final_path(self, handle: int) -> str:
        size = self._api.GetFinalPathNameByHandleW(handle, None, 0, 0)
        if not 0 < size <= 32_768:
            raise FileBoundaryError("Configured file rejected.")
        buffer = ctypes.create_unicode_buffer(size + 1)
        written = self._api.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 0)
        if not 0 < written < len(buffer):
            raise FileBoundaryError("Configured file rejected.")
        value = buffer.value
        if value.startswith("\\\\?\\"):
            value = value[4:]
        return os.path.normcase(value)

    def close(self, handle: int) -> None:
        self._api.CloseHandle(handle)


@contextmanager
def _open_windows(
    root: Path,
    parts: tuple[str, ...],
    *,
    local_volume: Callable[[PurePath], None] | None = None,
) -> Iterator[BinaryIO]:
    handles: list[int] = []
    try:
        admission = local_volume if local_volume is not None else NativeLocalVolumeAdmission()
        admission(root)
        import msvcrt

        api = _WindowsFileApi()
        current = PureWindowsPath(root.anchor)
        handles.append(api.open(current, directory=True))
        for component in (*root.parts[1:], *parts[:-1]):
            if component in {".", ".."}:
                raise FileBoundaryError("Configured file rejected.")
            current /= component
            handles.append(api.open(current, directory=True))
        target = current / parts[-1]
        handle = api.open(target, directory=False)
        handles.append(handle)
        expected = os.path.normcase(str(root.joinpath(*parts)))
        if api.final_path(handle) != expected:
            raise FileBoundaryError("Configured file rejected.")
        # Transfer ownership to the CRT only after verification; directories stay
        # pinned until the read-only stream has closed.
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        handles.pop()
        with os.fdopen(descriptor, "rb") as stream:
            yield stream
    except OSError as exc:
        raise FileBoundaryError("Configured file rejected.") from exc
    finally:
        for handle in reversed(handles):
            api.close(handle)
