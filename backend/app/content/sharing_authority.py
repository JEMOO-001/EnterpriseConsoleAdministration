"""Repeated fixed native evidence for governed group-sharing preparation.

No route, grant, POST, durable claim, dependency preview or recovery is installed here.
A matching snapshot is not atomic exclusion from external Portal edits.
"""

import asyncio
import json
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256

from app.clients.sharing import SharingError
from app.content.sharing_evidence import (
    AlreadySharedError,
    SharingGroup,
    SharingItem,
    SharingPrincipal,
    ordinary_group,
    organization,
    owned_private_item,
    principal,
    selected_id,
    text,
)
from app.core.clock import Clock
from app.inventory.client import InventoryClient
from app.operations.policy import OperationsError
from app.operations.records import Actor


def unverified() -> OperationsError:
    return OperationsError(
        409,
        "GROUP_SHARING_EVIDENCE_UNVERIFIED",
        "Current owner, item sharing and ordinary-group evidence could not be verified.",
    )


def already_shared() -> OperationsError:
    return OperationsError(
        409,
        "GROUP_SHARING_ALREADY_SHARED",
        "This item is already shared with the selected group.",
    )


def stale() -> OperationsError:
    return OperationsError(
        409,
        "GROUP_SHARING_EVIDENCE_STALE",
        "The bounded sharing evidence is no longer current. Read it again before a new preview.",
    )


@dataclass(frozen=True, repr=False)
class SharingSnapshot:
    organization: str
    principal: SharingPrincipal
    item: SharingItem
    group: SharingGroup


@dataclass(frozen=True, repr=False)
class NativeSharingEvidence:
    snapshot: SharingSnapshot
    fingerprint: str
    checked_at: datetime
    confirm_current: Callable[[], None]


class SharingEvidenceReader:
    DEADLINE_SECONDS = 20.0
    # Includes the complete observation, starting before its first GET; never reset by reuse.
    USE_SECONDS = 15.0

    def __init__(self, client: InventoryClient, current: Callable[[], None], *, clock: Clock | None = None):
        self._client = client.with_confirmation(current, strict_json=True)
        self._current, self._clock = current, clock or Clock()

    def native_client(self) -> InventoryClient:
        """The same session-bound client, for the one fixed dispatch POST.

        Only the governed dispatch service may use it, and only after a committed
        intent; it never widens the read evidence or its freshness fence.
        """
        return self._client

    async def observe(
        self, actor: Actor, item_id: str, group_id: str, operation: str = "share"
    ) -> NativeSharingEvidence:
        self._current()
        try:
            item_id, group_id = selected_id(item_id), selected_id(group_id)
            username = text(actor.username, 128)
            if operation not in ("share", "unshare"):
                raise ValueError("An exact sharing operation is required.")
            if actor.portal != self._client.portal_target.base_url:
                raise ValueError("Selected Portal does not match.")
            # Validate the complete owner path before any native read; no arbitrary URL or query.
            self._client.portal_target.endpoint(
                "sharing", "rest", "content", "users", username, "items", item_id
            )
        except ValueError:
            raise unverified() from None
        began, began_mono = self._clock.now(), self._clock.monotonic()
        valid = True

        def confirm() -> None:
            nonlocal valid
            self._current()
            now, mono = self._clock.now(), self._clock.monotonic()
            elapsed = (now - began).total_seconds()
            if (
                not valid
                or not math.isfinite(began_mono)
                or not math.isfinite(mono)
                or not 0 <= elapsed < self.USE_SECONDS
                or not began_mono <= mono < began_mono + self.USE_SECONDS
            ):
                valid = False
                raise stale()

        confirm()
        deadline = asyncio.timeout(self.DEADLINE_SECONDS)
        try:
            async with deadline:
                before = await self._snapshot(username, item_id, group_id, operation)
                after = await self._snapshot(username, item_id, group_id, operation)
                if after != before:
                    raise unverified()
                confirm()
                checked = self._clock.now()
        except AlreadySharedError:
            self._current()
            raise already_shared() from None
        except (SharingError, ValueError):
            self._current()
            raise unverified() from None
        except TimeoutError:
            if not deadline.expired():
                raise
            self._current()
            raise OperationsError(
                504,
                "GROUP_SHARING_EVIDENCE_TIMEOUT",
                "Current sharing evidence exceeded its observation time limit.",
            ) from None
        payload = {"v": 1, "portal": self._client.portal_target.base_url, "snapshot": asdict(after)}
        fingerprint = sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        confirm()
        return NativeSharingEvidence(after, fingerprint, checked, confirm)

    async def _snapshot(
        self, username: str, item_id: str, group_id: str, operation: str = "share"
    ) -> SharingSnapshot:
        self._current()
        # Two waves, not one: the item read needs the owner's user-content
        # path, and for an administrator the owner is only known after the
        # operator read establishes the role. Wave one reads the portal and
        # the operator; wave two reads the item (owner path) and the group.
        # A publisher never takes the discovery read: the owner is the actor.
        try:
            async with asyncio.TaskGroup() as tasks:
                org_task = tasks.create_task(
                    self._client.portal_read(
                        ("sharing", "rest", "portals", "self"), "sharing/rest/portals/self"
                    )
                )
                user_task = tasks.create_task(
                    self._client.portal_read(
                        ("sharing", "rest", "community", "self"), "sharing/rest/community/self"
                    )
                )
        except BaseExceptionGroup as failure:
            raise _first_failure(failure) from None
        org = organization(org_task.result().body)
        user = principal(user_task.result().body, username, org)
        owner = username
        if user.is_admin:
            # The owner-link read below needs the owner's path. The flat item
            # resource names the owner; it proves nothing by itself — the
            # owner-path read that follows verifies the item and its sharing.
            self._client.portal_target.endpoint("sharing", "rest", "content", "items", item_id)
            discovered = await self._client.portal_read(
                ("sharing", "rest", "content", "items", item_id),
                "sharing/rest/content/items/{itemId}",
            )
            owner = _discover_owner(discovered.body, item_id)
        try:
            async with asyncio.TaskGroup() as tasks:
                item_task = tasks.create_task(
                    self._client.portal_read(
                        ("sharing", "rest", "content", "users", owner, "items", item_id),
                        "sharing/rest/content/users/{userName}/items/{itemId}",
                    )
                )
                group_task = tasks.create_task(
                    self._client.portal_read(
                        ("sharing", "rest", "community", "groups", group_id),
                        "sharing/rest/community/groups/{groupId}",
                    )
                )
        except BaseExceptionGroup as failure:
            raise _first_failure(failure) from None
        item = owned_private_item(
            item_task.result().body,
            item_id,
            username,
            group_id,
            operation,
            admin=user.is_admin,
        )
        group = ordinary_group(
            group_task.result().body,
            group_id,
            username,
            org,
            require_membership=not user.is_admin,
        )
        self._current()
        return SharingSnapshot(org, user, item, group)


def _discover_owner(body: dict, item_id: str) -> str:
    """The owner named by the flat item resource, for an administrator's
    owner-path read. It names the owner only; the owner-path read that
    follows verifies the item, its owner link and its sharing."""
    if type(body) is not dict or body.get("id") != item_id:
        raise ValueError("An explicit item owner is unavailable.")
    return text(body.get("owner"), 128)


def _first_failure(group: BaseExceptionGroup) -> BaseException:
    failure = group.exceptions[0]
    return _first_failure(failure) if isinstance(failure, BaseExceptionGroup) else failure
