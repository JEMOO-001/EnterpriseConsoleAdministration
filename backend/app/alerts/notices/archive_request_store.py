"""Owned immutable request history; caller holds shared admission for mutation."""

from app.alerts.notices.archive_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.operations.request_repository import RequestRepository
from app.storage.schema import archive_request_claims, archive_requests


class ArchiveRequestRepository(RequestRepository):
    claims = archive_request_claims
    requests = archive_requests
    owner_limit = REQUEST_OWNER_LIMIT
    global_limit = REQUEST_GLOBAL_LIMIT
