from typing import Annotated

from fastapi import Depends, Request

from app.api.auth import get_auth
from app.auth.connections import ReadServices
from app.auth.errors import ConsoleAuthError
from app.health.service import HealthService


def get_health_service(request: Request) -> HealthService:
    return request.app.state.health_service


def session_services(request: Request) -> ReadServices | None:
    """None means anonymous: no cookie, or a pre-auth context. Ended sessions raise 401."""
    browser = request.app.state.browser
    browser.check_read(request)
    session_id = browser.session_id(request)
    if session_id is None:
        return None
    lease = get_auth(request).resolve_read(session_id)
    return request.app.state.connections.for_session(lease) if lease else None


SessionServices = Annotated[ReadServices | None, Depends(session_services)]


def signed_in_services(session: SessionServices) -> ReadServices:
    """Views that need a Portal identity. Anonymous is refused, not reported as an ended session."""
    if session is None:
        raise ConsoleAuthError(403, "SIGN_IN_REQUIRED", "Sign in with a Portal account to use this view.")
    return session


SignedInServices = Annotated[ReadServices, Depends(signed_in_services)]
