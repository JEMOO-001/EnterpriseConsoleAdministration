"""Bounded SQL Server worker framing and exact fixed-plan scalar values."""

import json
import re
import struct
from datetime import UTC, datetime
from decimal import Decimal
from typing import BinaryIO

from app.monitoring.hosts.database_projection import InvalidDatabaseResponse
from app.monitoring.hosts.database_queries import DatabaseQuery

HEADER = struct.Struct(">I")
TIMESTAMPOFFSET = struct.Struct("<6hI2h")
MAX_REQUEST_BYTES = 65536
MAX_REPLY_BYTES = 16384
FETCH_ROWS = 2
MAX_COLUMNS = 10
MAX_CALL_MS = 3000
QUERY_COLUMNS = {
    DatabaseQuery.SQLSERVER_PREFLIGHT: ("version", "can_read_all"),
    DatabaseQuery.SQLSERVER_METRICS: (
        "sessions_total",
        "sessions_active",
        "sessions_idle",
        "sessions_dormant",
        "sessions_preconnect",
        "sessions_unknown",
        "sessions_blocked",
        "active_requests_over_30_seconds",
        "database_allocated_bytes",
        "sampled_at",
    ),
}
INTEGER_TEXT = re.compile(r"-?[0-9]{1,130}")
DECIMAL_TEXT = re.compile(r"-?[0-9]{1,130}(\.[0-9]{1,130})?(E[+-]?[0-9]{1,4})?")
UTC_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?\+00:00")


def _reject_number(_: str) -> object:
    raise ValueError("Worker frames carry no JSON floats.")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate frame key.")
        value[key] = item
    return value


def decode_message(body: bytes) -> dict[str, object]:
    try:
        message = json.loads(
            body,
            parse_float=_reject_number,
            parse_constant=_reject_number,
            object_pairs_hook=_unique_object,
        )
    except (ValueError, RecursionError):
        raise ValueError("Malformed worker frame.") from None
    if not isinstance(message, dict):
        raise ValueError("Malformed worker frame.")
    return message


def read_frame(stream: BinaryIO, limit: int) -> dict[str, object] | None:
    header = stream.read(HEADER.size)
    if not header:
        return None
    if len(header) != HEADER.size:
        raise ValueError("Truncated worker frame.")
    (size,) = HEADER.unpack(header)
    if not 0 < size <= limit:
        raise ValueError("Unbounded worker frame.")
    body = stream.read(size)
    if len(body) != size:
        raise ValueError("Truncated worker frame.")
    return decode_message(body)


def encode_frame(message: dict[str, object], limit: int) -> bytes:
    body = json.dumps(message, separators=(",", ":"), allow_nan=False).encode()
    if not 0 < len(body) <= limit:
        raise ValueError("Unbounded worker frame.")
    return HEADER.pack(len(body)) + body


def failure(code: str) -> dict[str, object]:
    return {"ok": False, "error": code}


def datetimeoffset_utc(raw: bytes) -> datetime:
    """Decode native ODBC type -155 exactly at the fixed plan's datetimeoffset(6) scale."""
    if type(raw) is not bytes or len(raw) != TIMESTAMPOFFSET.size:
        raise InvalidDatabaseResponse()
    year, month, day, hour, minute, second, fraction, tz_hour, tz_minute = TIMESTAMPOFFSET.unpack(raw)
    # No naive/timezone fabrication or silent truncation of a datetimeoffset(7) remainder.
    if (tz_hour, tz_minute) != (0, 0) or fraction >= 1_000_000_000 or fraction % 1000:
        raise InvalidDatabaseResponse()
    try:
        return datetime(year, month, day, hour, minute, second, fraction // 1000, tzinfo=UTC)
    except ValueError:
        raise InvalidDatabaseResponse() from None


def column_names(query: DatabaseQuery, columns: object) -> list[str]:
    if type(query) is not DatabaseQuery or query not in QUERY_COLUMNS:
        raise InvalidDatabaseResponse()
    if not isinstance(columns, list | tuple) or not 1 <= len(columns) <= MAX_COLUMNS:
        raise InvalidDatabaseResponse()
    if any(type(name) is not str or len(name) > 128 for name in columns):
        raise InvalidDatabaseResponse()
    names = [name.lower() for name in columns]
    if len(set(names)) != len(names) or set(names) != set(QUERY_COLUMNS[query]):
        raise InvalidDatabaseResponse()
    return names


def _encode_value(name: str, value: object) -> dict[str, str] | None:
    if value is None:
        return None
    if name == "sampled_at":
        if (
            isinstance(value, datetime)
            and value.tzinfo is not None
            and value.utcoffset() == UTC.utcoffset(None)
        ):
            return {"datetime": value.isoformat()}
        raise InvalidDatabaseResponse()
    if type(value) is int and INTEGER_TEXT.fullmatch(text := str(value)):
        return {"int": text}
    if isinstance(value, Decimal) and value.is_finite() and DECIMAL_TEXT.fullmatch(text := str(value)):
        return {"decimal": text}
    raise InvalidDatabaseResponse()


def encoded_rows(query: DatabaseQuery, columns: object, rows: object) -> dict[str, object]:
    try:
        names = column_names(query, columns)
        if not isinstance(rows, list | tuple) or len(rows) > FETCH_ROWS:
            raise InvalidDatabaseResponse()
        values = []
        for row in rows:
            if not isinstance(row, list | tuple) or len(row) != len(names):
                raise InvalidDatabaseResponse()
            values.append([_encode_value(name, value) for name, value in zip(names, row, strict=True)])
        return {"ok": True, "columns": names, "rows": values}
    except (InvalidDatabaseResponse, ValueError):
        return failure("invalid")


def _decode_value(name: str, encoded: object) -> object:
    if encoded is None:
        return None
    if not isinstance(encoded, dict) or len(encoded) != 1:
        raise InvalidDatabaseResponse()
    ((kind, text),) = encoded.items()
    if type(text) is not str or len(text) > 300:
        raise InvalidDatabaseResponse()
    if name == "sampled_at" and kind == "datetime" and UTC_TEXT.fullmatch(text):
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            raise InvalidDatabaseResponse() from None
    if name != "sampled_at":
        if kind == "int" and INTEGER_TEXT.fullmatch(text):
            return int(text)
        if kind == "decimal" and DECIMAL_TEXT.fullmatch(text):
            return Decimal(text)
    raise InvalidDatabaseResponse()


def decoded_rows(
    query: DatabaseQuery, columns: object, rows: object, max_rows: int
) -> list[dict[str, object]]:
    names = column_names(query, columns)
    if not isinstance(rows, list) or len(rows) > max_rows:
        raise InvalidDatabaseResponse()
    mapped = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(names):
            raise InvalidDatabaseResponse()
        mapped.append({name: _decode_value(name, value) for name, value in zip(names, row, strict=True)})
    return mapped
