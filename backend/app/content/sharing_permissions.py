"""Backend-only exact grants for the unfinished governed group-sharing writer.

A current configuration snapshot only; native ownership/capability evidence is separate.
Future actions must reread this policy before preview/claim/dispatch, not trust a saved grant.
"""

import json
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.content.sharing_evidence import selected_id, text
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError
from app.operations.records import Actor

SharingOperation = Literal["share", "unshare"]


class ConfiguredGroupSharingGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    portal_url: str = Field(repr=False)
    username: str = Field(repr=False)
    item_id: str = Field(repr=False)
    group_id: str = Field(repr=False)
    operation: SharingOperation

    @field_validator("portal_url")
    @classmethod
    def portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def operator(cls, value: str) -> str:
        return text(value, 128)

    @field_validator("item_id", "group_id")
    @classmethod
    def identifier(cls, value: str) -> str:
        return selected_id(value)

    @property
    def key(self) -> tuple[str, str, str, str, str]:
        return self.portal_url, self.username, self.item_id, self.group_id, self.operation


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

    def require(self, actor: Actor, item_id: str, group_id: str, operation: SharingOperation) -> None:
        if not self._enabled:
            raise OperationsError(403, "GROUP_SHARING_DISABLED", "Governed group sharing is disabled.")
        if self._read_only:
            raise OperationsError(403, "GROUP_SHARING_READ_ONLY", "Group sharing is configured read-only.")
        try:
            key = (
                TrustedTarget(actor.portal).base_url,
                actor.username,
                selected_id(item_id),
                selected_id(group_id),
                operation,
            )
            allowed = operation in ("share", "unshare") and key in self._grants
        except ValueError:
            allowed = False
        if not allowed:
            raise OperationsError(
                403,
                "GROUP_SHARING_NOT_GRANTED",
                "The verified operator has no Console grant for this exact sharing change.",
            )
