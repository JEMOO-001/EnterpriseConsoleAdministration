from typing import get_args
from urllib.parse import quote

from app.clients.sharing import SharingClient
from app.directory.models import GroupSort, SortOrder, UserSort


def _sort_params(sort: str, order: SortOrder, fields: tuple[str, ...]) -> dict[str, str]:
    if sort not in fields or order not in get_args(SortOrder):
        raise ValueError("Choose a supported directory sort field and order.")
    return {"sortField": sort, "sortOrder": order}


class DirectoryClient:
    """Documented read-only Community and Portal directory operations (ArcGIS Enterprise 11.4).

    Every request goes through the shared Sharing boundary: its identity, TLS, size limit,
    request gate, error parsing, and session-token handling.
    """

    def __init__(self, sharing: SharingClient):
        self._sharing = sharing

    @property
    def scope(self) -> str:
        return self._sharing.scope

    async def search_users(
        self, query: str, start: int, num: int, sort: UserSort = "username", order: SortOrder = "asc"
    ) -> dict:
        return await self._sharing.read(
            "community/users",
            {"q": query, "start": start, "num": num, **_sort_params(sort, order, get_args(UserSort))},
        )

    async def org_users(self, start: int, num: int) -> dict:
        return await self._sharing.read("portals/self/users", {"start": start, "num": num})

    async def user(self, username: str) -> dict:
        # The whole username is one path segment: "/", "\\", "@", and Unicode are percent-encoded.
        return await self._sharing.read(f"community/users/{quote(username, safe='')}")

    async def search_groups(
        self, query: str, start: int, num: int, sort: GroupSort = "title", order: SortOrder = "asc"
    ) -> dict:
        return await self._sharing.read(
            "community/groups",
            {"q": query, "start": start, "num": num, **_sort_params(sort, order, get_args(GroupSort))},
        )

    async def group(self, group_id: str) -> dict:
        return await self._sharing.read(f"community/groups/{group_id}")

    async def group_members(self, group_id: str, start: int, num: int) -> dict:
        # userList, not the /users operation deprecated at 10.7.1.
        return await self._sharing.read(
            f"community/groups/{group_id}/userList",
            {"start": start, "num": num, "sortField": "username", "sortOrder": "asc"},
        )

    async def roles(self, start: int, num: int) -> dict:
        return await self._sharing.read(
            "portals/self/roles", {"start": start, "num": num, "returnPrivileges": "true"}
        )

    async def role_privileges(self, role_id: str) -> dict:
        # Works for built-in roles (org_publisher, ...) that the roles list does not return.
        return await self._sharing.read(f"portals/self/roles/{quote(role_id, safe='')}/privileges")

    async def user_content(self, username: str, folder: str | None, start: int, num: int) -> dict:
        path = f"content/users/{quote(username, safe='')}" + (f"/{quote(folder, safe='')}" if folder else "")
        return await self._sharing.read(path, {"start": start, "num": num})

    async def groups_owned_by(self, username: str, start: int, num: int) -> dict:
        query = 'owner:"' + username.replace("\\", "\\\\").replace('"', '\\"') + '"'
        return await self._sharing.read("community/groups", {"q": query, "start": start, "num": num})

    async def organization(self) -> dict:
        return await self._sharing.read("portals/self")
