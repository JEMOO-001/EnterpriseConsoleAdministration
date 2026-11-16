"""Backend-only exact grants for the unfinished governed group-sharing writer.

A current configuration snapshot only; native ownership/capability evidence is separate.
Future actions must reread this policy before preview/claim/dispatch, not trust a saved grant.
"""

import json
from hashlib import sha256

from app.core.config_models import ConfiguredGroupSharingGrant as ConfiguredGroupSharingGrant
from app.core.config_models import SharingOperation as SharingOperation
from app.core.identifiers import selected_id
from app.core.targets import TrustedTarget
from app.operations.policy import OperationsError
from app.operations.records import Actor


class GroupSharingPolicy:
    """Immutable configuration witness; no native admission, route or dispatch is installed."""

    def __init__(
        self,
        enabled: bool,
        read_only: bool,
        portal_url: str,
        grants: list[ConfiguredGroupSharingGrant],
    ):
        if type(enabled) is not bool or type(read_only) is not bool:
            raise ValueError("Sharing switches require explicit Booleans.")
        portal = TrustedTarget(portal_url).base_url
        if len(grants) > 256 or any(not isinstance(row, ConfiguredGroupSharingGrant) for row in grants):
            raise ValueError("Sharing requires a bounded list of validated exact grants.")
        keys = frozenset(row.key for row in grants)
        if len(keys) != len(grants) or any(row.portal_url != portal for row in grants):
            raise ValueError("Sharing grants require this Portal and unique exact scopes.")
        self._enabled, self._read_only, self._portal, self._grants = enabled, read_only, portal, keys
        self._fingerprint = sha256(
            json.dumps(
                {
                    "v": 1,
                    "enabled": enabled,
                    "read_only": read_only,
                    "portal": portal,
                    "grants": sorted(keys),
                },
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()

    @property
    def fingerprint(self) -> str:
        return self._fingerprint

    def require_writable(self) -> None:
        """Fail the whole sharing flow when the global switches forbid any change."""
        if not self._enabled:
            raise OperationsError(403, "GROUP_SHARING_DISABLED", "Governed group sharing is disabled.")
        if self._read_only:
            raise OperationsError(403, "GROUP_SHARING_READ_ONLY", "Group sharing is configured read-only.")

    def granted(self, actor: Actor, item_id: str, group_id: str, operation: SharingOperation) -> bool:
        """Whether one exact grant exists, without raising: planning can report the gap per item."""
        try:
            key = (
                TrustedTarget(actor.portal).base_url,
                actor.username,
                selected_id(item_id),
                selected_id(group_id),
                operation,
            )
            return operation in ("share", "unshare") and key in self._grants
        except ValueError:
            return False

    def require(self, actor: Actor, item_id: str, group_id: str, operation: SharingOperation) -> None:
        self.require_writable()
        if not self.granted(actor, item_id, group_id, operation):
            raise OperationsError(
                403,
                "GROUP_SHARING_NOT_GRANTED",
                "The verified operator has no Console grant for this exact sharing change.",
            )
