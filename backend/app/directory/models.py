from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

GroupId = Annotated[str, StringConstraints(pattern=r"^[a-fA-F0-9]{32}$")]
Visibility = Literal["private", "org", "public", "unknown"]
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


class UserMembership(BaseModel):
    group: PortalGroup
    member_type: Literal["owner", "admin", "member", "none", "unknown"]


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
