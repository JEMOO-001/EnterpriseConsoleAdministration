from ipaddress import ip_address
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.core import app_settings_file as store
from app.core.config import Settings

router = APIRouter(prefix="/api/setup", tags=["setup"])
NO_STORE = {"Cache-Control": "no-store"}


class SetupStatus(BaseModel):
    configured: bool
    portal_url: str
    source: str
    restart_needed: bool = False


class SetupRequest(BaseModel):
    portal_url: str


def _status(request: Request, restart_needed: bool = False) -> SetupStatus:
    running = request.app.state.usage_association_settings.portal_url
    saved = store.read_app_settings().get("portal_url")
    configured = saved is not None
    return SetupStatus(
        configured=configured,
        portal_url=running,
        source="app-store" if configured and saved == running else ("environment" if configured else "default"),
        restart_needed=restart_needed or (configured and saved != running),
    )


@router.get("/status", response_model=SetupStatus)
async def status(request: Request) -> SetupStatus:
    request.app.state.browser.check_status_read(request)
    return _status(request)


@router.put("", response_model=SetupStatus)
async def save(request: Request, body: SetupRequest) -> SetupStatus:
    """Save the Portal URL. Allowed only from this machine (nobody can redirect sign-in remotely)."""
    request.app.state.browser.check_mutation(request)
    host = request.client.host if request.client else ""
    try:
        local = ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if not local:
        from fastapi import HTTPException

        raise HTTPException(403, "Setup can only be changed from the machine running the Console.")
    cleaned = Settings.validate_portal_url(body.portal_url.strip())
    if not urlsplit(cleaned).hostname:
        from fastapi import HTTPException

        raise HTTPException(422, "Enter a full https address.")
    store.write_app_settings({"portal_url": cleaned})
    return _status(request, restart_needed=True)
