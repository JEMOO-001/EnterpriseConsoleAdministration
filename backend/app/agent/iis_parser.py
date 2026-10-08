"""Bounded W3C projection, preserving units and missing values without source text."""

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from pydantic import TypeAdapter

from .models import IisFileTelemetry, IisRecord, IssueCode, OpaqueResourceId, issues

_REQUIRED_FIELDS = ("date", "time", "time-taken", "sc-status", "sc-substatus", "sc-win32-status")
_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$", re.ASCII)


@dataclass(frozen=True)
class IisReadLimits:
    max_bytes: int = 1024 * 1024
    max_rows: int = 5000
    max_lines: int = 10_000
    max_records: int = 200
    max_line_bytes: int = 8192
    max_fields: int = 128

    def __post_init__(self) -> None:
        bounds = {
            "max_bytes": 1024 * 1024,
            "max_rows": 10_000,
            "max_lines": 20_000,
            "max_records": 200,
            "max_line_bytes": 16_384,
            "max_fields": 128,
        }
        if any(
            type(getattr(self, name)) is not int or not 1 <= getattr(self, name) <= maximum
            for name, maximum in bounds.items()
        ):
            raise ValueError("IIS read limits are invalid.")


class IisW3cParser:
    def __init__(self, limits: IisReadLimits | None = None) -> None:
        self.limits = limits or IisReadLimits()

    def parse(
        self, data: bytes, resource_id: str, *, input_truncated: bool = False, file_changed: bool = False
    ) -> IisFileTelemetry:
        TypeAdapter(OpaqueResourceId).validate_python(resource_id)
        codes: list[IssueCode] = []
        if len(data) > self.limits.max_bytes:
            data = data[: self.limits.max_bytes]
            input_truncated = True
        if input_truncated:
            codes.append(IssueCode.INPUT_LIMIT)
        if file_changed:
            codes.append(IssueCode.FILE_CHANGED)
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("utf-8-sig", errors="replace")
            codes.append(IssueCode.INVALID_ENCODING)
        lines = text.splitlines()
        # A truncated final physical line is never presented as a valid record.
        if input_truncated and data and not data.endswith((b"\n", b"\r")):
            lines = lines[:-1]
        fields: dict[str, int] = {}
        field_count = 0
        rows = 0
        records: list[IisRecord] = []
        for number, line in enumerate(lines):
            if number >= self.limits.max_lines:
                codes.append(IssueCode.INPUT_LIMIT)
                break
            if len(line.encode("utf-8")) > self.limits.max_line_bytes:
                codes.append(IssueCode.INPUT_LIMIT)
                if line.startswith("#Fields:"):
                    fields, field_count = {}, 0
                continue
            if not line.strip():
                continue
            if line.startswith("#Fields:"):
                names = line[8:].split()
                fields, field_count = {}, len(names)
                if not names or len(names) > self.limits.max_fields or len(set(names)) != len(names):
                    codes.append(IssueCode.MISSING_FIELDS)
                    continue
                fields = {name: index for index, name in enumerate(names) if name in _REQUIRED_FIELDS}
                if len(fields) != len(_REQUIRED_FIELDS):
                    codes.append(IssueCode.MISSING_FIELDS)
                continue
            if line.startswith("#"):
                continue
            if rows >= self.limits.max_rows:
                codes.append(IssueCode.INPUT_LIMIT)
                break
            rows += 1
            values = line.split()
            if not fields or len(values) != field_count:
                codes.append(IssueCode.MALFORMED_ROW)
                continue
            record = self._record(values, fields, resource_id, codes)
            if record is None:
                continue
            records.append(record)
            if len(records) > self.limits.max_records:
                # Stable ordering gives later scanned records precedence on tied UTC timestamps.
                records.sort(key=lambda item: item.timestamp)
                records.pop(0)
                codes.append(IssueCode.RECORD_LIMIT)
        if not fields:
            codes.append(IssueCode.MISSING_FIELDS)
        records.sort(key=lambda item: item.timestamp, reverse=True)
        return IisFileTelemetry(
            resource_id=resource_id,
            bytes_read=len(data),
            rows_seen=rows,
            records=tuple(records),
            completeness="partial" if codes else "complete",
            issues=issues(*codes),
        )

    def _record(
        self, values: list[str], fields: dict[str, int], resource_id: str, codes: list[IssueCode]
    ) -> IisRecord | None:
        def value(name: str) -> str:
            return values[fields[name]] if name in fields else "-"

        timestamp_text = value("date") + " " + value("time")
        if not _TIMESTAMP.fullmatch(timestamp_text):
            codes.append(IssueCode.MALFORMED_ROW)
            return None
        try:
            timestamp = datetime.fromisoformat(timestamp_text).replace(tzinfo=timezone.utc)
        except ValueError:
            codes.append(IssueCode.MALFORMED_ROW)
            return None

        def number(name: str, minimum: int, maximum: int) -> int | None:
            text = value(name)
            if not text.isascii() or not text.isdigit() or len(text) > 10:
                codes.append(IssueCode.MISSING_VALUE)
                return None
            result = int(text)
            if not minimum <= result <= maximum:
                codes.append(IssueCode.MISSING_VALUE)
                return None
            return result

        duration = number("time-taken", 0, 2**32 - 1)
        status = number("sc-status", 100, 599)
        substatus = number("sc-substatus", 0, 999)
        win32 = number("sc-win32-status", 0, 2**32 - 1)
        symptoms = []
        if status is not None and status >= 500:
            symptoms.append("http_server_error")
        if status in {401, 403}:
            symptoms.append("http_access_denied")
        if status == 404:
            symptoms.append("http_not_found")
        if status == 408:
            symptoms.append("http_timeout")
        if win32 is not None and win32 != 0:
            symptoms.append("win32_error")
        return IisRecord(
            resource_id=resource_id,
            timestamp=timestamp,
            duration_ms=duration,
            status=status,
            substatus=substatus,
            win32_status=win32,
            symptoms=tuple(symptoms),
        )
