"""Read-only export of the registered operation catalog.

The export is built from the application's own routes, so it can never list an operation the
Console does not serve. Each entry names the operation, its fixed title, whether it is a
signed-in read, a signed-in change, or a background job, and the HTTP method, path, and
authentication the route requires. There are no roles beyond the signed-in operator: reads
need a live session, changes additionally need the configured origin and the session's CSRF
token, and job kinds run through POST /api/jobs instead of a route of their own.
"""

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.operations.catalog import OPERATION_TITLES, READ_OPERATIONS, Operation
from app.operations.models import CatalogEntry

READ_AUTH = "Signed-in read."
CHANGE_AUTH = "Signed-in change; configured origin and session CSRF token required."
JOB_OPERATIONS = frozenset(operation for operation in Operation if operation.value.startswith("jobs."))
# Mutation endpoints that name their trace explicitly inside the handler instead of on the
# route, so the route name cannot identify them. They are mapped by their registered method
# and path; an entry whose route disappears is still listed, with no method or path, rather
# than silently dropped.
UNNAMED_MUTATION_ROUTES: dict[tuple[str, str], Operation] = {
    ("POST", "/api/group-sharing/previews"): Operation.GROUP_SHARING_PREVIEW,
    ("POST", "/api/group-sharing/requests/{identifier}/apply"): Operation.GROUP_SHARING_APPLY,
    ("POST", "/api/group-sharing/requests/{identifier}/recovery"): Operation.GROUP_SHARING_RECOVERY,
    ("POST", "/api/group-sharing/approvals"): Operation.GROUP_SHARING_APPROVAL,
    ("POST", "/api/group-sharing/approvals/{identifier}/revoke"): (Operation.GROUP_SHARING_APPROVAL_REVOKE),
    ("POST", "/api/monitoring/log-debug/previews"): Operation.LOG_DEBUG_PREVIEW,
    ("POST", "/api/monitoring/log-debug/{action_id}/apply"): Operation.LOG_DEBUG_APPLY,
    ("POST", "/api/monitoring/log-debug/{action_id}/recheck"): Operation.LOG_DEBUG_RECHECK,
    ("POST", "/api/inventory/data-validation/previews"): Operation.DATA_VALIDATION_PREVIEW,
    ("POST", "/api/inventory/data-validation/{action_id}/apply"): Operation.DATA_VALIDATION_APPLY,
}


def _route_entries(routes):
    """Yield (name, path, methods) for every API route, descending into included routers.

    FastAPI defers included routers: app.routes holds placeholders whose effective routes
    (with the router prefix applied) come from `effective_candidates()`. The walk is
    duck-typed so it also follows plain mounts and directly registered routes.
    """
    for route in routes:
        if isinstance(route, APIRoute):
            yield route.name, route.path, route.methods
            continue
        candidates = getattr(route, "effective_candidates", None)
        if callable(candidates):
            yield from _route_entries(candidates())
            continue
        nested = getattr(route, "routes", None)
        if nested is not None:
            yield from _route_entries(nested)
            continue
        if hasattr(route, "name") and hasattr(route, "path") and hasattr(route, "methods"):
            yield route.name, route.path, route.methods


def explore_operations(app: FastAPI) -> list[CatalogEntry]:
    """One entry per registered operation, in catalog order."""
    routes: dict[Operation, tuple[str, set[str]]] = {}
    for name, path, methods in _route_entries(app.routes):
        try:
            operation = Operation(name)
        except ValueError:
            operation = None
        if operation is None:
            for method in methods:
                operation = UNNAMED_MUTATION_ROUTES.get((method, path))
                if operation is not None:
                    break
        if operation is None:
            continue
        # One route serves each operation; the first path wins if that ever changes.
        routes.setdefault(operation, (path, methods))
    entries = []
    for operation in Operation:
        if operation in JOB_OPERATIONS:
            entries.append(
                CatalogEntry(
                    operation=operation.value,
                    title=OPERATION_TITLES[operation],
                    kind="job",
                    methods=["POST"],
                    path="/api/jobs",
                    auth=CHANGE_AUTH,
                )
            )
            continue
        route = routes.get(operation)
        entries.append(
            CatalogEntry(
                operation=operation.value,
                title=OPERATION_TITLES[operation],
                kind="read" if operation in READ_OPERATIONS else "mutation",
                methods=sorted(route[1] - {"HEAD", "OPTIONS"}) if route is not None else [],
                path=route[0] if route is not None else None,
                auth=READ_AUTH if operation in READ_OPERATIONS else CHANGE_AUTH,
            )
        )
    return entries
