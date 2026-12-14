import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256

from pydantic import SecretStr

from app.auth.access import Access
from app.auth.errors import ConsoleAuthError
from app.auth.models import SessionState
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError


@dataclass(eq=False)
class SessionRecord:
    """Public session facts; the Portal token stays inside SessionStore."""

    key: str  # SHA-256 of the cookie value, never the cookie itself.
    state: SessionState
    context_id: str
    csrf_token: str
    last_seen: float
    identity: PortalIdentity | None = None
    deadline: float | None = None
    login_pending: bool = False


class SessionLease:
    """Per-request access to one session's live token; ends as soon as the session ends."""

    def __init__(self, store: "SessionStore", key: str, username: str, access: Access | None = None):
        self._store = store
        self._key = key
        self.username = username
        self.access = access or Access()

    def token(self) -> SecretStr:
        return self._store.live_token(self._key)

    def confirm(self) -> None:
        """Raise PortalAuthenticationError if the session ended after this lease was issued."""
        self._store.live_token(self._key)

    def session_reference(self) -> str:
        """Backend-only confirmed session digest; never serialize or accept it from a browser."""
        self.confirm()
        return self._key

    def reject(self) -> None:
        self._store.expire(self._key)


class SessionStore:
    """Bounded single-process browser sessions. Restarting the backend ends every session."""

    ABSOLUTE_SECONDS = 60 * 60
    IDLE_SECONDS = 15 * 60
    RETENTION_SECONDS = 12 * 60 * 60
    CLOCK_MARGIN_SECONDS = 30
    MAX_AUTHENTICATED = 16
    MAX_UNAUTHENTICATED = 256

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
        *,
        idle_seconds: float | None = None,
        absolute_seconds: float | None = None,
    ):
        self._clock = clock
        self._wall_clock = wall_clock
        self.idle_seconds = self.IDLE_SECONDS
        self.absolute_seconds = self.ABSOLUTE_SECONDS
        self.configure(idle_seconds, absolute_seconds)
        self._records: dict[str, SessionRecord] = {}
        self._tokens: dict[str, SecretStr] = {}

    def configure(self, idle_seconds: float | None = None, absolute_seconds: float | None = None) -> None:
        """Change the session length. The idle limit applies to current sessions at once; the
        absolute limit applies from the next sign-in (an existing deadline is never extended)."""
        if idle_seconds is not None:
            if not 60 <= idle_seconds <= 24 * 60 * 60:
                raise ValueError("Idle timeout must be between 1 minute and 24 hours.")
            self.idle_seconds = idle_seconds
        if absolute_seconds is not None:
            if not 60 <= absolute_seconds <= 24 * 60 * 60:
                raise ValueError("Session limit must be between 1 minute and 24 hours.")
            self.absolute_seconds = absolute_seconds

    @staticmethod
    def _key(session_id: str) -> str:
        return sha256(session_id.encode()).hexdigest()

    def find(self, session_id: str) -> SessionRecord | None:
        if not session_id or len(session_id) > 128:
            return None
        record = self._records.get(self._key(session_id))
        if record:
            self._expire_if_due(record)
        return record

    def issue(self, state: SessionState = "anonymous") -> tuple[str, SessionRecord]:
        self._purge()
        session_id = secrets.token_urlsafe(32)
        record = SessionRecord(
            key=self._key(session_id),
            state=state,
            context_id=secrets.token_urlsafe(18),
            csrf_token=secrets.token_urlsafe(32),
            last_seen=self._clock(),
        )
        self._records[record.key] = record
        return session_id, record

    def is_current(self, record: SessionRecord) -> bool:
        return self._records.get(record.key) is record

    def establish(
        self, previous: SessionRecord, identity: PortalIdentity, token: SecretStr, portal_expires_at: float
    ) -> tuple[str, SessionRecord]:
        if not self.is_current(previous):
            raise ConsoleAuthError(
                409, "SESSION_CHANGED", "The Console session changed during sign-in. Sign in again."
            )
        self.ensure_capacity(previous)
        portal_remaining = portal_expires_at - self._wall_clock() - self.CLOCK_MARGIN_SECONDS
        if portal_remaining <= 0:
            raise ConsoleAuthError(
                502, "INVALID_RESPONSE", "Portal returned a token that is already expiring."
            )
        self._discard(previous.key)
        session_id, record = self.issue("authenticated")
        record.identity = identity
        record.deadline = record.last_seen + min(self.absolute_seconds, portal_remaining)
        self._tokens[record.key] = token
        return session_id, record

    def ensure_capacity(self, previous: SessionRecord) -> None:
        """Switching accounts replaces the previous signed-in record, so it is not counted."""
        self._purge()
        others = sum(
            record.state == "authenticated" and record is not previous for record in self._records.values()
        )
        if others >= self.MAX_AUTHENTICATED:
            raise ConsoleAuthError(
                503,
                "SESSION_CAPACITY",
                "The Console has reached its signed-in session limit. Try again later.",
            )

    def replace(self, previous: SessionRecord) -> tuple[str, SessionRecord]:
        self._discard(previous.key)
        return self.issue("anonymous")

    def touch(self, record: SessionRecord) -> None:
        """Record user activity; status polling must not call this."""
        record.last_seen = self._clock()

    def expire(self, key: str) -> None:
        record = self._records.get(key)
        self._tokens.pop(key, None)
        if record and record.state == "authenticated":
            record.state, record.identity, record.deadline = "expired", None, None

    def lease(self, record: SessionRecord) -> SessionLease:
        identity = record.identity
        access = Access(identity.role, frozenset(identity.privileges)) if identity else None
        return SessionLease(self, record.key, identity.username if identity else "", access)

    def live_token(self, key: str) -> SecretStr:
        record = self._records.get(key)
        if record:
            self._expire_if_due(record)
        token = self._tokens.get(key)
        if not record or record.state != "authenticated" or token is None:
            raise PortalAuthenticationError()
        return token

    def expires_at(self, record: SessionRecord) -> datetime | None:
        """When the session ends without further content activity: the absolute deadline or the
        idle deadline, whichever is earlier. Reading this never extends either deadline."""
        if record.state != "authenticated" or record.deadline is None:
            return None
        ends = min(record.deadline, record.last_seen + self.idle_seconds)
        return datetime.fromtimestamp(self._wall_clock() + ends - self._clock(), UTC)

    def _expire_if_due(self, record: SessionRecord) -> None:
        now = self._clock()
        if record.state == "authenticated" and (
            record.deadline is None or now >= record.deadline or now >= record.last_seen + self.idle_seconds
        ):
            self.expire(record.key)

    def _discard(self, key: str) -> None:
        self._records.pop(key, None)
        self._tokens.pop(key, None)

    def _purge(self) -> None:
        now = self._clock()
        for record in list(self._records.values()):
            self._expire_if_due(record)
            if record.state != "authenticated" and now - record.last_seen >= self.RETENTION_SECONDS:
                self._discard(record.key)
        waiting = sorted(
            (record for record in self._records.values() if record.state != "authenticated"),
            key=lambda record: record.last_seen,
        )
        for record in waiting[: max(0, len(waiting) - self.MAX_UNAUTHENTICATED + 1)]:
            self._discard(record.key)
