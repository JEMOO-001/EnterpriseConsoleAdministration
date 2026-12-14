import asyncio
import logging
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
    MemberType,
    OrganizationSummary,
    PortalGroup,
    RolesPage,
    SortOrder,
    UserDetail,
    UserMembership,
    UserSort,
    UsersPage,
)
from app.directory.organization import project_organization
from app.directory.query import literal_query
from app.operations.policy import OperationsError

log = logging.getLogger("enterprise_console.directory")


def _group_sort_key(sort: GroupSort):
    """Sort key for one group field; unknown values sort last in ascending order."""

    def key(row: PortalGroup):
        value = {
            "title": row.title,
            "owner": row.owner,
            "created": row.created_ms,
            "modified": row.modified_ms,
        }[sort]
        if isinstance(value, str):
            return (False, value.casefold())
        return (value is None, value if value is not None else 0)

    return key


def _group_matches_query(row: PortalGroup, needle: str) -> bool:
    """A "mine" search matches the group title, owner, or snippet — not the
    title alone, so an Arabic search term (e.g. "مستقبل") also finds a group
    whose title is in English but whose description names it."""
    return any(needle in (value or "").casefold() for value in (row.title, row.owner, row.snippet))


def _has_rows(body: dict) -> bool:
    for key in ("results", "users"):
        if isinstance(body.get(key), list) and body[key]:
            return True
    return False


class DirectoryService:
    """Read-only users, groups, and roles exactly as Portal reports them to one signed-in identity."""

    def __init__(self, client: DirectoryClient, username: str | None = None):
        self._client = client
        # The signed-in username, when this service was built for a session; the
        # "mine" listing needs it to read the caller's own profile groups.
        self._username = username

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
        if not query.strip() and not _has_rows(body):
            # Some Portal versions return nothing for a blank community search; the organization
            # member listing is the documented way to list everyone, so try it (read only).
            try:
                alt = await self._client.org_users(start, num)
            except SharingError:
                alt = None
            if alt is not None and _has_rows(alt):
                body = alt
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
        self,
        query: str,
        start: int,
        num: int,
        sort: GroupSort = "title",
        order: SortOrder = "asc",
        *,
        mine: bool = False,
    ) -> GroupsPage:
        if mine:
            return await self.my_groups(query, start, num, sort, order)
        body = await self._client.search_groups(literal_query(query), start, num, sort, order)
        if not query.strip() and not _has_rows(body):
            # A blank group search can come back empty on Portal. Try the organization-wide
            # query Portal's own admin pages use, then fall back to the signed-in user's groups.
            try:
                org = await self._client.organization()
                org_id = org.get("id") if isinstance(org, dict) else None
                if isinstance(org_id, str) and org_id.isalnum():
                    alt = await self._client.search_groups(f"orgid:{org_id}", start, num, sort, order)
                    if _has_rows(alt):
                        body = alt
            except SharingError:
                pass
            if not _has_rows(body) and self._username is not None:
                return await self.my_groups(query, start, num, sort, order)
        rows, total, next_start = page_rows(body, "results", start, num, "group search results")
        return GroupsPage(groups=[parse_group(row) for row in rows], **self._paging(start, total, next_start))

    async def my_groups(
        self, query: str, start: int, num: int, sort: GroupSort = "title", order: SortOrder = "asc"
    ) -> GroupsPage:
        """Groups the signed-in user owns or belongs to, from their own profile.

        The global group search is index-based and may miss a private group the
        caller owns; the profile list is authoritative for owned/member groups,
        which are also the only groups an item can be shared to. Member counts
        are filled from the member list total where Portal did not report one.
        """
        if self._username is None:
            raise OperationsError(401, "SIGN_IN_REQUIRED", "Sign in to list your groups.")
        body = await self._client.user(self._username)
        parse_user(body)
        raw_groups, _truncated = bounded_list(body, "groups", MAX_GROUPS, "group memberships")
        rows: list[PortalGroup] = []
        for raw in raw_groups or []:
            member_type: MemberType = membership_type(raw, self._username)
            rows.append(parse_group(raw).model_copy(update={"member_type": member_type}))
        needle = query.strip().casefold()
        if needle:
            rows = [row for row in rows if _group_matches_query(row, needle)]
        rows.sort(key=_group_sort_key(sort), reverse=order == "desc")
        total = len(rows)
        page_rows_list = rows[start - 1 : start - 1 + num]

        # Member totals are independent reads (one per row that Portal left
        # uncounted); fetch them concurrently instead of one round trip each.
        # A failed count leaves the row uncounted, exactly as before.
        async def _count(row: PortalGroup) -> int | None:
            try:
                members = await self.group_members(row.id, 1, 1)
            except Exception as error:
                log.debug("Group member count read failed; reporting unknown: %s", type(error).__name__)
                return None
            return members.total

        async with asyncio.TaskGroup() as group:
            tasks = [
                group.create_task(_count(row)) if row.member_count is None else None for row in page_rows_list
            ]
        for index, (row, task) in enumerate(zip(page_rows_list, tasks, strict=True)):
            if task is not None and task.result() is not None:
                page_rows_list[index] = row.model_copy(update={"member_count": task.result()})
        next_start = start + num if start + num - 1 < total else -1
        return GroupsPage(
            groups=page_rows_list,
            **self._paging(start, total, next_start),
        )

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
