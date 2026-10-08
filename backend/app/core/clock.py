import time
from datetime import UTC, datetime


class Clock:
    """Aware UTC timestamps for records and leases; monotonic seconds for measured durations."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def monotonic(self) -> float:
        return time.monotonic()
