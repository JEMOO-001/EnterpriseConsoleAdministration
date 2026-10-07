from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.auth.browser import BrowserBoundary
from app.auth.errors import ConsoleAuthError
from app.auth.models import LoginCredentials, SessionStatus
from app.auth.service import AuthService
from app.clients.sharing import PortalAuthenticationError

router = APIRouter(prefix="/api/auth", tags=["auth"])


def get_browser(request: Request) -> BrowserBoundary:
    return request.app.state.browser


def get_auth(request: Request) -> AuthService:
    service = getattr(request.app.state, "auth_service", None)
    if service is None:
        raise ConsoleAuthError(503, "AUTH_UNAVAILABLE", "Console sign-in is not configured for this backend.")
    return service


Browser = Annotated[BrowserBoundary, Depends(get_browser)]
Auth = Annotated[AuthService, Depends(get_auth)]


@router.get("/session", response_model=SessionStatus)
async def session(request: Request, response: Response, browser: Browser, auth: Auth) -> SessionStatus:
    browser.check_status_read(request)
    status, session_id = auth.status(browser.session_id(request))
    if session_id:
        browser.set_cookie(response, session_id)
    return status


@router.post("/login", response_model=SessionStatus)
async def login(request: Request, response: Response, browser: Browser, auth: Auth) -> SessionStatus:
    browser.check_mutation(request)
    record = auth.verify(browser.session_id(request), request.headers.get("x-csrf-token"))
    credentials = LoginCredentials.parse(await browser.read_json(request))
    status, session_id = await auth.login(record, browser.client_key(request), credentials)
    browser.set_cookie(response, session_id)
    return status


@router.post("/logout", response_model=SessionStatus)
@router.post("/anonymous", response_model=SessionStatus)
async def reset(request: Request, response: Response, browser: Browser, auth: Auth) -> SessionStatus:
    browser.check_mutation(request)
    status, session_id = auth.reset(
        auth.verify(browser.session_id(request), request.headers.get("x-csrf-token"))
    )
    browser.set_cookie(response, session_id)
    return status


def register_auth_errors(app: FastAPI) -> None:
    @app.exception_handler(ConsoleAuthError)
    async def console_auth_error(request: Request, exc: ConsoleAuthError):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return JSONResponse(
            status_code=exc.status, content={"detail": exc.message, "code": exc.code}, headers=headers
        )

    @app.exception_handler(PortalAuthenticationError)
    async def session_ended(request: Request, exc: PortalAuthenticationError):
        return JSONResponse(status_code=401, content={"detail": exc.message, "code": exc.code})
