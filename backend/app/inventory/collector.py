"""Authenticated inventory jobs use an explicit backend credential, never a retained browser token."""

import asyncio
import ssl

import httpx

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.inventory.gateways import GatewayInspector
from app.inventory.models import InventoryJobResult
from app.inventory.registry import TargetRegistry
from app.inventory.service import InventoryService
from app.inventory.snapshots import SnapshotService
from app.inventory.targets import TrustedTarget
from app.operations.catalog import ErrorClass
from app.operations.collector_identity import BackendCollectorIdentity
from app.operations.collector_identity import CollectorCredential as CollectorCredential
from app.operations.policy import OperationsError
from app.operations.records import Actor, JobRecord
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace, RequestRecorder
from app.operations.worker import Checkpoint, JobOutcome
from app.storage.database import Database


class InventoryCollector:
    kind = "enterprise_inventory"
    # GET metadata, federation validation GETs (which can cause Portal-side work) and repeatable
    # server-token exchange; no Portal configuration change is requested.
    replay_safe = True
    timeout_seconds = 110

    def __init__(
        self,
        http: httpx.AsyncClient,
        settings: Settings,
        gate: asyncio.Semaphore,
        database: Database,
        repository: TraceRepository,
        clock: Clock,
        context: ssl.SSLContext,
    ):
        self._http, self._settings, self._gate = http, settings, gate
        self._database, self._repository, self._clock, self._context = database, repository, clock, context
        self._identity = BackendCollectorIdentity(settings)

    def authorize(self, actor: Actor) -> None:
        self._identity.require(actor)

    async def run(self, job: JobRecord, trace: JobTrace, checkpoint: Checkpoint) -> JobOutcome:
        try:
            self.authorize(job.actor)
        except OperationsError:
            return JobOutcome(
                "failed",
                "Backend inventory collector configuration no longer permits this job.",
                ErrorClass.PERMISSION,
            )
        credential = self._identity.credential(job.actor)
        observer = RequestRecorder(self._database, self._repository, trace.trace_id, self._clock, 128)
        client = InventoryClient(
            self._http,
            TrustedTarget(self._settings.portal_url),
            credential,
            self._settings.console_origin,
            self._gate,
            observer,
        )
        await checkpoint()
        try:
            await self._identity.verify(client, job.actor)
            await checkpoint()
            report = await InventoryService(
                client,
                TargetRegistry(self._settings.inventory_targets),
                GatewayInspector(self._context, self._gate, credential, observer),
                self._settings.portal_url,
                job.actor.username,
            ).collect()
            await checkpoint()
            credential.confirm()
            report = await SnapshotService(self._database, clock=self._clock).save(
                job.actor,
                report,
                confirm=credential.confirm,
            )
            credential.confirm()
            await checkpoint()
        except (SharingError, PortalAuthenticationError):
            return JobOutcome(
                "failed",
                "The backend collector identity could not complete inventory; unavailable observations remain unknown.",
                ErrorClass.AUTH_TOKEN,
            )
        result = InventoryJobResult(
            snapshot_id=report.id,
            checked_at=report.checked_at,
            resources=len(report.resources),
            limited=report.limited,
            request_count=report.request_count,
        ).model_dump_json()
        return JobOutcome(
            "succeeded",
            "Collected a private inventory snapshot. Inspect its catalog completeness and resource observations.",
            result=result,
        )
