"""Fail-closed Console authority; never inferred from an account role or settings read."""

from app.inventory.registry import TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_models import ConfiguredLogDebugGrant
from app.operations.policy import OperationsError
from app.operations.records import Actor


class LogDebugAuthority:
    """Capture the current backend configuration for one governed action admission.

    Construct anew for each request/recheck. A successful permission check grants
    no native mutation: original-session, native authorization, private snapshot,
    source witness, durable restoration and explicit apply are still required.
    """

    def __init__(
        self,
        enabled: bool,
        portal_url: str,
        registry: TargetRegistry,
        grants: list[ConfiguredLogDebugGrant],
    ):
        self._enabled = enabled
        self._portal = TrustedTarget(portal_url).base_url
        self._sources = frozenset({"Portal"} | {target.key for target in registry.servers})
        self._grants = frozenset((grant.portal_url, grant.username, grant.source) for grant in grants)

    def require(self, actor: Actor, source: str) -> None:
        if not self._enabled:
            raise OperationsError(403, "LOG_DEBUG_DISABLED", "Temporary detailed logging is disabled.")
        try:
            portal = TrustedTarget(actor.portal).base_url
        except ValueError:
            portal = None
        if (
            source not in self._sources
            or portal != self._portal
            or (portal, actor.username, source) not in self._grants
        ):
            # Same refusal for an unknown source, different tenant and missing exact grant.
            raise OperationsError(
                403,
                "LOG_DEBUG_NOT_AUTHORIZED",
                "The verified operator has no Console grant for temporary logging on this source.",
            )
