from app.core.clock import Clock
from app.operations.job_store import JobRepository
from app.operations.models import SelfHealth, StorageHealth, WorkerHealth
from app.operations.records import Actor
from app.operations.worker import RetentionPolicy, Worker
from app.storage.database import Database, StorageUnavailable


class SelfHealthService:
    """The Console's own storage and worker state. Queue facts are limited to the asking operator."""

    def __init__(
        self,
        database: Database,
        jobs: JobRepository,
        worker: Worker,
        clock: Clock,
        retention: RetentionPolicy,
        label: str | None = None,
    ):
        self._database = database
        self._jobs = jobs
        self._worker = worker
        self._clock = clock
        self._retention = retention
        self._label = label

    async def report(self, actor: Actor) -> SelfHealth:
        storage = await self._database.status()
        summary = None
        if storage.available:
            try:
                async with self._database.transaction() as session:
                    summary = await self._jobs.summary(session, actor)
            except StorageUnavailable:
                summary = None
                storage = await self._database.status()
        if summary is None:
            worker = WorkerHealth(
                status="unavailable",
                pending=None,
                running=None,
                last_success_at=None,
                last_failure_at=None,
                last_interrupted_at=None,
                message="Job state cannot be read while operation storage is unavailable.",
            )
        else:
            worker = WorkerHealth(
                status="running" if self._worker.running else "stopped",
                pending=summary.pending,
                running=summary.running,
                last_success_at=summary.last_success_at,
                last_failure_at=summary.last_failure_at,
                last_interrupted_at=summary.last_interrupted_at,
                message=self._worker_message(),
            )
        scope = (
            f"Console self-health for signed-in Portal user {actor.username} on {actor.portal}. "
            "Job counts and results are limited to your own jobs."
        )
        return SelfHealth(
            checked_at=self._clock.now(),
            storage=StorageHealth(
                status="available" if storage.available else "unavailable",
                engine=storage.engine,
                schema_version=storage.schema_version,
                message=storage.message,
            ),
            worker=worker,
            limitations=self._limitations(storage.engine),
            scope=f"{self._label} · {scope}" if self._label else scope,
        )

    def _worker_message(self) -> str:
        if self._worker.running:
            return "The worker runs in this Console process and checks for due work every few seconds."
        if not self._worker.enabled:
            return "Automatic job execution is disabled by configuration; queued jobs wait."
        return "The worker is not running; queued jobs wait until it starts."

    def _limitations(self, engine: str) -> list[str]:
        limitations = [
            "Public health, authenticated inventory, fixed log/report and native metric collectors are supported. "
            "Private collectors require a separate backend credential for the owning account and verify its identity on every run. Native metrics also require exact per-source read grants.",
            "Schedules run only while a Console process with the worker enabled is running; missed "
            "occurrences are coalesced into one run.",
            self._retention.describe(),
            "Private inventory snapshots expire after 30 days; at most 20 per operator and 1000 per Portal are retained.",
            "Native metric snapshots retain up to 14 days; at most 80 per account and kind and 1000 per Portal and kind. Source counters and repeated IIS windows are observations, not additive history or inferred health.",
        ]
        if engine == "sqlite":
            limitations.insert(
                0,
                "Operation records use local SQLite development storage; this does not establish "
                "PostgreSQL compatibility or shared deployment readiness.",
            )
        return limitations
