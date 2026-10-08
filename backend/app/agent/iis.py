"""Explicit configured files only; no discovery, client paths or live tail."""

import os
from collections.abc import Callable
from datetime import datetime, timezone

from .iis_parser import IisReadLimits, IisW3cParser
from .models import IisFileTelemetry, IisTelemetry, IssueCode, issues
from .secure_files import FileBoundaryError, IisLogSource, open_trusted_file


class IisW3cReader:
    def __init__(
        self,
        sources: tuple[IisLogSource, ...],
        *,
        limits: IisReadLimits | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        if len(sources) > 16 or len({source.resource_id for source in sources}) != len(sources):
            raise ValueError("At most sixteen distinct IIS references are allowed.")
        self._sources = sources
        self._parser = IisW3cParser(limits)
        self._clock = clock

    def read(self) -> IisTelemetry:
        return IisTelemetry(
            checked_at=self._clock(), files=tuple(self._read_file(source) for source in self._sources)
        )

    def _read_file(self, source: IisLogSource) -> IisFileTelemetry:
        try:
            with open_trusted_file(source) as stream:
                before = os.fstat(stream.fileno())
                limit = self._parser.limits.max_bytes
                # Read at most the configured bytes, and disclose an unread suffix.
                data = stream.read(min(before.st_size, limit))
                after = os.fstat(stream.fileno())
                changed = (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or len(
                    data
                ) != min(before.st_size, limit)
            return self._parser.parse(
                data, source.resource_id, input_truncated=before.st_size > limit, file_changed=changed
            )
        except FileBoundaryError:
            return IisFileTelemetry(
                resource_id=source.resource_id,
                completeness="unavailable",
                issues=issues(IssueCode.FILE_REJECTED),
            )
        except Exception:
            return IisFileTelemetry(
                resource_id=source.resource_id,
                completeness="unavailable",
                issues=issues(IssueCode.SOURCE_UNAVAILABLE),
            )
