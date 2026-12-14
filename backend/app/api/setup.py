"""First-run setup and Settings > Session/Connections, stored in the app's own settings file.

Reads need the normal status boundary. Every change is refused unless it comes from the machine
running the Console (nobody can redirect sign-in or add servers remotely). Nothing here stores a
password or token; targets are plain HTTPS bases checked by the same rules as .env targets.
"""

from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError

from app.core import app_settings_file as store
from app.core.config import Settings
from app.core.config_models import InventoryTarget, TargetRegistry

router = APIRouter(prefix="/api/setup", tags=["setup"])

SESSION_PRESETS = {"short": (15, 1), "workday": (60, 8), "browser": (720, 12)}


class SessionLength(BaseModel):
    idle_minutes: int
    max_hours: int
    preset: str
    source: Literal["app-store", "environment", "default"]


class TargetView(BaseModel):
    key: str
    kind: Literal["server", "gateway"]
    label: str
    public_url: str
    admin_url: str | None = None


class SetupStatus(BaseModel):
    configured: bool
    portal_url: str
    # The address saved here, which can differ from portal_url until the Console restarts.
    saved_portal_url: str | None = None
    source: str
    restart_needed: bool = False
    session: SessionLength
    targets: list[TargetView]
    saved_targets: list[TargetView]
    # Settings named in the environment or .env: they win over values saved here.
    environment_overrides: list[str]


class SetupRequest(BaseModel):
    portal_url: str


class SessionRequest(BaseModel):
    preset: Literal["short", "workday", "browser"]


class TargetsRequest(BaseModel):
    targets: list[dict] = Field(max_length=store.MAX_STORED_TARGETS)


def _settings(request: Request) -> Settings:
    return request.app.state.usage_association_settings


def _preset(idle: int, hours: int) -> str:
    return next((name for name, value in SESSION_PRESETS.items() if value == (idle, hours)), "custom")


def _session(request: Request, saved: dict) -> SessionLength:
    idle, hours = request.app.state.auth_service.session_length
    overridden = store.environment_sets("session_idle_minutes") or store.environment_sets("session_max_hours")
    source = (
        "environment"
        if overridden
        else "app-store"
        if "session_idle_minutes" in saved or "session_max_hours" in saved
        else "default"
    )
    return SessionLength(idle_minutes=idle, max_hours=hours, preset=_preset(idle, hours), source=source)


def _status(request: Request, restart_needed: bool = False) -> SetupStatus:
    settings = _settings(request)
    running = settings.portal_url
    saved_values = store.read_app_settings()
    saved = saved_values.get("portal_url")
    configured = saved is not None or store.environment_sets("portal_url")
    saved_targets = [TargetView(**target) for target in saved_values.get("inventory_targets", [])]
    running_targets = [TargetView(**target.model_dump()) for target in settings.inventory_targets]
    targets_pending = "inventory_targets" in saved_values and [
        target.model_dump() for target in saved_targets
    ] != [target.model_dump() for target in running_targets]
    return SetupStatus(
        configured=configured,
        portal_url=running,
        saved_portal_url=saved,
        source="app-store"
        if saved is not None and saved == running
        else ("environment" if configured else "default"),
        restart_needed=restart_needed
        or (saved is not None and saved != running)
        or (targets_pending and not store.environment_sets("inventory_targets")),
        session=_session(request, saved_values),
        targets=running_targets,
        saved_targets=saved_targets,
        environment_overrides=[
            key
            for key in ("portal_url", "inventory_targets", "session_idle_minutes", "session_max_hours")
            if store.environment_sets(key)
        ],
    )


def _is_loopback(host: str) -> bool:
    try:
        return ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return host == "localhost"


def _local_change(request: Request) -> None:
    """Only a browser on the Console machine itself may change setup.

    The Vite dev server forwards LAN browsers from 127.0.0.1, so the peer address alone is not
    enough: the browser's Origin must be a loopback address too.
    """
    request.app.state.browser.check_mutation(request)
    peer = request.client.host if request.client else ""
    origin_host = urlsplit(request.headers.get("origin") or "").hostname or ""
    if not (_is_loopback(peer) and _is_loopback(origin_host)):
        raise HTTPException(403, "Setup can only be changed from the machine running the Console.")


@router.get("/status", response_model=SetupStatus)
async def status(request: Request) -> SetupStatus:
    request.app.state.browser.check_status_read(request)
    return _status(request)


@router.put("", response_model=SetupStatus)
async def save(request: Request, body: SetupRequest) -> SetupStatus:
    """Save the Portal URL. Takes effect after a Console restart."""
    _local_change(request)
    cleaned = Settings.validate_portal_url(body.portal_url.strip())
    if not urlsplit(cleaned).hostname:
        raise HTTPException(422, "Enter a full https address.")
    store.write_app_settings({"portal_url": cleaned})
    return _status(request, restart_needed=True)


@router.put("/session", response_model=SetupStatus)
async def save_session(request: Request, body: SessionRequest) -> SetupStatus:
    """Save and apply the session length now: idle at once, maximum from the next sign-in."""
    _local_change(request)
    idle, hours = SESSION_PRESETS[body.preset]
    store.write_app_settings({"session_idle_minutes": idle, "session_max_hours": hours})
    if not (store.environment_sets("session_idle_minutes") or store.environment_sets("session_max_hours")):
        request.app.state.auth_service.configure_session(idle, hours)
    return _status(request)


def _validated_targets(values: list[dict]) -> list[dict]:
    try:
        targets = [InventoryTarget(**value) for value in values]
        TargetRegistry(targets)
    except (ValidationError, TypeError, ValueError):
        # Never echo the submitted values back; say what is expected instead.
        raise HTTPException(
            422,
            "Check each entry: a short id (lowercase letters, digits, - or _), a name, an https "
            "address with no ? or #, and for a server also its admin address (…:6443/arcgis/admin). "
            "Ids and server addresses must not repeat.",
        ) from None
    return [target.model_dump(exclude_none=True) for target in targets]


@router.put("/targets", response_model=SetupStatus)
async def save_targets(request: Request, body: TargetsRequest) -> SetupStatus:
    """Save the Server and gateway addresses the inventory reads. Takes effect after a restart."""
    _local_change(request)
    store.write_app_settings({"inventory_targets": _validated_targets(body.targets)})
    return _status(request)
