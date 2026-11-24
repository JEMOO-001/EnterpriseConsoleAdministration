"""Private strict native evidence for a future bounded group-sharing workflow.

These projections establish a conservative candidate subset, not Console write authority,
dependency safety, native transactions or effective access for an investigated user.
"""

import re
from dataclasses import dataclass

from app.access.evidence import MAX_ITEM_GROUPS
from app.clients.portal_payloads import (
    PortalGroup,
    PortalItemResponse,
    PortalOrganization,
    PortalPrincipal,
)
from app.core.identifiers import scalar_text as scalar_text
from app.core.identifiers import selected_id as selected_id
from app.core.identifiers import text as text

_IDENTIFIER = re.compile(r"[0-9a-f]{32}")
_ORGANIZATION = re.compile(r"[A-Za-z0-9_-]{1,64}")
MAX_INTEGER = 2**53 - 1

# The single governed-sharing item-type allowlist. Evidence, preview/action
# models, impact and the dependency plan all use this one tuple; no other
# module may hardcode its own copy of the supported types. Portal shares
# every item type through the same owner share endpoint, so a service item
# is admitted here exactly when it is a layer a web map or app depends on:
# Feature / Map / Image / Vector Tile services. Every other safety rule
# still applies unchanged to service items (owner, admin control, private,
# not protected, exact grants, verified evidence). Hosted services are
# admitted since 2026-11-16 by the maintainer's explicit approval that day: a hosted
# service goes through exactly the same governed path as a referenced one,
# because Portal shares it through the same owner share endpoint and the
# evidence fields are identical. Only the "distributed collaboration"
# type-keyword exclusion below remains: those items are shared via
# collaboration, a different mechanism, and still fail evidence verification.
GOVERNED_SHARING_ITEM_TYPES = (
    "Web Map",
    "Web Mapping Application",
    "Feature Service",
    "Map Service",
    "Image Service",
    "Vector Tile Service",
)


def integer(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INTEGER:
        raise ValueError("Required native integer evidence is unavailable.")
    return value


def strings(value: object, maximum: int, width: int = 128) -> tuple[str, ...]:
    if type(value) is not list or len(value) > maximum:
        raise ValueError("Required bounded native list is unavailable.")
    result = tuple(text(entry, width) for entry in value)
    if len(set(result)) != len(result):
        raise ValueError("Native evidence contains duplicate entries.")
    return tuple(sorted(result))


def organization(body: PortalOrganization) -> str:
    value = body.get("id")
    if type(value) is not str or not _ORGANIZATION.fullmatch(value):
        raise ValueError("Current organization evidence is unavailable.")
    return value


@dataclass(frozen=True, repr=False)
class SharingPrincipal:
    username: str
    role: str
    role_id: str | None
    privileges: tuple[str, ...]

    @property
    def is_admin(self) -> bool:
        """A Portal Administrator, established from Portal's own role for the
        signed-in user — the same ``org_admin`` role the user-trace graphs
        read from the directory user detail. Any other role, including a
        custom role with admin-like privileges, is not an administrator here:
        admin sharing falls back to the owner-only rule instead of assuming
        the privilege."""
        return self.role == "org_admin"


class AlreadySharedError(ValueError):
    """A share target is already in the item's groups. Distinct from a generic
    unverified candidate so the preview can refuse it with its own code
    instead of the coarse evidence error."""


def principal(body: PortalPrincipal, username: str, org: str) -> SharingPrincipal:
    privileges = strings(body.get("privileges"), 512)
    role_id = body.get("roleId")
    if role_id not in (None, ""):
        role_id = text(role_id, 128)
    else:
        role_id = None
    if (
        body.get("username") != username
        or body.get("orgId") != org
        or body.get("disabled") is not False
        or "portal:user:shareToGroup" not in privileges
    ):
        raise ValueError("Current owner sharing privileges are unverified.")
    return SharingPrincipal(username, text(body.get("role"), 64), role_id, privileges)


@dataclass(frozen=True, repr=False)
class SharingItem:
    id: str
    owner: str
    title: str
    kind: str
    modified_ms: int
    keywords: tuple[str, ...]
    groups: tuple[str, ...] = ()


def owned_private_item(
    body: PortalItemResponse,
    identifier: str,
    username: str,
    group_id: str,
    operation: str = "share",
    *,
    admin: bool = False,
) -> SharingItem:
    """Verify an owner item as a candidate for one exact group-sharing change.

    Share candidates list their current groups in ``groups``: the target
    group must NOT already be among them, so a share adds to the list instead
    of requiring a private item. Unshare candidates must list the target
    group among theirs; any other groups stay shared. Portal 11.4 reports a
    group-shared item with ``access``/``sharing.access`` of either "private"
    or "shared", so both operations accept either; an org/public item is
    never a candidate for either operation, because the share form always
    sends ``everyone=false, org=false`` and would silently strip that access.

    ``username`` is the signed-in actor. The item owner must be that actor,
    unless ``admin`` is true: a Portal Administrator may share an item owned
    by another user, and then the owner is whoever the item names. Admin
    status must already be established from Portal before calling; it is
    never assumed here.
    """
    item, sharing = body.get("item"), body.get("sharing")
    if type(item) is not dict or type(sharing) is not dict:
        raise ValueError("An explicit owner-link item and sharing snapshot is required.")
    keywords = strings(item.get("typeKeywords"), 100)
    if operation not in ("share", "unshare") or not _IDENTIFIER.fullmatch(group_id):
        raise ValueError("An exact sharing operation and target group are required.")
    owner = item.get("owner")
    if type(owner) is not str:
        raise ValueError("An explicit item owner is required.")
    if admin:
        owner = text(owner, 128)
    elif owner != username:
        raise ValueError("The selected item is not owned by the signed-in user.")
    groups = sharing.get("groups")
    item_access = item.get("access")
    sharing_access = sharing.get("access")
    if (
        item.get("id") != identifier
        or item.get("type") not in GOVERNED_SHARING_ITEM_TYPES
        or item_access not in ("private", "shared")
        or item.get("itemControl") != "admin"
        or item.get("protected") is not False
        or item.get("classification") not in (None, {})
        or item.get("groupDesignations") not in (None, "", [])
        or sharing_access not in ("private", "shared")
        or type(groups) is not list
        or len(groups) > MAX_ITEM_GROUPS
        or any(type(entry) is not str or not _IDENTIFIER.fullmatch(entry) for entry in groups)
        or len(set(groups)) != len(groups)
        or any(keyword.casefold() in ("distributed collaboration") for keyword in keywords)
    ):
        raise ValueError("The selected item is not a verified owner candidate.")
    if operation == "share" and group_id in groups:
        raise AlreadySharedError("The selected item is already shared with the selected group.")
    if operation == "unshare" and group_id not in groups:
        raise ValueError("The selected item is not shared with the selected group.")
    return SharingItem(
        identifier,
        owner,
        text(item.get("title")),
        item["type"],
        integer(item.get("modified")),
        keywords,
        tuple(groups),
    )


@dataclass(frozen=True, repr=False)
class SharingGroup:
    id: str
    owner: str
    title: str
    modified_ms: int
    access: str
    caller_membership: str
    view_only: bool


def ordinary_group(
    body: PortalGroup,
    identifier: str,
    username: str,
    org: str,
    *,
    membership_username: str | None = None,
    require_membership: bool = True,
) -> SharingGroup:
    """Verify an ordinary same-organization contribution group.

    ``username`` is the signed-in actor. ``membership_username`` is the user
    whose membership this group read must prove — the actor by default. It is
    only skipped (``require_membership=False``) for an administrator sharing
    on another user's behalf: the group read reports the *caller's*
    membership, so it cannot prove the *owner's*, and the actor's own
    membership is not required then. The owner's membership is established
    separately from the owner's user profile before any preview is saved;
    this function then checks only the group's own shape and records the
    administrator's observed membership, or ``"none"`` when Portal reports
    the administrator is not a member at all.
    """
    membership = body.get("userMembership")
    owner = text(body.get("owner"), 128)
    view_only = body.get("isViewOnly")
    if (
        body.get("id") != identifier
        or body.get("orgId") != org
        or body.get("access") not in ("private", "org", "public")
        # Missing fields are not negative evidence. This subset needs positive exact values.
        or type(body.get("capabilities")) is not list
        or body["capabilities"]
        or body.get("membershipAccess") != "org"
        or body.get("isReadOnly") is not False
        or body.get("leavingDisallowed") is not False
        or type(view_only) is not bool
    ):
        raise ValueError("An ordinary same-organization contribution group is unverified.")
    member_user = username if membership_username is None else membership_username
    member_type = membership.get("memberType") if type(membership) is dict else None
    if require_membership:
        if type(membership) is not dict:
            raise ValueError("Current caller membership is unavailable.")
        if (
            membership.get("username") != member_user
            or member_type not in ("owner", "admin", "member")
            or (member_type == "owner") != (owner == member_user)
            or (view_only and member_type == "member")
        ):
            raise ValueError("An ordinary same-organization contribution group is unverified.")
        caller_membership = member_type
    elif member_type in ("owner", "admin", "member"):
        if (member_type == "owner") != (owner == username) or (view_only and member_type == "member"):
            raise ValueError("An ordinary same-organization contribution group is unverified.")
        caller_membership = member_type
    else:
        caller_membership = "none"
    return SharingGroup(
        identifier,
        owner,
        text(body.get("title")),
        integer(body.get("modified")),
        body["access"],
        caller_membership,
        view_only,
    )
