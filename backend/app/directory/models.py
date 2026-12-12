from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

GroupId = Annotated[str, StringConstraints(pattern=r"^[a-fA-F0-9]{32}$")]
Visibility = Literal["private", "org", "public", "unknown"]
MemberType = Literal["owner", "admin", "member", "none", "unknown"]
UserSort = Literal["username", "fullname", "created"]
GroupSort = Literal["title", "owner", "created", "modified"]
SortOrder = Literal["asc", "desc"]


class PortalUser(BaseModel):
    """Allowlisted account facts; email, IdP names, MFA, credits, and quotas are never carried."""

    username: str
    full_name: str | None
    role: str | None
    role_id: str | None
    access: Visibility
    provider: str | None
    disabled: bool | None
    last_login_ms: int | None
    created_ms: int | None
    org_id: str | None
    user_type: str | None = None


class PortalGroup(BaseModel):
    id: GroupId
    title: str
    owner: str
    access: Visibility
    snippet: str | None
    org_id: str | None
    created_ms: int | None
    modified_ms: int | None
    is_invitation_only: bool | None
    is_view_only: bool | None
    # Reported member count when Portal supplied it; None means unknown, never zero.
    member_count: int | None = None
    # The signed-in user's membership in this group, when the listing knows it
    # (the "mine" listing); None means the listing did not establish it.
    member_type: MemberType | None = None


class UserMembership(BaseModel):
    group: PortalGroup
    member_type: MemberType


class UserDetail(BaseModel):
    user: PortalUser
    groups: list[UserMembership] | None
    groups_truncated: bool
    privileges: list[str] | None
    privileges_truncated: bool
    scope: str
    checked_at: datetime
    notes: list[str]


class GroupDetail(BaseModel):
    group: PortalGroup
    scope: str
    checked_at: datetime
    notes: list[str]


class GroupMember(BaseModel):
    username: str
    full_name: str | None
    member_type: Literal["admin", "member", "unknown"]
    joined_ms: int | None


class GroupOwner(BaseModel):
    username: str
    full_name: str | None


class PortalRole(BaseModel):
    """Role metadata as Portal reports it; never an effective-privilege conclusion for a user."""

    id: str
    name: str
    description: str | None
    privileges: list[str] | None
    privileges_truncated: bool
    created_ms: int | None
    modified_ms: int | None


class DirectoryPage(BaseModel):
    total: int
    next_start: int
    start: int
    scope: str
    checked_at: datetime


class UsersPage(DirectoryPage):
    users: list[PortalUser]


class GroupsPage(DirectoryPage):
    groups: list[PortalGroup]


class GroupMembersPage(DirectoryPage):
    members: list[GroupMember]
    owner: GroupOwner | None


class RolesPage(DirectoryPage):
    roles: list[PortalRole]


class OrganizationIdentityProvider(BaseModel):
    """One identity provider as Portal reports it in portals/self.idp; never a completeness claim."""

    name: str | None
    type: str | None


class OrganizationSummary(BaseModel):
    """Allowlisted organization facts; a missing field is unknown, never invented."""

    org_id: str | None
    name: str | None
    description: str | None
    access: Visibility
    identity_provider: OrganizationIdentityProvider | None
    scope: str
    checked_at: datetime
    notes: list[str]


class IdentityProvidersPage(BaseModel):
    """The identity providers Portal reported to the signed-in identity (zero or one in 11.4)."""

    providers: list[OrganizationIdentityProvider]
    scope: str
    checked_at: datetime
    notes: list[str]
