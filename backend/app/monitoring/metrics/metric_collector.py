"""Separate backend identity plus exact native grants precede every retained metric read."""

import asyncio
import hashlib
import json
from collections.abc import Callable

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.targets import TrustedTarget
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.database_service import DatabaseReadDenied
from app.monitoring.hosts.host_runtime import HostMetricRuntime, HostReadDenied
from app.monitoring.metrics.metric_collector_models import (
    CollectedMetricSource,
    MetricCollectionPlan,
    MetricJobResult,
    MetricReport,
)
from app.monitoring.metrics.metric_storage import MetricCollectionStorage
from app.operations.catalog import ErrorClass
from app.operations.collector_identity import BackendCollectorIdentity
from app.operations.policy import OperationsError
from app.operations.records import Actor, JobRecord, StepRecord, new_id
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace, RequestRecorder
from app.operations.worker import Checkpoint, JobCancelled, JobOutcome
from app.storage.database import Database
from app.storage.schema import jobs


class MetricLeaseLost(Exception):
    """The current job attempt can no longer fence a retained snapshot."""


class MetricSourceAccess:
    """One authorization facade for scheduled reads and retained snapshot selection."""

    def __init__(
        self,
        settings: Settings,
        database_metrics: DatabaseMetricRuntime | None,
        host_metrics: HostMetricRuntime | None,
    ):
        self._settings = settings
        self._databases, self._hosts = database_metrics, host_metrics

    def require(self, actor: Actor, plan: MetricCollectionPlan, *, confirm: Callable[[], None]) -> None:
        confirm()

        runtime = self._databases if plan.kind == "database" else self._hosts
        if runtime is None:
            raise OperationsError(
                409,
                "METRIC_RUNTIME_NOT_CONFIGURED",
                "The shared native metric runtime has not been configured.",
            )
        native_actor = runtime.actor(actor.portal, actor.username)
        grants = (
            self._settings.database_metric_read_grants
            if plan.kind == "database"
            else self._settings.host_metric_read_grants
        )
        if not any(
            grant.portal_url == native_actor.portal
            and grant.username == native_actor.username
            and grant.source == plan.source
            for grant in grants
        ):
            raise OperationsError(
                403,
                "METRIC_COLLECTION_GRANT",
                "This account does not have an explicit read grant for the selected metric source.",
            )
        # Runtime grants may be narrower than configuration (for example after a
        # replacement). The catalog checks authorization before credential lookup.
        catalog = runtime.catalog(native_actor, confirm=confirm)
        if not any(source.key == plan.source for source in catalog.sources):
            raise OperationsError(
                403,
                "METRIC_COLLECTION_GRANT",
                "This account does not have an explicit read grant for the selected metric source.",
            )
        confirm()

    def fingerprint(self, actor: Actor, plan: MetricCollectionPlan, *, confirm: Callable[[], None]) -> str:
        """Backend-only source identity, read only after exact authorization."""
        self.require(actor, plan, confirm=confirm)
        runtime = self._databases if plan.kind == "database" else self._hosts
        connection = runtime.configuration(plan.source)
        if connection is None:
            identity = ("metric-source-v1", plan.kind, "not-configured")
        elif plan.kind == "database":
            identity = (
                "metric-source-v1",
                plan.kind,
                connection.engine,
                connection.host.lower(),
                connection.port,
                connection.database,
                connection.username,
                connection.oracle_server_cert_dn,
            )
        else:
            identity = ("metric-source-v1", plan.kind, TrustedTarget(connection.base_url).base_url)
        confirm()
        return hashlib.sha256(
            json.dumps(identity, ensure_ascii=True, separators=(",", ":")).encode()
        ).hexdigest()

    async def read(
        self, actor: Actor, plan: MetricCollectionPlan, *, confirm: Callable[[], None]
    ) -> MetricReport:
        self.require(actor, plan, confirm=confirm)
        runtime = self._databases if plan.kind == "database" else self._hosts
        report = await runtime.read(plan.source, runtime.actor(actor.portal, actor.username), confirm=confirm)
        self.require(actor, plan, confirm=confirm)
        return report


class MetricCollector:
    kind = "metric_collection"
    replay_safe = True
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
        access: MetricSourceAccess,
    ):
        self._http, self._settings, self._gate = http, settings, gate
        self._database, self._repository, self._clock, self._access = database, repository, clock, access
        self._identity = BackendCollectorIdentity(settings)

    def authorize(self, actor: Actor) -> None:
        self._identity.require(actor)
        plans = self._settings.metric_collection_plans
        if (
            not plans
            or len(plans) > 8
            or not all(isinstance(plan, MetricCollectionPlan) for plan in plans)
            or len({(plan.kind, plan.source) for plan in plans}) != len(plans)
        ):
            raise OperationsError(
                409,
                "METRIC_COLLECTOR_NOT_CONFIGURED",
                "Configure up to eight unique fixed native metric selections before scheduling collection.",
            )
        for plan in plans:
            self._access.require(actor, plan, confirm=lambda: self._identity.require(actor))

    def _confirm_selection(
        self, actor: Actor, plan: MetricCollectionPlan, confirm: Callable[[], None]
    ) -> None:
        self._identity.require(actor)
        confirm()
        if plan not in self._settings.metric_collection_plans:
            raise OperationsError(
                403, "METRIC_SELECTION_REMOVED", "The fixed backend metric selection is no longer permitted."
            )
        self._access.require(actor, plan, confirm=confirm)

    async def run(self, job: JobRecord, trace: JobTrace, checkpoint: Checkpoint) -> JobOutcome:
        try:
            self.authorize(job.actor)
            credential = self._identity.credential(job.actor)
        except OperationsError:
            return JobOutcome(
                "failed",
                "Backend configuration no longer permits this metric collection job.",
                ErrorClass.PERMISSION,
            )
        plans = tuple(self._settings.metric_collection_plans)
        result = MetricJobResult(checked_at=self._clock.now(), planned=len(plans))
        observer = RequestRecorder(self._database, self._repository, trace.trace_id, self._clock, 1)
        client = InventoryClient(
            self._http,
            TrustedTarget(self._settings.portal_url),
            credential,
            self._settings.console_origin,
            self._gate,
            observer,
        )
        storage = MetricCollectionStorage(self._database, clock=self._clock)
        configured_token = self._settings.collector_token

        def confirm_credential() -> None:
            self._identity.require(job.actor)
            credential.confirm()
            if self._settings.collector_token != configured_token:
                raise PortalAuthenticationError()

        async def before_commit(session: AsyncSession) -> None:
            # Lock the owning job before the metrics admission gate. Recovery,
            # pruning and finishing also take job locks before metric locks.
            current = (
                await session.execute(
                    select(
                        jobs.c.status, jobs.c.lease_owner, jobs.c.lease_expires_at, jobs.c.cancel_requested
                    )
                    .where(jobs.c.id == job.id)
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
                raise MetricLeaseLost()
            if current.cancel_requested:
                raise JobCancelled()

        steps = [
            StepRecord(
                id=new_id(),
                number=index + 2,
                name="Read database aggregate metrics"
                if plan.kind == "database"
                else "Read Windows and IIS telemetry",
                status="pending",
                endpoint="database/fixed-aggregate-read" if plan.kind == "database" else "agent/v1/telemetry",
                message="Waiting for backend identity verification.",
            )
            for index, plan in enumerate(plans)
        ]
        try:
            async with asyncio.timeout(self.BATCH_SECONDS):
                await checkpoint()
                await self._identity.verify(client, job.actor)
                async with self._database.transaction() as session:
                    await self._repository.add_steps(session, trace.trace_id, steps)
                for plan, step in zip(plans, steps, strict=True):
                    await checkpoint()

                    def confirm_access(plan=plan) -> None:
                        self._confirm_selection(job.actor, plan, confirm_credential)

                    fingerprint = self._access.fingerprint(job.actor, plan, confirm=confirm_access)

                    def confirm(plan=plan, fingerprint=fingerprint) -> None:
                        confirm_access()
                        if self._access.fingerprint(job.actor, plan, confirm=confirm_access) != fingerprint:
                            raise OperationsError(
                                403,
                                "METRIC_SOURCE_CHANGED",
                                "The configured metric source changed during collection.",
                            )

                    confirm()
                    running = await trace.start(step)
                    report = await self._access.read(job.actor, plan, confirm=confirm)
                    await checkpoint()
                    confirm()
                    saved = await storage.save(
                        job.actor,
                        report,
                        source_fingerprint=fingerprint,
                        confirm=confirm,
                        before_commit=before_commit,
                    )
                    await checkpoint()
                    confirm()
                    complete = saved.report.complete
                    await trace.complete(
                        running,
                        error_class=None if complete else ErrorClass.NOT_VISIBLE,
                        http_status=None,
                        arcgis_code=None,
                        retries=0,
                        message="Private native snapshot saved; source coverage is complete."
                        if complete
                        else "Private native snapshot saved with incomplete source evidence.",
                        recovery=None
                        if complete
                        else "Inspect the saved source evidence and backend setup requirements.",
                    )
                    result.collections.append(
                        CollectedMetricSource(
                            kind=plan.kind, source=plan.source, collection_id=saved.id, complete=complete
                        )
                    )
        except MetricLeaseLost:
            return JobOutcome(
                "interrupted",
                "The metric job no longer holds an unexpired running lease; its native snapshot was withheld.",
                ErrorClass.INTERRUPTED,
                result.model_dump_json(),
            )
        except TimeoutError:
            return JobOutcome(
                "failed",
                "Metric collection reached its batch deadline; completed private snapshots remain historical evidence.",
                ErrorClass.TIMEOUT,
                result.model_dump_json(),
            )
        except (SharingError, PortalAuthenticationError):
            return JobOutcome(
                "failed",
                "Backend collector identity could not complete metric collection; completed evidence is retained privately.",
                ErrorClass.AUTH_TOKEN,
                result.model_dump_json(),
            )
        except (OperationsError, DatabaseReadDenied, HostReadDenied):
            return JobOutcome(
                "failed",
                "Native metric authorization changed; completed evidence remains private and later reads were stopped.",
                ErrorClass.PERMISSION,
                result.model_dump_json(),
            )
        result.complete = len(result.collections) == result.planned and all(
            item.complete for item in result.collections
        )
        return JobOutcome(
            "succeeded" if result.complete else "failed",
            "Private metric snapshots completed; source completeness does not establish health."
            if result.complete
            else "Private metric collection finished with incomplete source evidence; inspect saved snapshots.",
            None if result.complete else ErrorClass.NOT_VISIBLE,
            result.model_dump_json(),
        )
