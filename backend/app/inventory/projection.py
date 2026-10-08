"""Small field projections for the documented administrative resources."""

from datetime import UTC, datetime

from app.inventory.targets import TrustedTarget


def reported_base(value: object) -> str:
    """Display a strictly parsed HTTPS base without granting it connection authority."""
    try:
        return TrustedTarget(value).base_url if isinstance(value, str) else "Unknown"
    except ValueError:
        return "Unknown"


def text(value: object, limit: int = 160) -> str:
    if not isinstance(value, str):
        return "Unknown"
    return "".join(char for char in value[:limit] if ord(char) >= 32 and ord(char) != 127) or "Unknown"


def segment(value: object) -> str | None:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 128
        or value in (".", "..")
        or any(ord(char) < 32 or ord(char) == 127 or char in "/\\%" for char in value)
    ):
        return None
    return value


def number(value: object, maximum: int = 86400) -> str:
    return str(value) if type(value) is int and 0 <= value <= maximum else "Unknown"


def epoch(value: object) -> datetime | None:
    if type(value) not in (int, float):
        return None
    try:
        return datetime.fromtimestamp(value / 1000, UTC)
    except (ValueError, OverflowError, OSError):
        return None


def state(value: object) -> str:
    return value if value in ("STARTED", "STOPPED", "STARTING", "STOPPING") else "Unknown"
