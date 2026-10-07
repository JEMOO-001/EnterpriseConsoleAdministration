import math
import time
from collections import deque
from collections.abc import Callable

from app.auth.errors import ConsoleAuthError


class LoginRateLimiter:
    """Bounded per-client sign-in attempts. Slots are reserved before Portal is contacted."""

    MAX_ATTEMPTS = 5
    WINDOW_SECONDS = 15 * 60
    MAX_CLIENTS = 256

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._attempts: dict[str, deque[float]] = {}

    def reserve(self, client: str) -> float:
        now = self._clock()
        attempts = self._attempts.pop(client, deque())
        while attempts and now - attempts[0] >= self.WINDOW_SECONDS:
            attempts.popleft()
        self._attempts[client] = attempts
        if len(attempts) >= self.MAX_ATTEMPTS:
            raise ConsoleAuthError(
                429,
                "RATE_LIMITED",
                "Too many sign-in attempts. Wait before trying again.",
                retry_after=max(1, math.ceil(attempts[0] + self.WINDOW_SECONDS - now)),
            )
        attempts.append(now)
        while len(self._attempts) > self.MAX_CLIENTS:
            self._attempts.pop(next(iter(self._attempts)))
        return now

    def refund(self, client: str, reservation: float) -> None:
        """A successful sign-in does not consume the failure budget."""
        attempts = self._attempts.get(client)
        if attempts and reservation in attempts:
            attempts.remove(reservation)
