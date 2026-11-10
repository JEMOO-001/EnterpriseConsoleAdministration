"""Optional nonce-bound response clock headers on the fixed telemetry GET; the body never changes."""

import re
from datetime import UTC, datetime

NONCE_HEADER = "x-agent-clock-nonce"
RESPONSE_TIME_HEADER = "x-agent-response-time"
# Response names the agent boundary alone may set, compared case-insensitively.
RESERVED_RESPONSE_HEADERS = frozenset({NONCE_HEADER.encode("ascii"), RESPONSE_TIME_HEADER.encode("ascii")})
NONCE_PATTERN = re.compile(r"[0-9a-f]{32}")
NONCE_BYTES_PATTERN = re.compile(rb"[0-9a-f]{32}")
RESPONSE_TIME_PATTERN = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})\.([0-9]{6})Z"
)


def response_time_text(value: datetime) -> str:
    """Fixed six-digit UTC text; naive or non-datetime values are refused."""
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("An aware response time is required.")
    value = value.astimezone(UTC)
    return (
        f"{value.year:04d}-{value.month:02d}-{value.day:02d}T{value.hour:02d}:{value.minute:02d}:"
        f"{value.second:02d}.{value.microsecond:06d}Z"
    )


def parse_response_time(text: str) -> datetime:
    """Exactly the fixed form, with a real calendar date and time; raises ValueError otherwise."""
    match = RESPONSE_TIME_PATTERN.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        raise ValueError("A fixed UTC response time is required.")
    return datetime(*(int(part) for part in match.groups()), tzinfo=UTC)
