"""Durable private log/report jobs reuse the trusted interactive source readers."""

import asyncio
from datetime import timedelta

import httpx

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.collector_models import CollectedSource, LogCollectionPlan, MonitoringJobResult
from app.monitoring.models import LogInspection, LogRequest, UsageRequest
from app.monitoring.service import MonitoringService
from app.monitoring.storage import CollectionStorage
from app.operations.catalog import ErrorClass
from app.operations.collector_identity import BackendCollectorIdentity
from app.operations.policy import OperationsError
from app.operations.records import Actor, JobRecord
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace, RequestRecorder
from app.operations.worker import Checkpoint, JobOutcome
from app.storage.database import Database


class MonitoringCollector:
    kind = "monitoring_collection"
    replay_safe = True  # Repeated projected snapshots are not an additive event ledger.
    timeout_seconds = 110
    BATCH_SECONDS = 90

    def __init__(
        self,
        http: httpx.AsyncClient,
        settings: Settings,
        gate: asyncio.Semaphore,
        database: Database,
        repository: TraceRepository,
        clock: Clock,
    ):
        self._http, self._settings, self._gate = http, settings, gate
        self._database, self._repository, self._clock = database, repository, clock
        self._identity = BackendCollectorIdentity(settings)

    def authorize(self, actor: Actor) -> None:
        self._identity.require(actor)
        if not self._settings.monitoring_collection_plans:
            raise OperationsError(
                409,
                "MONITORING_COLLECTOR_NOT_CONFIGURED",
                "Configure fixed backend log/report selections before scheduling monitoring.",
            )

    async def run(self, job: JobRecord, trace: JobTrace, checkpoint: Checkpoint) -> JobOutcome:
        try:
            self.authorize(job.actor)
            credential = self._identity.credential(job.actor)
        except OperationsError:
            return JobOutcome(
                "failed",
                "Backend monitoring configuration no longer permits this job.",
                ErrorClass.PERMISSION,
            )
        observer = RequestRecorder(self._database, self._repository, trace.trace_id, self._clock, 128)
        client = InventoryClient(
            self._http,
            TrustedTarget(self._settings.portal_url),
            credential,
            self._settings.console_origin,
            self._gate,
            observer,
        )
        service = MonitoringService(
            client, TargetRegistry(self._settings.inventory_targets), credential.confirm, job.actor.username
        )
        plans = tuple(self._settings.monitoring_collection_plans)
        result = MonitoringJobResult(checked_at=self._clock.now(), planned=len(plans))
        storage = CollectionStorage(self._database, clock=self._clock)
        try:
            async with asyncio.timeout(self.BATCH_SECONDS):
                await checkpoint()
                await self._identity.verify(client, job.actor)
                for plan in plans:
                    await checkpoint()
                    self.authorize(job.actor)
                    credential.confirm()
                    if isinstance(plan, LogCollectionPlan):
                        now = self._clock.now()
                        report = await service.logs(
                            LogRequest(
                                source=plan.source,
                                level=plan.level,
                                from_time=now - timedelta(seconds=plan.window_seconds),
                                to_time=now,
                            )
                        )
                        report.scope = f"Backend collector Portal user {job.actor.username}"
                    else:
                        report = await service.report(
                            UsageRequest(source=plan.source, report_ref=plan.report_ref, machine=plan.machine)
                        )
                    await checkpoint()
                    self.authorize(job.actor)
                    saved = await storage.save(
                        job.actor,
                        report,
                        confirm=credential.confirm,
                        persist_usage_history=isinstance(plan, LogCollectionPlan) or not plan.machine,
                    )
                    await checkpoint()
                    complete = (
                        saved.report.result.complete
                        if isinstance(saved.report, LogInspection)
                        else saved.report.complete
                    )
                    result.collections.append(
                        CollectedSource(
                            kind=plan.kind, source=plan.source, collection_id=saved.id, complete=complete
                        )
                    )
        except TimeoutError:
            return JobOutcome(
                "failed",
                "Monitoring reached its batch deadline; completed private collections remain historical evidence.",
                ErrorClass.TIMEOUT,
                result.model_dump_json(),
            )
        except (SharingError, PortalAuthenticationError, OperationsError):
            return JobOutcome(
                "failed",
                "Backend monitoring identity could not complete collection; completed evidence is retained privately.",
                ErrorClass.AUTH_TOKEN,
                result.model_dump_json(),
            )
        result.complete = len(result.collections) == result.planned and all(
            item.complete for item in result.collections
        )
        return JobOutcome(
            "succeeded" if result.complete else "failed",
            "Private monitoring collections completed; inspect source coverage and retention bounds."
            if result.complete
            else "Private monitoring collection finished with incomplete source coverage; inspect retained evidence.",
            None if result.complete else ErrorClass.NOT_VISIBLE,
            result.model_dump_json(),
        )
