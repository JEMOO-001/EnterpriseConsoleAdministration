"""Only owned/family SQL and bounded request recording; caller holds admission."""

from app.alerts.notices.maintenance_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.operations.request_repository import RequestRepository
from app.storage.schema import maintenance_request_claims, maintenance_requests


class MaintenanceRequestRepository(RequestRepository):
    claims = maintenance_request_claims
    requests = maintenance_requests
    owner_limit = REQUEST_OWNER_LIMIT
    global_limit = REQUEST_GLOBAL_LIMIT
    claims_family = True
    requests_family = True
