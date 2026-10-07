from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.dependencies import SignedInServices
from app.auth.errors import invalid_input
from app.directory.models import (
    GroupDetail,
    GroupId,
    GroupMembersPage,
    GroupsPage,
    RolesPage,
    UserDetail,
    UsersPage,
)
from app.directory.query import normalize_username
from app.directory.service import DirectoryService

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


@router.get("/users", response_model=UsersPage)
async def users(directory: Directory, q: SearchText = "", start: Start = 1, num: Num = 20) -> UsersPage:
    return await directory.users(q, start, num)


@router.get("/users/detail", response_model=UserDetail)
async def user_detail(directory: Directory, username: Username) -> UserDetail:
    return await directory.user_detail(username)


@router.get("/groups", response_model=GroupsPage)
async def groups(directory: Directory, q: SearchText = "", start: Start = 1, num: Num = 20) -> GroupsPage:
    return await directory.groups(q, start, num)


@router.get("/groups/{group_id}", response_model=GroupDetail)
async def group(group_id: GroupId, directory: Directory) -> GroupDetail:
    return await directory.group(group_id)


@router.get("/groups/{group_id}/members", response_model=GroupMembersPage)
async def group_members(
    group_id: GroupId, directory: Directory, start: Start = 1, num: Num = 20
) -> GroupMembersPage:
    return await directory.group_members(group_id, start, num)


@router.get("/roles", response_model=RolesPage)
async def roles(directory: Directory, start: Start = 1, num: Num = 20) -> RolesPage:
    return await directory.roles(start, num)


def register_directory_errors(app: FastAPI) -> None:
    """Directory input errors use the safe {detail, code} shape; other routes keep FastAPI's default."""
    directory_paths = frozenset(route.path for route in router.routes)

    @app.exception_handler(RequestValidationError)
    async def directory_input_error(request: Request, exc: RequestValidationError):
        if getattr(request.scope.get("route"), "path", None) not in directory_paths:
            return await request_validation_exception_handler(request, exc)
        # Search text, usernames, and group IDs are never echoed, nor are validator messages.
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Check the search text, page position, username, or group ID and try again.",
                "code": "INVALID_INPUT",
            },
        )
