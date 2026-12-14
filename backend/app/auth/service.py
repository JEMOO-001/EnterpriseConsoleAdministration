import hmac
import logging

from app.auth.access import Access
from app.auth.errors import ConsoleAuthError, csrf_rejected, sign_in_required
from app.auth.limiter import LoginRateLimiter
from app.auth.models import LoginCredentials, SessionIdentity, SessionStatus
from app.auth.store import SessionLease, SessionRecord, SessionStore
from app.clients.portal_auth import PortalAuthClient, PortalSignInError
from app.clients.sharing import PortalAuthenticationError

# Security events only; usernames, passwords, tokens, and cookies are never logged.
security_log = logging.getLogger("enterprise_console.auth")


class AuthService:
    """Console session lifecycle: status, built-in Portal sign-in, sign-out, and read resolution."""

    def __init__(
        self, client: PortalAuthClient, store: SessionStore, limiter: LoginRateLimiter, portal_url: str
    ):
        self._client = client
        self._store = store
        self._limiter = limiter
        self._portal_url = portal_url

    def configure_session(self, idle_minutes: int, max_hours: int) -> None:
        """Apply a new session length without a restart; see SessionStore.configure."""
        self._store.configure(idle_minutes * 60, max_hours * 60 * 60)
        self._client.token_minutes = max_hours * 60

    @property
    def session_length(self) -> tuple[int, int]:
        """(idle minutes, maximum hours) currently in force."""
        return int(self._store.idle_seconds // 60), int(self._store.absolute_seconds // 3600)

    def status(self, session_id: str | None) -> tuple[SessionStatus, str | None]:
        """Report the session without extending its idle timeout; may issue a pre-auth context."""
        if not session_id:
            session_id, record = self._store.issue("anonymous")
            return self._view(record), session_id
        record = self._store.find(session_id)
        if record is None:
            # Unknown or restarted session: explicit expired state, never a silent anonymous fallback.
            session_id, record = self._store.issue("expired")
            return self._view(record), session_id
        return self._view(record), None

    def verify(self, session_id: str | None, csrf_token: str | None) -> SessionRecord:
        record = self._store.find(session_id) if session_id else None
        if (
            record is None
            or not csrf_token
            or not hmac.compare_digest(record.csrf_token.encode(), csrf_token.encode())
        ):
            security_log.warning("Console session mutation rejected: CSRF_REJECTED")
            raise csrf_rejected()
        return record

    async def login(
        self, record: SessionRecord, client: str, credentials: LoginCredentials
    ) -> tuple[SessionStatus, str]:
        if record.login_pending:
            raise ConsoleAuthError(
                409, "LOGIN_IN_PROGRESS", "A sign-in is already in progress for this session."
            )
        # Fail before Portal issues a token that could not be revoked; establish() re-checks.
        self._store.ensure_capacity(record)
        try:
            reservation = self._limiter.reserve(client)
        except ConsoleAuthError:
            security_log.warning("Console sign-in rejected: RATE_LIMITED")
            raise
        record.login_pending = True
        try:
            issued = await self._client.generate_token(credentials.username, credentials.password)
            identity = await self._client.identity(issued.token, credentials.username)
        except PortalSignInError as error:
            security_log.warning("Console sign-in failed: %s", error.code)
            raise ConsoleAuthError(error.status, error.code, error.message) from None
        finally:
            record.login_pending = False
        self._limiter.refund(client, reservation)
        session_id, established = self._store.establish(record, identity, issued.token, issued.expires_at)
        security_log.info("Console sign-in succeeded")
        return self._view(established), session_id

    def reset(self, record: SessionRecord) -> tuple[SessionStatus, str]:
        """Sign out or continue anonymously: the old session ends server-side immediately."""
        was_authenticated = record.state == "authenticated"
        session_id, fresh = self._store.replace(record)
        if was_authenticated:
            security_log.info("Console sign-out completed")
        return self._view(fresh), session_id

    def operator(self, session_id: str | None, *, activity: bool) -> SessionLease:
        """The verified signed-in operator for Console-owned records (traces, jobs, schedules).

        No cookie or an anonymous session is refused (403); an unknown, ended, or expired session
        is a 401. Reading history or polling jobs is not activity and never extends the session.
        """
        if not session_id:
            raise sign_in_required()
        return self.operator_of(self._store.find(session_id), activity=activity)

    def operator_of(self, record: SessionRecord | None, *, activity: bool) -> SessionLease:
        if record is None or record.state == "expired":
            raise PortalAuthenticationError()
        if record.state != "authenticated":
            raise sign_in_required()
        if activity:
            self._store.touch(record)
        return self._store.lease(record)

    def resolve_read(self, session_id: str) -> SessionLease | None:
        """Bind a content request to its session; content activity extends the idle timeout."""
        record = self._store.find(session_id)
        if record is None or record.state == "expired":
            raise PortalAuthenticationError()
        self._store.touch(record)
        return self._store.lease(record) if record.state == "authenticated" else None

    def _view(self, record: SessionRecord) -> SessionStatus:
        identity = record.identity
        return SessionStatus(
            state=record.state,
            context_id=record.context_id,
            csrf_token=record.csrf_token,
            portal_url=self._portal_url,
            identity=SessionIdentity(
                username=identity.username,
                full_name=identity.full_name,
                role=identity.role,
                org_id=identity.org_id,
                capabilities=Access(identity.role, frozenset(identity.privileges)).capabilities(),
            )
            if identity and record.state == "authenticated"
            else None,
            expires_at=self._store.expires_at(record),
            idle_timeout_minutes=int(self._store.idle_seconds // 60),
        )
