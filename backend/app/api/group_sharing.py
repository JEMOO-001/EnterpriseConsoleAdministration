"""Explicit saved sharing previews, one-shot apply and supported recovery; no replay."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.operations import Changer, Reader, SharingOps, record_id, request_body
from app.auth.errors import invalid_input
from app.clients.sharing import PortalAuthenticationError
from app.content.models import DependencySharingPlan
from app.content.sharing_approval_models import (
    SharingApprovalRequest,
    SharingApprovalsPage,
    SharingApprovalView,
)
from app.content.sharing_preview_models import (
    SharingApplyRequest,
    SharingApplyView,
    SharingPreviewRequest,
    SharingRequestsPage,
    SharingRequestView,
)
from app.operations.catalog import Operation

router = APIRouter(prefix="/api/group-sharing", tags=["content"])
INPUT_ERROR = "Choose one valid item, group, username, or explicit saved-record page."


def _no_query(request: Request) -> None:
    if request.query_params:
        raise invalid_input(INPUT_ERROR)


@router.get("/dependencies", response_model=DependencySharingPlan, name=Operation.GROUP_SHARING_DEPENDENCIES)
async def dependencies_plan(
    request: Request,
    lease: Reader,
    item_id: Annotated[str, Query(min_length=32, max_length=32)],
    group_id: Annotated[str, Query(min_length=32, max_length=32)],
    username: Annotated[str, Query(min_length=1, max_length=128)],
) -> DependencySharingPlan:
    pairs = list(request.query_params.multi_items())
    if len(pairs) != 3 or {key for key, _ in pairs} != {"item_id", "group_id", "username"}:
        raise invalid_input(INPUT_ERROR)
    service = request.app.state.group_sharing_previews.plan_for_session(lease)
    result = await service.plan(item_id.lower(), group_id, username)
    lease.confirm()
    return result


@router.post("/approvals", response_model=SharingApprovalView, status_code=201)
async def record_approval(request: Request, lease: Changer, operations: SharingOps) -> SharingApprovalView:
    """Record one exact in-Console approval for the signed-in operator.

    The approval is the in-Console equivalent of one .env grant line: it lets
    the grant check pass for that exact (portal, username, item, group,
    operation) tuple. It never authorizes a change by itself — a preview still
    needs verified evidence, ownership, and no fence. Use the pair (share and
    unshare) for a change: a preview has always required both legs.
    """
    async with operations.traces.record_request(
        operations.actor(lease), Operation.GROUP_SHARING_APPROVAL, confirm=lease.confirm
    ) as recorder:
        request.state.console_trace_id = recorder.trace_id
        _no_query(request)
        body = await request_body(request, SharingApprovalRequest)
        service = request.app.state.group_sharing_previews.approvals_for_session(lease)
        result = await service.record(body)
    lease.confirm()
    return result


@router.get("/approvals", response_model=SharingApprovalsPage)
async def list_approvals(request: Request, lease: Reader) -> SharingApprovalsPage:
    _no_query(request)
    result = await request.app.state.group_sharing_previews.approvals_for_session(lease).list()
    lease.confirm()
    return result


@router.post("/approvals/{identifier}/revoke", response_model=SharingApprovalView, status_code=200)
async def revoke_approval(
    request: Request, identifier: str, lease: Changer, operations: SharingOps
) -> SharingApprovalView:
    """Revoke one approval: further previews/applies for its tuple are refused at once.

    Revoking never touches Portal sharing state; it only removes the Console's
    permission for that exact change until it is approved again.
    """
    async with operations.traces.record_request(
        operations.actor(lease), Operation.GROUP_SHARING_APPROVAL_REVOKE, confirm=lease.confirm
    ) as recorder:
        request.state.console_trace_id = recorder.trace_id
        _no_query(request)
        if await request.body():
            raise invalid_input(INPUT_ERROR)
        service = request.app.state.group_sharing_previews.approvals_for_session(lease)
        result = await service.revoke(record_id(identifier))
    lease.confirm()
    return result


@router.post("/previews", response_model=SharingRequestView, status_code=201)
async def preview(request: Request, lease: Changer, operations: SharingOps) -> SharingRequestView:
    async with operations.traces.record_request(
        operations.actor(lease), Operation.GROUP_SHARING_PREVIEW, confirm=lease.confirm
    ) as recorder:
        request.state.console_trace_id = recorder.trace_id
        _no_query(request)
        body = await request_body(request, SharingPreviewRequest)
        # Per-session preview budget (apply is never limited). The key is the
        # backend-only session digest, never a client-supplied value.
        request.app.state.preview_limiter.reserve(lease.session_reference())
        service = request.app.state.group_sharing_previews.for_session(lease, recorder)
        pending = await service.preview(body)
    # The trace itself can wait on storage; do not return stale policy/source/session evidence.
    pending.confirm_current()
    return pending.view


@router.post("/requests/{identifier}/apply", response_model=SharingApplyView, status_code=200)
async def apply(
    request: Request, identifier: str, lease: Changer, operations: SharingOps
) -> SharingApplyView:
    result: SharingApplyView | None = None
    try:
        async with operations.traces.record_request(
            operations.actor(lease), Operation.GROUP_SHARING_APPLY, confirm=lease.confirm
        ) as recorder:
            request.state.console_trace_id = recorder.trace_id
            _no_query(request)
            body = await request_body(request, SharingApplyRequest)
            service = request.app.state.group_sharing_previews.actions_for_session(lease, recorder)
            result = await service.apply(record_id(identifier), confirmed=body.confirmed)
    except PortalAuthenticationError:
        # The trace finish re-confirms the lease; a session that ended after the
        # native POST must not lose the recorded receipt. Only recover when the
        # dispatch itself returned a result; otherwise the 401 stands.
        if result is None:
            raise
    try:
        lease.confirm()
    except PortalAuthenticationError:
        # The receipt is already recorded by the dispatch; a session that ended
        # mid-apply must not turn the completed apply into a 401 with no receipt.
        pass
    assert result is not None
    return result


@router.post("/requests/{identifier}/recovery", response_model=SharingRequestView, status_code=201)
async def recovery(
    request: Request, identifier: str, lease: Changer, operations: SharingOps
) -> SharingRequestView:
    async with operations.traces.record_request(
        operations.actor(lease), Operation.GROUP_SHARING_RECOVERY, confirm=lease.confirm
    ) as recorder:
        request.state.console_trace_id = recorder.trace_id
        _no_query(request)
        if await request.body():
            raise invalid_input(INPUT_ERROR)
        service = request.app.state.group_sharing_previews.actions_for_session(lease, recorder)
        return await service.recovery_preview(record_id(identifier))


@router.get("/requests", response_model=SharingRequestsPage)
async def history(
    request: Request,
    lease: Reader,
    start: Annotated[int, Query(ge=0, le=180)] = 0,
) -> SharingRequestsPage:
    pairs = list(request.query_params.multi_items())
    if len(pairs) > 1 or any(key != "start" for key, _ in pairs):
        raise invalid_input(INPUT_ERROR)
    result = await request.app.state.group_sharing_previews.for_session(lease).history(start)
    lease.confirm()
    return result


@router.get("/requests/{identifier}", response_model=SharingRequestView)
async def status(identifier: str, request: Request, lease: Reader) -> SharingRequestView:
    _no_query(request)
    result = await request.app.state.group_sharing_previews.for_session(lease).status(record_id(identifier))
    lease.confirm()
    return result
