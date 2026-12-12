"""Exact owned SQL and nonblocking immutable request admission."""

from app.incidents.request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.operations.request_repository import RequestRepository
from app.storage.schema import incident_request_claims, incident_requests


class IncidentRequestRepository(RequestRepository):
    claims = incident_request_claims
    requests = incident_requests
    owner_limit = REQUEST_OWNER_LIMIT
    global_limit = REQUEST_GLOBAL_LIMIT
