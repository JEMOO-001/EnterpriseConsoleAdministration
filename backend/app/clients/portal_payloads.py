"""Typed shapes for Portal JSON payloads at the sharing boundary.

These are ``TypedDict``s with ``total=False``: they document the keys the
Console reads and let type-checkers catch a misspelled key, but they change
nothing at runtime. Portal JSON stays untrusted -- the projection functions in
``app.content.sharing_evidence`` still validate every value they use (types,
ranges, exact strings) and refuse anything unexpected. A key missing here
only means the Console does not read it, never that Portal guarantees it.
"""

from typing import TypedDict


class PortalOrganization(TypedDict, total=False):
    """``sharing/rest/portals/self``: only the organization id is read."""

    id: str


class PortalPrincipal(TypedDict, total=False):
    """``sharing/rest/community/self`` for the signed-in operator."""

    username: str
    orgId: str
    disabled: bool
    role: str
    roleId: str
    privileges: list[str]


class PortalItem(TypedDict, total=False):
    """One item record inside an owner-item response."""

    id: str
    owner: str
    title: str
    type: str
    access: str
    itemControl: str
    protected: bool
    classification: object
    groupDesignations: object
    typeKeywords: list[str]
    modified: int


class PortalSharing(TypedDict, total=False):
    """The ``sharing`` block of an owner-item response."""

    access: str
    groups: list[str]


class PortalItemResponse(TypedDict, total=False):
    """``sharing/rest/content/users/{user}/items/{item}``."""

    item: PortalItem
    sharing: PortalSharing


class PortalGroupMembership(TypedDict, total=False):
    """The caller's membership inside a group record."""

    username: str
    memberType: str


class PortalGroup(TypedDict, total=False):
    """``sharing/rest/community/groups/{group}``."""

    id: str
    owner: str
    title: str
    orgId: str
    access: str
    capabilities: list[object]
    membershipAccess: str
    isReadOnly: bool
    leavingDisallowed: bool
    isViewOnly: bool
    userMembership: PortalGroupMembership


class PortalAuthInfo(TypedDict, total=False):
    """The ``authInfo`` block of a sharing info response."""

    isTokenBasedSecurity: bool


class PortalSharingInfo(TypedDict, total=False):
    """``sharing/rest/info`` (health probe): auth mode and version only."""

    authInfo: PortalAuthInfo
    currentVersion: int | float | str


__all__ = [
    "PortalAuthInfo",
    "PortalGroup",
    "PortalGroupMembership",
    "PortalItem",
    "PortalItemResponse",
    "PortalOrganization",
    "PortalPrincipal",
    "PortalSharing",
    "PortalSharingInfo",
]
