from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import SignedInServices
from app.auth.errors import invalid_input
from app.directory.models import (
    GroupDetail,
    GroupId,
    GroupMembersPage,
    GroupSort,
    GroupsPage,
    IdentityProvidersPage,
    OrganizationSummary,
    RolesPage,
    SortOrder,
    UserDetail,
    UserSort,
    UsersPage,
)
from app.directory.query import normalize_username
from app.directory.service import DirectoryService
from app.operations.catalog import Operation

router = APIRouter(prefix="/api", tags=["directory"])


def get_directory(session: SignedInServices) -> DirectoryService:
    return session.directory


def requested_username(username: Annotated[str, Query()]) -> str:
    """Validated after sign-in; the rejected value is never echoed back."""
    try:
        return normalize_username(username)
    except ValueError:
        raise invalid_input("Enter a valid Portal username.") from None


# Sign-in is resolved first, so anonymous requests are refused before any input is examined.
Directory = Annotated[DirectoryService, Depends(get_directory)]
Username = Annotated[str, Depends(requested_username)]
SearchText = Annotated[str, Query(max_length=200)]
Start = Annotated[int, Query(ge=1, le=10000)]
Num = Annotated[int, Query(ge=1, le=50)]


def _single_sort_parameters(request: Request) -> None:
    if any(len(request.query_params.getlist(name)) > 1 for name in ("sort", "order")):
        raise invalid_input(INPUT_ERROR)


@router.get("/users", response_model=UsersPage, name=Operation.DIRECTORY_USERS)
async def users(
    request: Request,
    directory: Directory,
    q: SearchText = "",
    start: Start = 1,
    num: Num = 20,
    sort: Annotated[UserSort, Query()] = "username",
    order: Annotated[SortOrder, Query()] = "asc",
) -> UsersPage:
    _single_sort_parameters(request)
    return await directory.users(q, start, num, sort, order)


@router.get("/users/detail", response_model=UserDetail, name=Operation.DIRECTORY_USER)
async def user_detail(directory: Directory, username: Username) -> UserDetail:
    return await directory.user_detail(username)


@router.get("/groups", response_model=GroupsPage, name=Operation.DIRECTORY_GROUPS)
async def groups(
    request: Request,
    directory: Directory,
    q: SearchText = "",
    start: Start = 1,
    num: Num = 20,
    sort: Annotated[GroupSort, Query()] = "title",
    order: Annotated[SortOrder, Query()] = "asc",
    mine: Annotated[bool, Query()] = False,
) -> GroupsPage:
    _single_sort_parameters(request)
    return await directory.groups(q, start, num, sort, order, mine=mine)


@router.get("/groups/{group_id}", response_model=GroupDetail, name=Operation.DIRECTORY_GROUP)
async def group(group_id: GroupId, directory: Directory) -> GroupDetail:
    return await directory.group(group_id)


@router.get(
    "/groups/{group_id}/members", response_model=GroupMembersPage, name=Operation.DIRECTORY_GROUP_MEMBERS
)
async def group_members(
    group_id: GroupId, directory: Directory, start: Start = 1, num: Num = 20
) -> GroupMembersPage:
    return await directory.group_members(group_id, start, num)


@router.get("/roles", response_model=RolesPage, name=Operation.DIRECTORY_ROLES)
async def roles(directory: Directory, start: Start = 1, num: Num = 20) -> RolesPage:
    return await directory.roles(start, num)


@router.get("/organization", response_model=OrganizationSummary, name=Operation.DIRECTORY_ORGANIZATION)
async def organization(directory: Directory) -> OrganizationSummary:
    return await directory.organization()


@router.get(
    "/organization/identity-providers",
    response_model=IdentityProvidersPage,
    name=Operation.DIRECTORY_IDENTITY_PROVIDERS,
)
async def identity_providers(directory: Directory) -> IdentityProvidersPage:
    return await directory.identity_providers()


# Search text, usernames, and group IDs are never echoed, nor are validator messages.
INPUT_ERROR = "Check the search text, page position, sort selection, username, or group ID and try again."
