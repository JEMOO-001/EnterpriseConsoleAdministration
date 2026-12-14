"""Member administration API: options, preview, ownership check, apply. Apply is off until switched on."""

from ipaddress import ip_address
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app.api.operations import Changer, Reader
from app.auth.access import NOT_PERMITTED
from app.auth.errors import ConsoleAuthError
from app.auth.store import SessionLease
from app.clients.sharing import SharingError
from app.people import switch
from app.people.service import ApplyResult, Change, Ownership, PeopleAdmin, Preview

router = APIRouter(prefix="/api/people-admin", tags=["people"])
NO_STORE = {"Cache-Control": "no-store"}


class ApplyRequest(BaseModel):
    change: Change
    token: str
    confirmed: bool


class SwitchRequest(BaseModel):
    enabled: bool


def _viewing(lease: SessionLease) -> None:
    """Looking at people needs the Portal privilege to view members; Portal's own role is the ceiling."""
    if not lease.access.can_view_people():
        raise ConsoleAuthError(403, "NOT_PERMITTED", NOT_PERMITTED)


def _changing(lease: SessionLease, change: Change) -> None:
    if not lease.access.can_change_people(change.op):
        raise ConsoleAuthError(403, "NOT_PERMITTED", NOT_PERMITTED)


def _people(request: Request, lease: SessionLease) -> PeopleAdmin:
    return request.app.state.connections.people_admin(lease)


def _fail(error: SharingError) -> HTTPException:
    return HTTPException(error.status if 400 <= error.status < 600 else 502, error.message)


@router.get("/options")
async def options(request: Request, lease: Reader) -> dict:
    _viewing(lease)
    try:
        return await _people(request, lease).options()
    except SharingError as error:
        raise _fail(error) from None


@router.post("/preview", response_model=Preview)
async def preview(request: Request, lease: Changer, change: Change) -> Preview:
    _changing(lease, change)
    try:
        return await _people(request, lease).preview(change)
    except SharingError as error:
        raise _fail(error) from None


@router.get("/ownership", response_model=Ownership)
async def ownership(
    request: Request, lease: Reader, username: Annotated[str, Query(min_length=1, max_length=128)]
) -> Ownership:
    _viewing(lease)
    try:
        return await _people(request, lease).ownership(username)
    except SharingError as error:
        raise _fail(error) from None


@router.get("/member")
async def member(
    request: Request, lease: Reader, username: Annotated[str, Query(min_length=1, max_length=128)]
) -> dict:
    _viewing(lease)
    try:
        return await _people(request, lease).member(username)
    except SharingError as error:
        raise _fail(error) from None


@router.get("/group")
async def group(
    request: Request,
    lease: Reader,
    id: Annotated[str, Query(min_length=32, max_length=32, pattern="^[0-9a-fA-F]{32}$")],
) -> dict:
    _viewing(lease)
    try:
        service = _people(request, lease)
        return {
            "group": await service.group_state(id.lower()),
            "people": await service.group_people(id.lower()),
        }
    except SharingError as error:
        raise _fail(error) from None


@router.get("/role")
async def role(
    request: Request,
    lease: Reader,
    id: Annotated[str, Query(min_length=1, max_length=64)],
    members: bool = True,
) -> dict:
    _viewing(lease)
    try:
        return await _people(request, lease).role_detail(id, members)
    except SharingError as error:
        raise _fail(error) from None


@router.get("/privileges")
async def privileges(request: Request, lease: Reader) -> list[dict]:
    _viewing(lease)
    try:
        return await _people(request, lease).privilege_catalog()
    except SharingError as error:
        raise _fail(error) from None


@router.post("/apply", response_model=ApplyResult)
async def apply(request: Request, lease: Changer, body: ApplyRequest) -> ApplyResult:
    _changing(lease, body.change)
    try:
        return await _people(request, lease).apply(body.change, body.token, body.confirmed)
    except SharingError as error:
        raise _fail(error) from None


@router.put("/switch")
async def set_switch(request: Request, body: SwitchRequest) -> dict:
    """Only from the machine running the Console, like the Portal address."""
    request.app.state.browser.check_mutation(request)
    host = request.client.host if request.client else ""
    try:
        local = ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if not local:
        raise HTTPException(403, "This switch can only be changed from the machine running the Console.")
    was = switch.enabled()
    switch.set_enabled(body.enabled)
    now = switch.enabled()
    log = getattr(request.app.state, "audit_log", None)
    if log is not None and now != was:
        await log.record(
            portal="",
            actor="this machine",
            area="settings",
            action="people_writes_on" if now else "people_writes_off",
            target="Changes to people",
            outcome="done",
            detail="Switched on from the machine running the Console." if now else "Switched off.",
        )
    return {"writes_enabled": now}


@router.get("/switch")
async def get_switch(request: Request) -> dict:
    request.app.state.browser.check_status_read(request)
    return {"writes_enabled": switch.enabled()}
