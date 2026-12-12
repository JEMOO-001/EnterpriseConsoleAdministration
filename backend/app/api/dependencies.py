from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request

from app.api.auth import get_auth
from app.auth.connections import ReadServices
from app.auth.errors import sign_in_required
from app.health.service import HealthService
from app.operations.catalog import READ_OPERATIONS, REFERENCE_OPERATIONS, Operation
from app.operations.protocols import ReadOperations
from app.operations.runtime import Operations
from app.performance.probe_models import PROBE_OPERATIONS, PerformanceProbeResult

# Only display reads may share overlapping responses. Sharing previews,
# validations and writes keep their own current, independently traced reads.
SHARED_ITEM_READ_OPERATIONS = frozenset(
    (
        Operation.CONTENT_DETAIL,
        Operation.DEPENDENCIES_INSPECT,
        Operation.ACCESS_INVESTIGATE,
        Operation.ACCESS_USER_TRACE,
    )
)


def get_health_service(request: Request) -> HealthService:
    return request.app.state.health_service


def get_operations(request: Request) -> Operations:
    return request.app.state.operations


async def session_services(request: Request) -> AsyncIterator[ReadServices | None]:
    """None means anonymous: no cookie, or a pre-auth context. Ended sessions raise 401.

    A signed-in read is recorded as a trace named by its route, with one step per Portal request.
    The trace is finished before the response is sent (function scope), so a result is returned
    only once it has been recorded.
    """
    browser = request.app.state.browser
    browser.check_read(request)
    session_id = browser.session_id(request)
    operation = getattr(request.scope.get("route"), "name", None)
    # URL checking is an explicitly CSRF-protected read, not idle-timeout activity.
    if operation == Operation.REFERENCE_URL_LOOKUP:
        lease = get_auth(request).operator(session_id, activity=False)
    else:
        lease = get_auth(request).resolve_read(session_id) if session_id is not None else None
    if lease is None:
        yield None
        return
    operations: ReadOperations = get_operations(request)
    if operation not in READ_OPERATIONS:
        raise RuntimeError("Signed-in Portal reads must be registered trace operations.")
    actor = operations.actor(lease)
    async with operations.traces.record_request(actor, operation, confirm=lease.confirm) as recorder:
        request.state.console_trace_id = recorder.trace_id
        if operation == Operation.PERFORMANCE_OBSERVED_SERVICE_QUERY:
            yield request.app.state.connections.for_session(
                lease,
                recorder,
                cohort_writer=operations.cohorts.writer(actor, recorder.trace_id, lease.confirm),
            )
        elif operation in PROBE_OPERATIONS.values():

            async def write_probe(result: PerformanceProbeResult) -> None:
                await operations.performance.store_probe(
                    actor, recorder.trace_id, result, confirm=lease.confirm
                )

            yield request.app.state.connections.for_session(lease, recorder, probe_writer=write_probe)
        elif operation in REFERENCE_OPERATIONS:
            yield request.app.state.connections.for_session(
                lease, recorder, reference_owner=operations.references.owner(actor, lease.confirm)
            )
        elif operation in SHARED_ITEM_READ_OPERATIONS:
            yield request.app.state.connections.for_session(lease, recorder, share_item_reads=True)
        else:
            yield request.app.state.connections.for_session(lease, recorder)
    # Final durable writes can wait after the Portal response was checked. Withhold
    # that response if sign-out or expiry occurred during the storage wait as well.
    lease.confirm()


SessionServices = Annotated[ReadServices | None, Depends(session_services, scope="function")]


def signed_in_services(session: SessionServices) -> ReadServices:
    """Views that need a Portal identity. Anonymous is refused, not reported as an ended session."""
    if session is None:
        raise sign_in_required()
    return session


SignedInServices = Annotated[ReadServices, Depends(signed_in_services)]
