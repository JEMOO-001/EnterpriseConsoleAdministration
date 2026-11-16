"""Private strict native evidence for a future bounded group-sharing workflow.

These projections establish a conservative candidate subset, not Console write authority,
dependency safety, native transactions or effective access for an investigated user.
"""

import re
from dataclasses import dataclass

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
    body: PortalItemResponse, identifier: str, username: str, expected_groups: tuple[str, ...] = ()
) -> SharingItem:
    """Verify an owner item as a candidate for one exact group-sharing change.

    Share candidates must have no groups shared yet (``expected_groups`` empty).
    Unshare candidates must be shared with exactly the selected group and no
    other group (``expected_groups`` holds that one group id). Portal 11.4
    reports a group-shared item with ``access``/``sharing.access`` of either
    "private" or "shared", so the unshare candidate accepts either; an
    org/public item is never a candidate for either operation.
    """
    item, sharing = body.get("item"), body.get("sharing")
    if type(item) is not dict or type(sharing) is not dict:
        raise ValueError("An explicit owner-link item and sharing snapshot is required.")
    keywords = strings(item.get("typeKeywords"), 100)
    if (
        type(expected_groups) is not tuple
        or len(expected_groups) > 1
        or any(type(entry) is not str or not _IDENTIFIER.fullmatch(entry) for entry in expected_groups)
        or len(set(expected_groups)) != len(expected_groups)
    ):
        raise ValueError("An exact expected group list is required.")
    groups = sharing.get("groups")
    item_access = item.get("access")
    sharing_access = sharing.get("access")
    if expected_groups:
        item_access_ok = item_access in ("private", "shared")
        sharing_access_ok = sharing_access in ("private", "shared")
    else:
        item_access_ok = item_access == "private"
        sharing_access_ok = sharing_access == "private"
    if (
        item.get("id") != identifier
        or item.get("owner") != username
        or item.get("type") not in GOVERNED_SHARING_ITEM_TYPES
        or not item_access_ok
        or item.get("itemControl") != "admin"
        or item.get("protected") is not False
        or item.get("classification") not in (None, {})
        or item.get("groupDesignations") not in (None, "", [])
        or not sharing_access_ok
        or type(groups) is not list
        or any(type(entry) is not str for entry in groups)
        or tuple(groups) != expected_groups
        or any(keyword.casefold() in ("distributed collaboration") for keyword in keywords)
    ):
        if expected_groups:
            raise ValueError("The selected item is not a verified shared owner candidate.")
        raise ValueError("The selected item is not a verified private owner candidate.")
    return SharingItem(
        identifier,
        username,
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


def ordinary_group(body: PortalGroup, identifier: str, username: str, org: str) -> SharingGroup:
    membership = body.get("userMembership")
    if type(membership) is not dict:
        raise ValueError("Current caller membership is unavailable.")
    owner = text(body.get("owner"), 128)
    member_type, view_only = membership.get("memberType"), body.get("isViewOnly")
    if (
        body.get("id") != identifier
        or body.get("orgId") != org
        or membership.get("username") != username
        or member_type not in ("owner", "admin", "member")
        or (member_type == "owner") != (owner == username)
        or type(view_only) is not bool
        or (view_only and member_type == "member")
        or body.get("access") not in ("private", "org", "public")
        # Missing fields are not negative evidence. This subset needs positive exact values.
        or type(body.get("capabilities")) is not list
        or body["capabilities"]
        or body.get("membershipAccess") != "org"
        or body.get("isReadOnly") is not False
        or body.get("leavingDisallowed") is not False
    ):
        raise ValueError("An ordinary same-organization contribution group is unverified.")
    return SharingGroup(
        identifier,
        owner,
        text(body.get("title")),
        integer(body.get("modified")),
        body["access"],
        member_type,
        view_only,
    )
