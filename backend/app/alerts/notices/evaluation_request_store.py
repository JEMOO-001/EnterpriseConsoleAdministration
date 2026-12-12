"""SQL only. Claims consume previews once; permanent request recording is bounded."""

from app.alerts.notices.evaluation_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.operations.request_repository import RequestRepository
from app.storage.schema import evaluation_request_claims, evaluation_requests


class EvaluationRequestRepository(RequestRepository):
    claims = evaluation_request_claims
    requests = evaluation_requests
    owner_limit = REQUEST_OWNER_LIMIT
    global_limit = REQUEST_GLOBAL_LIMIT
