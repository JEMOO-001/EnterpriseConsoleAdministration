from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request

from app.access.service import AccessService
from app.api.dependencies import SessionServices, SignedInServices
from app.auth.errors import invalid_input
from app.content.models import (
    AccessReport,
    ContentPage,
    DependencyReport,
    GroupSharingImpactReport,
    ItemDetail,
    ItemId,
    ItemSharingReport,
)
from app.content.service import ContentService
from app.dependencies.service import DependencyService
from app.operations.catalog import Operation

router = APIRouter(prefix="/api", tags=["content"])


def get_content(request: Request, session: SessionServices) -> ContentService:
    return session.content if session else request.app.state.content_service


def get_dependencies(request: Request, session: SessionServices) -> DependencyService:
    return session.dependencies if session else request.app.state.dependency_service


def get_access(request: Request, session: SessionServices) -> AccessService:
    return session.access if session else request.app.state.access_service


@router.get("/content", response_model=ContentPage, name=Operation.CONTENT_SEARCH)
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


@router.get("/content/{item_id}", response_model=ItemDetail, name=Operation.CONTENT_DETAIL)
async def detail(item_id: ItemId, service: Annotated[ContentService, Depends(get_content)]) -> ItemDetail:
    return await service.detail(item_id.lower())


@router.get("/content/{item_id}/sharing", response_model=ItemSharingReport, name=Operation.CONTENT_SHARING)
async def item_sharing(item_id: ItemId, request: Request, services: SignedInServices) -> ItemSharingReport:
    if request.query_params:
        raise invalid_input("Choose a valid item without extra sharing parameters.")
    if services.item_sharing is None:
        raise RuntimeError("Signed-in item sharing evidence is required.")
    return await services.item_sharing.read(item_id.lower())


@router.get(
    "/content/{item_id}/sharing-impact",
    response_model=GroupSharingImpactReport,
    name=Operation.GROUP_SHARING_IMPACT,
)
async def group_sharing_impact(
    item_id: ItemId,
    request: Request,
    services: SignedInServices,
    group_id: Annotated[str, Query(min_length=32, max_length=32)],
    username: Annotated[str, Query(min_length=1, max_length=128)],
) -> GroupSharingImpactReport:
    pairs = list(request.query_params.multi_items())
    if len(pairs) != 2 or {key for key, _ in pairs} != {"group_id", "username"}:
        raise invalid_input("Choose one item, group, and username without extra parameters.")
    service = services.group_sharing_impact
    if service is None:
        raise RuntimeError("Signed-in group-sharing impact evidence is required.")
    return await service.inspect(item_id.lower(), group_id, username)


@router.get("/dependencies/{item_id}", response_model=DependencyReport, name=Operation.DEPENDENCIES_INSPECT)
async def dependencies(
    item_id: ItemId,
    service: Annotated[DependencyService, Depends(get_dependencies)],
    depth: Annotated[int, Query(ge=1, le=3)] = 3,
) -> DependencyReport:
    return await service.inspect(item_id.lower(), depth)


@router.get("/access/{item_id}", response_model=AccessReport, name=Operation.ACCESS_INVESTIGATE)
async def access(
    item_id: ItemId,
    service: Annotated[AccessService, Depends(get_access)],
    username: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
) -> AccessReport:
    return await service.investigate(item_id.lower(), username)
