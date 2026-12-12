"""Immutable request registration, independent of short-lived tickets and source jobs."""

from app.alerts.notices.job_attempt_models import ATTEMPT_GLOBAL_LIMIT, ATTEMPT_OWNER_LIMIT
from app.operations.request_repository import RequestRepository
from app.storage.schema import job_notice_attempts, job_notice_claims


class JobAttemptRepository(RequestRepository):
    claims = job_notice_claims
    requests = job_notice_attempts
    owner_limit = ATTEMPT_OWNER_LIMIT
    global_limit = ATTEMPT_GLOBAL_LIMIT
