"""Authenticated inventory jobs use an explicit backend credential, never a retained browser token."""

import asyncio
import ssl
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import SecretStr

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
from app.operations.policy import OperationsError
from app.operations.records import Actor, JobRecord
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace, RequestRecorder
from app.operations.worker import Checkpoint, JobOutcome
from app.storage.database import Database


class CollectorCredential:
    """A short-lived job credential whose lifetime is independent of every browser session."""

    def __init__(self, token: SecretStr, expiry: datetime):
        self._token, self._expiry, self._active = token, expiry, True

    def confirm(self) -> None:
        if not self._active or datetime.now(UTC) >= self._expiry - timedelta(seconds=30):
            raise PortalAuthenticationError()

    def token(self) -> SecretStr:
        self.confirm()
        return self._token

    def reject(self) -> None:
        self._active = False


class InventoryCollector:
    kind = "enterprise_inventory"
    replay_safe = True  # GET metadata plus repeatable server-token exchange, no Portal mutation.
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

    def authorize(self, actor: Actor) -> None:
        if self._settings.collector_token is None or self._settings.collector_token_expires_at is None:
            raise OperationsError(
                409,
                "COLLECTOR_NOT_CONFIGURED",
                "Configure a separate backend collector token, verified username and expiry before scheduling inventory.",
            )
        if actor != Actor.of(self._settings.portal_url, self._settings.collector_username):
            raise OperationsError(
                403,
                "COLLECTOR_IDENTITY",
                "Inventory jobs must belong to the account configured for backend collection.",
            )
        if datetime.now(UTC) >= self._settings.collector_token_expires_at - timedelta(seconds=30):
            raise OperationsError(
                409,
                "COLLECTOR_CREDENTIAL_EXPIRED",
                "The backend collector credential is expired or expiring. Replace it before scheduling inventory.",
            )

    async def run(self, job: JobRecord, trace: JobTrace, checkpoint: Checkpoint) -> JobOutcome:
        try:
            self.authorize(job.actor)
        except OperationsError:
            return JobOutcome(
                "failed",
                "Backend inventory collector configuration no longer permits this job.",
                ErrorClass.PERMISSION,
            )
        credential = CollectorCredential(
            self._settings.collector_token, self._settings.collector_token_expires_at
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
        await checkpoint()
        try:

            def identity(body: dict) -> None:
                if body.get("username") != job.actor.username or body.get("disabled") is not False:
                    raise SharingError("NOT_VISIBLE", "Backend collector identity could not be verified.")

            await client.portal_read(
                ("sharing", "rest", "community", "self"), "sharing/rest/community/self", validate=identity
            )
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
