"""Backend-only exact grants for the unfinished governed group-sharing writer.

A current configuration snapshot only; native ownership/capability evidence is separate.
Future actions must reread this policy before preview/claim/dispatch, not trust a saved grant.
"""

import json
from hashlib import sha256

from app.content.sharing_approval_models import ApprovalKey as ApprovalKey
from app.core.config_models import ConfiguredGroupSharingGrant as ConfiguredGroupSharingGrant
from app.core.config_models import SharingOperation as SharingOperation
from app.core.identifiers import selected_id
from app.core.targets import TrustedTarget
from app.operations.policy import OperationsError
from app.operations.records import Actor


class GroupSharingPolicy:
    """Immutable configuration witness; no native admission, route or dispatch is installed.

    The witness covers the static .env grants plus the live in-Console
    approvals for the same exact scopes. An approval authorizes the grant
    check exactly like a .env grant line for the same tuple; it never replaces
    evidence, ownership, or the fence. The fingerprint covers both, so adding
    or revoking an approval after a preview was saved refuses the apply as a
    configuration change, exactly as editing .env grants would.
    """

    def __init__(
        self,
        enabled: bool,
        read_only: bool,
        portal_url: str,
        grants: list[ConfiguredGroupSharingGrant],
        approvals: frozenset[ApprovalKey] = frozenset(),
    ):
        if type(enabled) is not bool or type(read_only) is not bool:
            raise ValueError("Sharing switches require explicit Booleans.")
        portal = TrustedTarget(portal_url).base_url
        if len(grants) > 256 or any(not isinstance(row, ConfiguredGroupSharingGrant) for row in grants):
            raise ValueError("Sharing requires a bounded list of validated exact grants.")
        keys = frozenset(row.key for row in grants)
        if len(keys) != len(grants) or any(row.portal_url != portal for row in grants):
            raise ValueError("Sharing grants require this Portal and unique exact scopes.")
        approved = _validate_approvals(approvals, portal)
        self._enabled, self._read_only, self._portal = enabled, read_only, portal
        self._grants, self._approvals = keys, approved
        self._fingerprint = sha256(
            json.dumps(
                {
                    "v": 2,
                    "enabled": enabled,
                    "read_only": read_only,
                    "portal": portal,
                    "grants": sorted(keys),
                    "approvals": sorted(approved),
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
        """Whether one exact grant or live in-Console approval exists, without raising.

        Planning can report the gap per item. A .env grant and an approval are
        interchangeable here: both cover exactly one (portal, username, item,
        group, operation) tuple, and neither bypasses evidence or the fence.
        """
        try:
            key = (
                TrustedTarget(actor.portal).base_url,
                actor.username,
                selected_id(item_id),
                selected_id(group_id),
                operation,
            )
            return operation in ("share", "unshare") and (key in self._grants or key in self._approvals)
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


def _validate_approvals(approvals: frozenset[ApprovalKey], portal: str) -> frozenset[ApprovalKey]:
    """Live in-Console approvals as exact scopes for this Portal only."""
    if type(approvals) is not frozenset or len(approvals) > 2048:
        raise ValueError("Sharing approvals require a bounded set of exact scopes.")
    checked = set()
    for key in approvals:
        if (
            type(key) is not tuple
            or len(key) != 5
            or any(type(entry) is not str for entry in key)
            or TrustedTarget(key[0]).base_url != portal
            or not 1 <= len(key[1]) <= 128
            or key[4] not in ("share", "unshare")
        ):
            raise ValueError("Sharing approvals require exact scopes for this Portal.")
        checked.add((key[0], key[1], selected_id(key[2]), selected_id(key[3]), key[4]))
    return frozenset(checked)
