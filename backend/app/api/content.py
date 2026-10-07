from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request

from app.access.service import AccessService
from app.api.auth import get_auth
from app.auth.connections import ReadServices
from app.content.models import AccessReport, ContentPage, DependencyReport, ItemDetail, ItemId
from app.content.service import ContentService
from app.dependencies.service import DependencyService

router = APIRouter(prefix="/api", tags=["content"])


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


def get_content(request: Request, session: SessionServices) -> ContentService:
    return session.content if session else request.app.state.content_service


def get_dependencies(request: Request, session: SessionServices) -> DependencyService:
    return session.dependencies if session else request.app.state.dependency_service


def get_access(request: Request, session: SessionServices) -> AccessService:
    return session.access if session else request.app.state.access_service


@router.get("/content", response_model=ContentPage)
async def search(
    service: Annotated[ContentService, Depends(get_content)],
    q: Annotated[str, Query(max_length=200)] = "",
    owner: Annotated[str, Query(max_length=128)] = "",
    item_type: Annotated[str, Query(max_length=100)] = "",
    sharing: Literal["", "public", "org", "private", "shared"] = "",
    start: Annotated[int, Query(ge=1, le=10000)] = 1,
    num: Annotated[int, Query(ge=1, le=50)] = 20,
) -> ContentPage:
    return await service.search(q, start, num, owner, item_type, sharing)


@router.get("/content/{item_id}", response_model=ItemDetail)
async def detail(item_id: ItemId, service: Annotated[ContentService, Depends(get_content)]) -> ItemDetail:
    return await service.detail(item_id.lower())


@router.get("/dependencies/{item_id}", response_model=DependencyReport)
async def dependencies(
    item_id: ItemId,
    service: Annotated[DependencyService, Depends(get_dependencies)],
    depth: Annotated[int, Query(ge=1, le=3)] = 3,
) -> DependencyReport:
    return await service.inspect(item_id.lower(), depth)


@router.get("/access/{item_id}", response_model=AccessReport)
async def access(
    item_id: ItemId,
    service: Annotated[AccessService, Depends(get_access)],
    username: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
) -> AccessReport:
    return await service.investigate(item_id.lower(), username)
