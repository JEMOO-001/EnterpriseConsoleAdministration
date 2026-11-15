from datetime import UTC, datetime

from app.clients.directory import DirectoryClient
from app.clients.sharing import SharingError
from app.directory.mapping import (
    MAX_GROUPS,
    MAX_PRIVILEGES,
    bounded_list,
    membership_type,
    page_rows,
    parse_group,
    parse_member,
    parse_owner,
    parse_role,
    parse_user,
    privilege_list,
)
from app.directory.models import (
    GroupDetail,
    GroupMembersPage,
    GroupSort,
    GroupsPage,
    IdentityProvidersPage,
    OrganizationSummary,
    RolesPage,
    SortOrder,
    UserDetail,
    UserMembership,
    UserSort,
    UsersPage,
)
from app.directory.organization import project_organization
from app.directory.query import literal_query


class DirectoryService:
    """Read-only users, groups, and roles exactly as Portal reports them to one signed-in identity."""

    def __init__(self, client: DirectoryClient):
        self._client = client

    @property
    def scope(self) -> str:
        return self._client.scope

    def _paging(self, start: int, total: int, next_start: int) -> dict:
        return {
            "total": total,
            "next_start": next_start,
            "start": start,
            "scope": self.scope,
            "checked_at": datetime.now(UTC),
        }

    async def users(
        self, query: str, start: int, num: int, sort: UserSort = "username", order: SortOrder = "asc"
    ) -> UsersPage:
        body = await self._client.search_users(literal_query(query), start, num, sort, order)
        # Documented examples return "results"; the operation table names "users". Either is validated.
        key = "results" if "results" in body else "users"
        rows, total, next_start = page_rows(body, key, start, num, "user search results")
        return UsersPage(users=[parse_user(row) for row in rows], **self._paging(start, total, next_start))

    async def user_detail(self, username: str) -> UserDetail:
        body = await self._client.user(username)
        user = parse_user(body)
        if user.username.casefold() != username.casefold():
            raise SharingError("INVALID_RESPONSE", "Portal returned a profile for a different user.")
        groups, groups_truncated = bounded_list(body, "groups", MAX_GROUPS, "group memberships")
        privileges, privileges_truncated = privilege_list(body, "user privileges")
        memberships = (
            None
            if groups is None
            else [
                UserMembership(group=parse_group(raw), member_type=membership_type(raw, username))
                for raw in groups
            ]
        )
        notes = [
            "Account, role, and privilege fields are reported by Portal to the signed-in identity; "
            "they are not an effective-access test."
        ]
        if memberships is None:
            notes.append(
                "Portal did not report group memberships to this identity; this does not mean the user has none."
            )
        elif any(membership.member_type == "unknown" for membership in memberships):
            notes.append("Membership type is unknown where Portal did not attribute it to this user.")
        if groups_truncated:
            notes.append(f"Only the first {MAX_GROUPS} reported group memberships are shown.")
        if privileges is None:
            notes.append(
                "Portal did not report privileges to this identity; this does not mean the user has none."
            )
        if privileges_truncated:
            notes.append(f"Only the first {MAX_PRIVILEGES} reported privileges are shown.")
        return UserDetail(
            user=user,
            groups=memberships,
            groups_truncated=groups_truncated,
            privileges=privileges,
            privileges_truncated=privileges_truncated,
            scope=self.scope,
            checked_at=datetime.now(UTC),
            notes=notes,
        )

    async def groups(
        self, query: str, start: int, num: int, sort: GroupSort = "title", order: SortOrder = "asc"
    ) -> GroupsPage:
        body = await self._client.search_groups(literal_query(query), start, num, sort, order)
        rows, total, next_start = page_rows(body, "results", start, num, "group search results")
        return GroupsPage(groups=[parse_group(row) for row in rows], **self._paging(start, total, next_start))

    async def group(self, group_id: str) -> GroupDetail:
        group_id = group_id.lower()
        group = parse_group(await self._client.group(group_id))
        if group.id != group_id:
            raise SharingError("INVALID_RESPONSE", "Portal returned metadata for a different group.")
        return GroupDetail(
            group=group,
            scope=self.scope,
            checked_at=datetime.now(UTC),
            notes=[
                "Group metadata is shown as visible to the signed-in identity. "
                "Members are listed separately; content shared to the group is not inspected."
            ],
        )

    async def group_members(self, group_id: str, start: int, num: int) -> GroupMembersPage:
        body = await self._client.group_members(group_id.lower(), start, num)
        rows, total, next_start = page_rows(body, "users", start, num, "group members")
        return GroupMembersPage(
            members=[parse_member(row) for row in rows],
            owner=parse_owner(body),
            **self._paging(start, total, next_start),
        )

    async def roles(self, start: int, num: int) -> RolesPage:
        body = await self._client.roles(start, num)
        rows, total, next_start = page_rows(body, "roles", start, num, "roles")
        return RolesPage(roles=[parse_role(row) for row in rows], **self._paging(start, total, next_start))

    async def organization(self) -> OrganizationSummary:
        return await self._organization()

    async def _organization(self) -> OrganizationSummary:
        # Read once; the identity-provider listing below reuses the same projection.
        body = await self._client.organization()
        if not isinstance(body, dict):
            raise SharingError("INVALID_RESPONSE", "Portal returned malformed organization metadata.")
        projected = project_organization(body)
        return OrganizationSummary(
            scope=self.scope,
            checked_at=datetime.now(UTC),
            **projected,
        )

    async def identity_providers(self) -> IdentityProvidersPage:
        summary = await self._organization()
        return IdentityProvidersPage(
            providers=[summary.identity_provider] if summary.identity_provider else [],
            scope=summary.scope,
            checked_at=summary.checked_at,
            notes=summary.notes,
        )
