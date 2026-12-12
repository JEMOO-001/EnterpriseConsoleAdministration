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


class PreviewRateLimiter:
    """Bounded per-session sharing-preview budget.

    Each preview runs two full Portal evidence snapshots plus dependency
    inspection, so a runaway script holding a session could churn Portal load
    without ever hitting the preview storage caps. Apply is deliberately NOT
    limited: it is one-shot and must stay available for legitimate retries via
    recovery.
    """

    MAX_PREVIEWS = 20
    WINDOW_SECONDS = 60
    MAX_SESSIONS = 256

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._attempts: dict[str, deque[float]] = {}

    def reserve(self, session_ref: str) -> None:
        now = self._clock()
        attempts = self._attempts.pop(session_ref, deque())
        while attempts and now - attempts[0] >= self.WINDOW_SECONDS:
            attempts.popleft()
        self._attempts[session_ref] = attempts
        if len(attempts) >= self.MAX_PREVIEWS:
            raise ConsoleAuthError(
                429,
                "PREVIEW_RATE_LIMITED",
                "Too many sharing previews. Wait before trying again.",
                retry_after=max(1, math.ceil(attempts[0] + self.WINDOW_SECONDS - now)),
            )
        attempts.append(now)
        while len(self._attempts) > self.MAX_SESSIONS:
            self._attempts.pop(next(iter(self._attempts)))
