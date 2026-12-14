"""Console roles: see your own, and (from the Console machine only) set everyone's."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.operations import Reader
from app.api.setup import _local_change
from app.auth import roles

router = APIRouter(prefix="/api/console-roles", tags=["roles"])


class Listed(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    role: roles.Role


class RolesView(BaseModel):
    mine: roles.Role
    default: roles.Role
    users: list[Listed]


class RolesRequest(BaseModel):
    default: roles.Role
    users: list[Listed] = Field(max_length=roles.MAX_LISTED)


def _view(username: str) -> RolesView:
    default, users = roles.read()
    return RolesView(
        mine=roles.role_of(username),
        default=default,  # type: ignore[arg-type]
        users=[Listed(username=name, role=role) for name, role in sorted(users.items())],  # type: ignore[arg-type]
    )


@router.get("", response_model=RolesView)
async def read(request: Request, lease: Reader) -> RolesView:
    return _view(lease.username)


@router.put("", response_model=RolesView)
async def save(request: Request, lease: Reader, body: RolesRequest) -> RolesView:
    """Only a browser on the Console machine itself can change who may make changes."""
    _local_change(request)
    names = [entry.username.strip() for entry in body.users]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise HTTPException(422, "Each person can be listed once, with a Portal username.")
    before = roles.read()
    roles.write(body.default, {name: entry.role for name, entry in zip(names, body.users, strict=True)})
    log = getattr(request.app.state, "audit_log", None)
    if log is not None and roles.read() != before:
        await log.record(
            portal="",
            actor=lease.username,
            area="settings",
            action="console_roles",
            target="Who may make changes",
            outcome="done",
            detail=f"New people are {body.default}s; {len(names)} listed.",
        )
    return _view(lease.username)
