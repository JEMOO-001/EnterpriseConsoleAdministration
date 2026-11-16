"""Fixed local notice namespaces; no source collection or native action."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.alerts.models import ApplyRequest
from app.alerts.notices.notice_archive_models import (
    Family,
    NoticeArchiveAttempt,
    NoticeArchiveAttempts,
    NoticeArchiveCandidates,
    NoticeArchiveHistory,
    NoticeArchivePreview,
    NoticeArchiveRequest,
    NoticeArchiveResult,
    NoticeArchiveState,
    View,
)
from app.alerts.notices.notice_limits import ARCHIVE_LAST_START, ARCHIVE_REQUEST_LAST_START
from app.api.alerts import no_query
from app.api.operations import AlertsOps, Changer, Reader, record_id, request_body
from app.auth.errors import invalid_input

router = APIRouter(prefix="/api/alerts/notice-archives", tags=["notice-archives"])
INPUT_ERROR = "Choose owned saved notices, a current archive preview and explicit local confirmation."


def page_query(request, start, allowed):
    if (
        set(request.query_params) - allowed
        or any(len(request.query_params.getlist(key)) > 1 for key in allowed)
        or start % 20
    ):
        raise invalid_input(INPUT_ERROR)


@router.get("/{family}/state", response_model=NoticeArchiveState)
async def state(family: Family, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    return await operations.alerts.notice_archives.state(operations.actor(lease), family, lease.confirm)


@router.get("/{family}/candidates", response_model=NoticeArchiveCandidates)
async def candidates(
    family: Family,
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    view: View = "recent",
    start: Annotated[int, Query(ge=0, le=ARCHIVE_LAST_START)] = 0,
):
    page_query(request, start, {"view", "start"})
    return await operations.alerts.notice_archives.candidates(
        operations.actor(lease), family, view, start, lease.confirm
    )


@router.post("/{family}/preview", response_model=NoticeArchivePreview, status_code=201)
async def preview(family: Family, request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, NoticeArchiveRequest)
    return await operations.alerts.notice_archives.preview(
        operations.actor(lease), lease.session_reference(), family, body, lease.confirm
    )


@router.post("/{family}/apply", response_model=NoticeArchiveResult)
async def apply(family: Family, request: Request, lease: Changer, operations: AlertsOps):
    no_query(request)
    body = await request_body(request, ApplyRequest)
    return await operations.alerts.notice_archives.apply(
        operations.actor(lease), lease.session_reference(), family, body.preview_id, lease.confirm
    )


@router.get("/{family}/previews/{identifier}", response_model=NoticeArchivePreview)
async def receipt(family: Family, identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    return await operations.alerts.notice_archives.receipt(
        operations.actor(lease), lease.session_reference(), family, record_id(identifier), lease.confirm
    )


@router.get("/{family}/records/{identifier}", response_model=NoticeArchivePreview)
async def record(family: Family, identifier: str, request: Request, lease: Reader, operations: AlertsOps):
    no_query(request)
    return await operations.alerts.notice_archives.record(
        operations.actor(lease), family, record_id(identifier), lease.confirm
    )


@router.get("/{family}/records", response_model=NoticeArchiveHistory)
async def history(
    family: Family,
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=ARCHIVE_LAST_START)] = 0,
):
    page_query(request, start, {"start"})
    return await operations.alerts.notice_archives.history(
        operations.actor(lease), family, start, lease.confirm
    )


@router.get("/{family}/requests/{identifier}", response_model=NoticeArchiveAttempt)
async def recorded_request(
    family: Family, identifier: str, request: Request, lease: Reader, operations: AlertsOps
):
    no_query(request)
    return await operations.alerts.notice_archive_request_record(
        operations.actor(lease), family, record_id(identifier), lease.confirm
    )


@router.get("/{family}/requests", response_model=NoticeArchiveAttempts)
async def requests(
    family: Family,
    request: Request,
    lease: Reader,
    operations: AlertsOps,
    start: Annotated[int, Query(ge=0, le=ARCHIVE_REQUEST_LAST_START)] = 0,
):
    page_query(request, start, {"start"})
    return await operations.alerts.notice_archive_requests_page(
        operations.actor(lease), family, start, lease.confirm
    )
