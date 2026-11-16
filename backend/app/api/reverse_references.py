"""The signed-in operator's private item-ID reverse-reference index and its lookup.

Status is a storage-only read: no Portal request and no session activity. Start, batch, rebuild
and delete are explicit CSRF/origin-protected changes; the browser never supplies identity,
cursor or counts. Rebuild and delete name the run and revision they read and must confirm.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.auth import get_auth
from app.api.dependencies import SignedInServices
from app.api.operations import Changer, Reader, ReferencesOps, request_body
from app.auth.errors import invalid_input
from app.auth.store import SessionLease
from app.content.models import ItemId
from app.dependencies.reverse_models import (
    LOOKUP_PAGE,
    LOOKUP_START_MAX,
    BatchRequest,
    DestructiveRequest,
    RefreshRequest,
    ReverseBatchResult,
    ReverseIndexStatus,
    ReverseReferenceReport,
    ReverseRefreshResult,
    StartRequest,
)
from app.dependencies.reverse_store import ReverseIndexOwner
from app.dependencies.reverse_url_models import UrlLookupRequest, UrlReferenceReport
from app.operations.catalog import Operation
from app.operations.runtime import Operations

router = APIRouter(prefix="/api/references", tags=["references"])
INPUT_ERROR = "Use your current index revision, explicit confirmation and a valid page position."


def owner(operations: Operations, lease: SessionLease) -> ReverseIndexOwner:
    return operations.references.owner(operations.actor(lease), lease.confirm)


def status_of(run) -> ReverseIndexStatus:
    return ReverseIndexStatus(run=run.public if run else None, checked_at=datetime.now(UTC))


@router.get("/index", response_model=ReverseIndexStatus)
async def status(lease: Reader, operations: ReferencesOps) -> ReverseIndexStatus:
    run = await owner(operations, lease).status()
    lease.confirm()
    return status_of(run)


@router.post("/index/start", response_model=ReverseIndexStatus, status_code=201)
async def start(request: Request, lease: Changer, operations: ReferencesOps) -> ReverseIndexStatus:
    await request_body(request, StartRequest)
    run = await owner(operations, lease).start()
    lease.confirm()
    return status_of(run)


@router.post("/index/batch", response_model=ReverseBatchResult, name=Operation.REFERENCE_INDEX_BATCH)
async def batch(request: Request, lease: Changer, services: SignedInServices) -> ReverseBatchResult:
    body = await request_body(request, BatchRequest)
    if services.reverse_index is None:
        raise RuntimeError("Signed-in reverse-reference indexing is required.")
    result = await services.reverse_index.advance(body.run_id, body.revision)
    lease.confirm()
    return result


@router.post("/index/rebuild", response_model=ReverseIndexStatus)
async def rebuild(request: Request, lease: Changer, operations: ReferencesOps) -> ReverseIndexStatus:
    body = await request_body(request, DestructiveRequest)
    run = await owner(operations, lease).rebuild(body.run_id, body.revision)
    lease.confirm()
    return status_of(run)


@router.post("/index/refresh", response_model=ReverseRefreshResult, name=Operation.REFERENCE_REFRESH)
async def refresh(request: Request, lease: Changer, services: SignedInServices) -> ReverseRefreshResult:
    body = await request_body(request, RefreshRequest)
    if services.reverse_refresh is None:
        raise RuntimeError("Signed-in reverse-reference refresh is required.")
    result = await services.reverse_refresh.refresh(body.run_id, body.revision, body.source_id.lower())
    lease.confirm()
    return result


@router.post("/index/delete", response_model=ReverseIndexStatus)
async def delete(request: Request, lease: Changer, operations: ReferencesOps) -> ReverseIndexStatus:
    body = await request_body(request, DestructiveRequest)
    await owner(operations, lease).delete(body.run_id, body.revision)
    lease.confirm()
    return status_of(None)


def url_reader(request: Request) -> SessionLease:
    """Protect a body-bearing read without recording session activity."""
    browser = request.app.state.browser
    browser.check_mutation(request)
    auth = get_auth(request)
    record = auth.verify(browser.session_id(request), request.headers.get("x-csrf-token"))
    return auth.operator_of(record, activity=False)


UrlReader = Annotated[SessionLease, Depends(url_reader)]


@router.post("/url-lookup", response_model=UrlReferenceReport, name=Operation.REFERENCE_URL_LOOKUP)
async def url_lookup(request: Request, lease: UrlReader, services: SignedInServices) -> UrlReferenceReport:
    if request.query_params:
        raise invalid_input(INPUT_ERROR)
    body = await request_body(request, UrlLookupRequest)
    if services.reverse_url_lookup is None:
        raise RuntimeError("Signed-in URL reference checking is required.")
    result = await services.reverse_url_lookup.lookup(body)
    lease.confirm()
    return result


@router.get("/{item_id}", response_model=ReverseReferenceReport, name=Operation.REFERENCE_LOOKUP)
async def lookup(
    item_id: ItemId,
    request: Request,
    services: SignedInServices,
    start: Annotated[int, Query(ge=0, le=LOOKUP_START_MAX)] = 0,
) -> ReverseReferenceReport:
    if set(request.query_params) - {"start"} or len(request.query_params.getlist("start")) > 1:
        raise invalid_input(INPUT_ERROR)
    if start % LOOKUP_PAGE:
        raise invalid_input(INPUT_ERROR)
    if services.reverse_lookup is None:
        raise RuntimeError("Signed-in reverse-reference lookup is required.")
    return await services.reverse_lookup.lookup(item_id.lower(), start)
