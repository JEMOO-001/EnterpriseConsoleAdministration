"""Fixed bounds on queued work. Each verified operator gets a small share of one shared worker."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.operations.job_store import JobRepository, lock_admission
from app.operations.records import Actor

MAX_ACTIVE_JOBS_PER_ACTOR = 3
MAX_PENDING_JOBS = 50
MAX_SCHEDULES_PER_ACTOR = 5
MAX_SCHEDULES = 100
# Manual retries keep history; a job chain stops at this attempt.
MAX_ATTEMPTS = 5
# An interrupted replay-safe job is requeued automatically only while below this attempt.
AUTOMATIC_ATTEMPTS = 3


class OperationsError(Exception):
    """A safe refusal with its HTTP status; never carries submitted values or storage details."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found() -> OperationsError:
    # The same answer for unknown IDs and other operators' records.
    return OperationsError(404, "NOT_FOUND", "The requested record was not found.")


@dataclass(frozen=True)
class Refusal:
    code: str
    message: str


async def admission(session: AsyncSession, jobs: JobRepository, actor: Actor) -> Refusal | None:
    """Why a new job for this actor cannot be queued now, or None. Takes the shared admission
    gate first, so the answer holds until the caller's transaction inserts or ends."""
    await lock_admission(session)
    if await jobs.active_count(session, actor) >= MAX_ACTIVE_JOBS_PER_ACTOR:
        return Refusal(
            "JOB_LIMIT",
            f"You already have {MAX_ACTIVE_JOBS_PER_ACTOR} queued or running jobs. Wait for one to finish.",
        )
    if await jobs.pending_count(session) >= MAX_PENDING_JOBS:
        return Refusal("QUEUE_FULL", "The Console job queue is full. Try again later.")
    return None
