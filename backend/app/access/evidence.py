"""Request-scoped membership evidence for one investigated user.

Every fact is what Portal reports to the signed-in identity. A positive overlap is a sharing
prerequisite only; missing, empty, hidden, conflicting, or truncated evidence never becomes
nonmembership.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.clients.access import AccessEvidenceClient
from app.clients.sharing import PortalAuthenticationError, SharingError, scalar_text
from app.content.models import AccessGroup, AccessSubject, PortalItem, SelectedGroupMembership
from app.directory.mapping import GROUP_ID, MAX_GROUPS, MAX_IDENTIFIER, MAX_LABEL, malformed
from app.directory.service import DirectoryService

MAX_ITEM_GROUPS = 100
SHARING_BUCKETS = ("admin", "member", "other")


def organization_id(value: object) -> str | None:
    """Organization identifiers are compared only when exact, nonblank, printable, and bounded."""
    if (
        isinstance(value, str)
        and 0 < len(value) <= MAX_IDENTIFIER
        and value == value.strip()
        and value.isprintable()
    ):
        return value
    return None


def item_sharing_groups(body: dict) -> tuple[dict[str, str], bool]:
    """Titles by lowercase group ID across the documented admin/member/other arrays, bounded.

    The arrays classify the calling identity's own membership, so they are joined into one list
    of visible shares and never read as the investigated user's membership.
    """
    groups: dict[str, str] = {}
    truncated = False
    for bucket in SHARING_BUCKETS:
        rows = body.get(bucket)
        if not isinstance(rows, list):
            raise malformed("item sharing groups")
        for row in rows:
            group_id = row.get("id") if isinstance(row, dict) else None
            title = row.get("title") if isinstance(row, dict) else None
            if (
                not isinstance(group_id, str)
                or not GROUP_ID.fullmatch(group_id)
                or not isinstance(title, str)
                or not title.strip()
                or len(title) > MAX_LABEL
                or not scalar_text(title)
            ):
                raise malformed("item sharing groups")
            group_id = group_id.lower()
            if group_id in groups:
                continue
            if len(groups) >= MAX_ITEM_GROUPS:
                truncated = True
                continue
            groups[group_id] = title
    return groups, truncated


log = logging.getLogger("enterprise_console.access")


@dataclass(frozen=True)
class ItemGroups:
    status: Literal["observed", "unavailable"]
    groups: dict[str, str] = field(default_factory=dict)
    truncated: bool = False
    failure_code: str | None = None


@dataclass
class MembershipEvidence:
    """What one investigation learned about its subject; never cached or shared between requests."""

    username: str
    status: Literal["observed", "unavailable"] = "unavailable"
    disabled: bool | None = None
    org_id: str | None = None
    # Positive reported memberships by lowercase group ID; None when Portal reported none at all.
    memberships: dict[str, str] | None = None
    memberships_truncated: bool = False
    conflicting_memberships: set[str] = field(default_factory=set)
    # True only when the subject's and this Portal's organization identifiers are valid and equal.
    org_match: bool | None = None
    item_groups: dict[str, ItemGroups] = field(default_factory=dict)
    timed_out: bool = False
    checked_at: datetime | None = None
    notes: list[str] = field(default_factory=list)

    def matched_groups(self, item_id: str) -> list[AccessGroup]:
        shared = self.item_groups.get(item_id)
        if not self.memberships or shared is None:
            return []
        return [
            AccessGroup(id=group_id, title=title)
            for group_id, title in shared.groups.items()
            if group_id in self.memberships
        ]

    def subject(self) -> AccessSubject:
        return AccessSubject(
            username=self.username,
            status=self.status,
            disabled=self.disabled,
            org_id=self.org_id,
            group_count=None if self.memberships is None else len(self.memberships),
            groups_truncated=self.memberships_truncated,
            checked_at=self.checked_at,
            notes=self.notes,
        )


class MembershipEvidenceService:
    """Reads one subject's profile once, this Portal's organization once when an org-shared item
    needs it, and the visible group sharing of items where the subject's memberships could matter.
    Group member lists, external URLs, and other organizations are never read."""

    EVIDENCE_SECONDS = 15

    def __init__(self, directory: DirectoryService, client: AccessEvidenceClient):
        self._directory = directory
        self._client = client

    async def collect(self, username: str, items: list[PortalItem]) -> MembershipEvidence:
        """`username` is already normalized; `items` are observed, not publicly shared, and not
        owned by the subject. Portal failures become unknown evidence, except an ended session."""
        evidence = MembershipEvidence(username)
        try:
            # The budget includes time spent queued at the shared request gate.
            async with asyncio.timeout(self.EVIDENCE_SECONDS):
                await self._profile(evidence)
                if evidence.status == "observed" and any(item.sharing == "org" for item in items):
                    await self._organization(evidence)
                await self._item_groups(
                    evidence, [item.id for item in items if self._groups_could_help(evidence, item)]
                )
        except TimeoutError:
            evidence.timed_out = True
            evidence.notes.append(
                "The membership evidence time budget ended; checks that did not finish remain unknown."
            )
        # Evidence gathered before a sign-out or expiry is never returned to the browser.
        self._client.confirm_session()
        return evidence

    async def group_membership(self, username: str, group_id: str) -> SelectedGroupMembership:
        """Read one user's reported membership list and project one exact group only."""
        if not GROUP_ID.fullmatch(group_id):
            raise SharingError("INVALID_INPUT", "Choose a valid group identifier.", 422)
        group_id = group_id.lower()
        evidence = MembershipEvidence(username)
        try:
            async with asyncio.timeout(self.EVIDENCE_SECONDS):
                await self._profile(evidence)
        except TimeoutError:
            evidence.timed_out = True
        # A concurrent sign-out outranks partial membership evidence.
        self._client.confirm_session()
        if (
            evidence.status != "observed"
            or evidence.memberships is None
            or group_id in evidence.conflicting_memberships
        ):
            state = "unavailable"
        elif group_id in evidence.memberships:
            state = "reported_member"
        else:
            state = "not_reported"
        return SelectedGroupMembership(
            username=username,
            group_id=group_id,
            state=state,
            memberships_truncated=evidence.memberships_truncated,
            checked_at=evidence.checked_at,
        )

    @staticmethod
    def _groups_could_help(evidence: MembershipEvidence, item: PortalItem) -> bool:
        if not evidence.memberships:
            return False
        if item.sharing == "org":
            return evidence.org_match is not True
        return item.sharing in ("shared", "unknown")

    async def _profile(self, evidence: MembershipEvidence) -> None:
        try:
            detail = await self._directory.user_detail(evidence.username)
        except SharingError as error:
            log.warning("Portal user profile read failed: %s", error.code)
            evidence.notes.append(f"Portal profile response: {error.code}.")
            evidence.notes.append(
                "The subject's profile was not visible to the signed-in identity or was not valid; "
                "account state and memberships are unknown."
            )
            return
        evidence.status, evidence.checked_at = "observed", detail.checked_at
        evidence.disabled = detail.user.disabled
        evidence.org_id = organization_id(detail.user.org_id)
        evidence.notes.append(
            "Account and membership facts are reported by Portal to the signed-in identity; "
            "they are not an effective-access test."
        )
        if detail.groups is None:
            evidence.notes.append(
                "Portal did not report this user's group memberships; this does not mean the user has none."
            )
            return
        # The profile lists the user's own groups, so a group attributed to the caller or not at all
        # still reports membership. Only an explicit "none" for this user contradicts it.
        conflicting = {item.group.id for item in detail.groups if item.member_type == "none"}
        evidence.conflicting_memberships = conflicting
        evidence.memberships = {
            item.group.id: item.group.title for item in detail.groups if item.group.id not in conflicting
        }
        evidence.memberships_truncated = detail.groups_truncated
        if conflicting:
            evidence.notes.append(
                f"{len(conflicting)} reported group(s) also state that this user is not a member; "
                "they are treated as unknown, not as membership."
            )
        if not evidence.memberships:
            evidence.notes.append(
                "No usable group memberships were reported; hidden or unreported memberships are not ruled out."
            )
        if detail.groups_truncated:
            evidence.notes.append(f"Only the first {MAX_GROUPS} reported group memberships are compared.")

    async def _organization(self, evidence: MembershipEvidence) -> None:
        if evidence.org_id is None:
            evidence.notes.append(
                "Portal did not report a valid organization for this user; organization sharing remains unknown."
            )
            return
        try:
            portal_org = organization_id((await self._client.organization()).get("id"))
        except SharingError as error:
            log.warning("Portal organization read failed: %s", error.code)
            evidence.notes.append(f"Portal organization response: {error.code}.")
            portal_org = None
        if portal_org is None:
            evidence.notes.append(
                "This Portal's organization identifier was not available; organization sharing remains unknown."
            )
            return
        evidence.org_match = portal_org == evidence.org_id
        if not evidence.org_match:
            evidence.notes.append(
                "The user's reported organization differs from this Portal's organization; "
                "organization sharing remains unknown."
            )

    async def _item_groups(self, evidence: MembershipEvidence, item_ids: list[str]) -> None:
        for item_id in item_ids:
            # A read that does not finish within the budget stays unavailable.
            evidence.item_groups[item_id] = ItemGroups("unavailable")
        try:
            async with asyncio.TaskGroup() as group:
                for item_id in item_ids:
                    group.create_task(self._load_item_groups(evidence, item_id))
        except BaseExceptionGroup as failure:
            # An ended session outranks sibling failures, so it is never reported as missing evidence.
            ended = failure.subgroup(PortalAuthenticationError)
            raise (ended or failure).exceptions[0] from None

    async def _load_item_groups(self, evidence: MembershipEvidence, item_id: str) -> None:
        try:
            groups, truncated = item_sharing_groups(await self._client.item_groups(item_id))
        except SharingError as error:
            log.warning("Portal item group evidence read failed: %s", error.code)
            evidence.item_groups[item_id] = ItemGroups("unavailable", failure_code=error.code)
            return
        evidence.item_groups[item_id] = ItemGroups("observed", groups, truncated)
