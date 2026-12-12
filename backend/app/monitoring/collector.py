"""Durable private log/report jobs reuse the trusted interactive source readers."""

import asyncio
from collections.abc import Callable
from datetime import timedelta

import httpx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.collector_models import (
    CollectedSource,
    LogCollectionPlan,
    MonitoringJobResult,
    UsageCollectionPlan,
)
from app.monitoring.hosts.host_runtime import HostReadDenied
from app.monitoring.logs.log_center import LogCenterRuntime
from app.monitoring.logs.log_source_identity import iis_source_selector
from app.monitoring.models import LogInspection, LogRequest, UsageRequest
from app.monitoring.service import MonitoringService
from app.monitoring.storage import CollectionStorage
from app.operations.catalog import ErrorClass
from app.operations.collector_identity import BackendCollectorIdentity
from app.operations.policy import OperationsError
from app.operations.records import Actor, JobRecord
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace, RequestRecorder
from app.operations.worker import Checkpoint, JobCancelled, JobOutcome
from app.storage.database import Database
from app.storage.schema import jobs


class MonitoringLeaseLost(Exception):
    """The current attempt no longer owns the job's unexpired running lease."""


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
        logs: LogCenterRuntime | None = None,
    ):
        self._http, self._settings, self._gate = http, settings, gate
        self._database, self._repository, self._clock = database, repository, clock
        self._identity = BackendCollectorIdentity(settings)
        self._logs = logs

    @staticmethod
    def _native(plan: LogCollectionPlan | UsageCollectionPlan) -> bool:
        return isinstance(plan, LogCollectionPlan) and (
            plan.source == "Console" or plan.source.startswith("IIS:")
        )

    def _iis_source(
        self, actor: Actor, plan: LogCollectionPlan, confirm: Callable[[], None]
    ) -> tuple[str, SecretStr | None]:
        # Settings grants and runtime grants must both precede configuration lookup.
        permitted = {
            grant.source
            for grant in self._settings.host_metric_read_grants
            if grant.portal_url == actor.portal and grant.username == actor.username
        }
        source = self._logs.iis_source(actor, plan.source, confirm=confirm, permitted_sources=permitted)
        configured = next((item for item in self._settings.host_metric_sources if item.key == source), None)
        if (
            configured is None
            or iis_source_selector(source, configured.connection.base_url if configured.connection else None)
            != plan.source
        ):
            raise HostReadDenied(HostReadDenied.message)
        configured_key = configured.connection.read_key if configured.connection else None
        runtime_key = self._logs.iis_read_key(
            actor, plan.source, confirm=confirm, permitted_sources=permitted
        )
        if runtime_key != configured_key:
            raise HostReadDenied(HostReadDenied.message)
        confirm()
        return source, runtime_key

    def _confirm_selection(
        self, actor: Actor, plan: LogCollectionPlan | UsageCollectionPlan, confirm: Callable[[], None]
    ) -> tuple[str, SecretStr | None] | None:
        confirm()
        if plan not in self._settings.monitoring_collection_plans:
            raise OperationsError(
                403,
                "MONITORING_SELECTION_REMOVED",
                "The fixed backend monitoring selection is no longer permitted.",
            )
        if self._native(plan):
            if self._logs is None:
                raise OperationsError(
                    409, "MONITORING_LOG_RUNTIME", "The shared native Logs Center runtime is not configured."
                )
            if plan.source.startswith("IIS:"):
                return self._iis_source(actor, plan, confirm)
        return None

    def authorize(self, actor: Actor) -> None:
        self._identity.require(actor)
        plans = self._settings.monitoring_collection_plans
        if (
            not plans
            or len(plans) > 8
            or not all(isinstance(plan, (LogCollectionPlan, UsageCollectionPlan)) for plan in plans)
            or len({(plan.kind, plan.source) for plan in plans}) != len(plans)
        ):
            raise OperationsError(
                409,
                "MONITORING_COLLECTOR_NOT_CONFIGURED",
                "Configure fixed backend log/report selections before scheduling monitoring.",
            )
        try:
            for plan in plans:
                self._confirm_selection(actor, plan, lambda: self._identity.require(actor))
        except HostReadDenied:
            raise OperationsError(
                403,
                "MONITORING_COLLECTION_GRANT",
                "This account lacks a current exact grant for the configured IIS log source.",
            ) from None

    @staticmethod
    def _acquired(report: LogInspection, source: str) -> bool:
        expected = "console/trace-history" if source == "Console" else "iis:"
        return any(
            (
                observation.source == expected
                if source == "Console"
                else observation.source.startswith(expected)
            )
            and observation.availability in {"observed", "limited"}
            and observation.failure is None
            for observation in report.result.observations
        )

    async def run(self, job: JobRecord, trace: JobTrace, checkpoint: Checkpoint) -> JobOutcome:
        try:
            self.authorize(job.actor)
            credential = self._identity.credential(job.actor)
        except (OperationsError, HostReadDenied):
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
        native_only = all(self._native(plan) for plan in plans)
        result = MonitoringJobResult(checked_at=self._clock.now(), planned=len(plans))
        storage = CollectionStorage(self._database, clock=self._clock)
        configured_token = self._settings.collector_token
        configured_expiry = self._settings.collector_token_expires_at

        def confirm_credential() -> None:
            self._identity.require(job.actor)
            credential.confirm()
            if (
                self._settings.collector_token != configured_token
                or self._settings.collector_token_expires_at != configured_expiry
            ):
                raise OperationsError(
                    403,
                    "MONITORING_CREDENTIAL_CHANGED",
                    "The configured backend collector credential changed; start a new collection with the current configuration.",
                )

        async def before_commit(session: AsyncSession) -> None:
            # Same transaction as the collection: job lock precedes monitoring admission.
            current = (
                await session.execute(
                    select(
                        jobs.c.status, jobs.c.lease_owner, jobs.c.lease_expires_at, jobs.c.cancel_requested
                    )
                    .where(
                        jobs.c.id == job.id,
                        jobs.c.portal == job.actor.portal,
                        jobs.c.actor_key == job.actor.key,
                        jobs.c.actor == job.actor.username,
                    )
                    .with_for_update()
                )
            ).first()
            if (
                current is None
                or current.status != "running"
                or current.lease_owner != job.lease_owner
                or current.lease_expires_at is None
                or current.lease_expires_at <= self._clock.now()
            ):
                raise MonitoringLeaseLost()
            if current.cancel_requested:
                raise JobCancelled()

        acquired_all = True
        try:
            async with asyncio.timeout(self.BATCH_SECONDS):
                await checkpoint()
                confirm_credential()
                if not native_only:
                    await self._identity.verify(client, job.actor)
                    confirm_credential()
                steps = (
                    await trace.plan(
                        [
                            (
                                "Read private Console operation history"
                                if plan.source == "Console"
                                else "Read bounded IIS log snapshot",
                                None,
                                "console/trace-history" if plan.source == "Console" else "agent/v1/telemetry",
                            )
                            for plan in plans
                        ]
                    )
                    if native_only
                    else []
                )
                for index, plan in enumerate(plans):
                    await checkpoint()

                    selected = self._confirm_selection(job.actor, plan, confirm_credential)

                    def confirm(plan=plan, selected=selected) -> None:
                        if self._confirm_selection(job.actor, plan, confirm_credential) != selected:
                            raise OperationsError(
                                403,
                                "MONITORING_SOURCE_CHANGED",
                                "The configured IIS source credential changed; start a new collection with the current configuration.",
                            )

                    source = selected[0] if selected is not None else None
                    running = await trace.start(steps[index]) if native_only else None
                    if isinstance(plan, LogCollectionPlan):
                        now = self._clock.now()
                        query = LogRequest(
                            source=plan.source,
                            level=plan.level,
                            from_time=now - timedelta(seconds=plan.window_seconds),
                            to_time=now,
                        )
                        report = (
                            await self._logs.read(
                                job.actor,
                                query,
                                service,
                                confirm=confirm,
                                exclude_trace_id=trace.trace_id,
                                iis_source=source,
                            )
                            if self._native(plan)
                            else await service.logs(query)
                        )
                        report.scope = f"Backend collector Portal user {job.actor.username}"
                        if self._native(plan):
                            report.interpretation.append(
                                "Native collection uses the separately configured backend identity and current local grants; "
                                "current Portal account and token validity were not freshly verified by this native read."
                            )
                    else:
                        report = await service.report(
                            UsageRequest(source=plan.source, report_ref=plan.report_ref, machine=plan.machine)
                        )
                    await checkpoint()
                    confirm()
                    saved = await storage.save(
                        job.actor,
                        report,
                        confirm=confirm,
                        persist_usage_history=isinstance(plan, LogCollectionPlan) or not plan.machine,
                        before_commit=before_commit,
                    )
                    await checkpoint()
                    confirm()
                    complete = (
                        saved.report.result.complete
                        if isinstance(saved.report, LogInspection)
                        else saved.report.complete
                    )
                    acquired = self._acquired(saved.report, plan.source) if self._native(plan) else complete
                    acquired_all = acquired_all and acquired
                    if running is not None:
                        await trace.complete(
                            running,
                            error_class=None if acquired else ErrorClass.NOT_VISIBLE,
                            http_status=None,
                            arcgis_code=None,
                            retries=0,
                            message="Private bounded log snapshot saved; inspect its source coverage."
                            if acquired
                            else "Source evidence was unavailable; a private diagnostic snapshot was saved.",
                            recovery=None
                            if acquired
                            else "Inspect current local grants and source setup requirements.",
                        )
                    result.collections.append(
                        CollectedSource(
                            kind=plan.kind, source=plan.source, collection_id=saved.id, complete=complete
                        )
                    )
        except MonitoringLeaseLost:
            return JobOutcome(
                "interrupted",
                "Monitoring no longer holds its unexpired running job lease; the pending snapshot was withheld.",
                ErrorClass.INTERRUPTED,
                result.model_dump_json(),
            )
        except TimeoutError:
            return JobOutcome(
                "failed",
                "Monitoring reached its batch deadline; completed private collections remain historical evidence.",
                ErrorClass.TIMEOUT,
                result.model_dump_json(),
            )
        except (SharingError, PortalAuthenticationError):
            return JobOutcome(
                "failed",
                "Backend monitoring identity could not complete collection; completed evidence is retained privately.",
                ErrorClass.AUTH_TOKEN,
                result.model_dump_json(),
            )
        except (OperationsError, HostReadDenied):
            return JobOutcome(
                "failed",
                "Monitoring authorization changed; completed evidence remains private and later reads were stopped.",
                ErrorClass.PERMISSION,
                result.model_dump_json(),
            )
        result.complete = len(result.collections) == result.planned and all(
            item.complete for item in result.collections
        )
        return JobOutcome(
            "succeeded" if acquired_all else "failed",
            "Private monitoring collections completed; inspect source coverage and retention bounds."
            if result.complete
            else "Private bounded log snapshots were acquired with incomplete coverage; inspect retained evidence."
            if acquired_all
            else "Private monitoring collection finished with unavailable or incomplete source evidence; inspect retained snapshots.",
            None if acquired_all else ErrorClass.NOT_VISIBLE,
            result.model_dump_json(),
        )
