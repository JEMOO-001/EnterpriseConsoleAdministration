"""Private expiring restore-only identity; no browser token, durable secret or worker activation."""

from collections.abc import Callable
from datetime import datetime, timedelta
from hmac import compare_digest
from time import monotonic

from pydantic import SecretStr

from app.clients.sharing import PortalAuthenticationError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.registry import TargetRegistry
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError
from app.operations.records import Actor

RECOVERY_HEADROOM_SECONDS = 120
CREDENTIAL_MARGIN_SECONDS = 30


def unavailable() -> OperationsError:
    return OperationsError(
        409,
        "LOG_DEBUG_RECOVERY_UNAVAILABLE",
        "Separate current backend restoration configuration and sufficient credential lifetime are required.",
    )


def _target(settings: Settings, source: str) -> tuple[str, ...] | None:
    try:
        portal = TrustedTarget(settings.portal_url).base_url
        if source == "Portal":
            return (portal,)
        selected = next(
            (item for item in TargetRegistry(settings.inventory_targets).servers if item.key == source), None
        )
        return (portal, selected.public_url, selected.admin_url) if selected is not None else None
    except ValueError:
        return None


class LogDebugRecoveryCredential:
    """InventoryCredential for one backend recovery admission, never an interactive lease.

    Expiry/rejection is sticky and monotonic lifetime bounds clock adjustments.
    A configuration fence runs on every token retrieval and native request admission.
    No account identity is considered verified until fresh native admission succeeds.
    """

    def __init__(
        self,
        token: SecretStr,
        expiry: datetime,
        confirm_configuration: Callable[[], None],
        clock: Clock,
        monotonic_clock: Callable[[], float],
    ):
        self._token, self._expiry, self._configuration = token, expiry, confirm_configuration
        self._clock, self._monotonic, self._active = clock, monotonic_clock, True
        self._last_wall = clock.now()
        self._last_monotonic = monotonic_clock()
        self._deadline = (
            self._last_monotonic + (expiry - self._last_wall).total_seconds() - CREDENTIAL_MARGIN_SECONDS
        )

    def confirm(self) -> None:
        if not self._active:
            raise PortalAuthenticationError()
        try:
            self._configuration()
        except OperationsError:
            self._active = False
            raise
        wall, tick = self._clock.now(), self._monotonic()
        if (
            wall < self._last_wall
            or wall >= self._expiry - timedelta(seconds=CREDENTIAL_MARGIN_SECONDS)
            or tick < self._last_monotonic
            or tick >= self._deadline
        ):
            self._active = False
            raise PortalAuthenticationError()
        self._last_wall, self._last_monotonic = wall, tick

    def token(self) -> SecretStr:
        self.confirm()
        return self._token

    def reject(self) -> None:
        self._active = False


class BackendLogDebugRecoveryIdentity:
    """Explicitly configured recovery account, independent of original action ownership.

    New-action enable/grants never authorize this identity, and disabling them does
    not revoke an existing recovery configuration. Removing/rotating recovery setup
    invalidates already admitted credentials; the stored duty must remain unresolved.
    The future worker must audit this verified recovery principal alongside the
    original operator and perform fresh native authority/source/baseline checks.
    """

    def __init__(
        self,
        settings: Settings,
        current_settings: Callable[[], Settings],
        *,
        clock: Clock | None = None,
        monotonic_clock: Callable[[], float] = monotonic,
    ):
        self._settings, self._current = settings, current_settings
        self._clock, self._monotonic = clock or Clock(), monotonic_clock

    def credential(
        self, source: str, required_until: datetime, *, interactive_token: SecretStr | None = None
    ) -> tuple[Actor, LogDebugRecoveryCredential]:
        """For apply preflight require lifetime beyond its recovery deadline; for due recovery use now.

        interactive_token is used only for request-local separation checks, never
        retained. It must be supplied by interactive orchestration, not browser input.
        """
        recovery = self._settings.log_debug_recovery
        target = _target(self._settings, source)
        if recovery is None or source not in recovery.sources or target is None:
            raise unavailable()
        if interactive_token is not None and compare_digest(
            recovery.token.get_secret_value().encode("utf-8"),
            interactive_token.get_secret_value().encode("utf-8"),
        ):
            raise unavailable()
        if (
            not isinstance(required_until, datetime)
            or required_until.tzinfo is None
            or required_until.utcoffset() is None
        ):
            raise unavailable()
        now = self._clock.now()
        minimum = max(now, required_until) + timedelta(seconds=RECOVERY_HEADROOM_SECONDS)
        if recovery.expires_at <= minimum:
            raise unavailable()

        def current() -> None:
            settings = self._current()
            if (
                settings.log_debug_recovery != recovery
                or _target(settings, source) != target
                or any(
                    other is not None
                    and compare_digest(
                        recovery.token.get_secret_value().encode("utf-8"),
                        other.get_secret_value().encode("utf-8"),
                    )
                    for other in (settings.portal_token, settings.collector_token)
                )
            ):
                raise unavailable()

        current()
        credential = LogDebugRecoveryCredential(
            recovery.token, recovery.expires_at, current, self._clock, self._monotonic
        )
        credential.confirm()
        return Actor(target[0], recovery.username), credential
