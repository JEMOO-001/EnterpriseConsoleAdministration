import asyncio
import ssl
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial

import httpx

from app.access.evidence import MembershipEvidenceService
from app.access.service import AccessService
from app.audit.log import AuditLog
from app.auth.store import SessionLease
from app.clients.access import AccessEvidenceClient
from app.clients.directory import DirectoryClient
from app.clients.observer import RequestObserver
from app.clients.sharing import SharingClient
from app.content.concurrent_detail_reads import ConcurrentDetailReads, ReadItemDetail
from app.content.extractor import ReferenceExtractor
from app.content.service import ContentService
from app.content.sharing import ItemSharingService
from app.content.sharing_authority import SharingEvidenceReader
from app.content.sharing_impact import GroupSharingImpactService
from app.core.clock import Clock
from app.dependencies.probe_service import ServiceAddressProbe
from app.dependencies.reverse_index import ReverseIndexer
from app.dependencies.reverse_lookup import ReverseLookup
from app.dependencies.reverse_refresh import ReverseSourceRefresher
from app.dependencies.reverse_store import ReverseIndexOwner
from app.dependencies.reverse_url import ReverseUrlLookup
from app.dependencies.service import DependencyService
from app.directory.service import DirectoryService
from app.inventory.client import InventoryClient
from app.inventory.gateways import GatewayInspector
from app.inventory.registry import TargetRegistry
from app.inventory.service import InventoryService
from app.inventory.targets import TrustedTarget
from app.monitoring.models import MonitoringSource
from app.monitoring.service import MonitoringService, configured_sources
from app.monitoring.sources import MonitoringSourceResolver
from app.operations.records import Actor
from app.performance.cohort_probe import CohortQueryProbeService, CohortWriter
from app.performance.network_phases import NetworkPhaseObserver
from app.performance.probe_models import PerformanceProbeResult, ServiceProbeOption
from app.performance.probes import PerformanceProbeService
from app.performance.server_probes import ServerInformationProbeService
from app.performance.service_lifecycle import ServiceLifecycleService
from app.performance.service_probe_config import ServiceProbeRegistry
from app.performance.service_query_probes import ServiceQueryProbeService


@dataclass(frozen=True)
class ReadServices:
    content: ContentService
    dependencies: DependencyService
    access: AccessService
    directory: DirectoryService
    inventory: InventoryService | None = None
    monitoring: MonitoringService | None = None
    performance: PerformanceProbeService | None = None
    server_performance: ServerInformationProbeService | None = None
    service_performance: ServiceQueryProbeService | None = None
    service_lifecycle: ServiceLifecycleService | None = None
    cohort_performance: CohortQueryProbeService | None = None
    reverse_index: ReverseIndexer | None = None
    reverse_lookup: ReverseLookup | None = None
    reverse_refresh: ReverseSourceRefresher | None = None
    item_sharing: ItemSharingService | None = None
    reverse_url_lookup: ReverseUrlLookup | None = None
    group_sharing_impact: GroupSharingImpactService | None = None


class ConnectionFactory:
    """Builds read services for one identity while sharing HTTP, request, and traversal limits."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        portal_url: str,
        referer: str,
        extractor: ReferenceExtractor,
        request_gate: asyncio.Semaphore | None = None,
        inventory_registry: TargetRegistry | None = None,
        tls_context: ssl.SSLContext | None = None,
        service_probe_registry: ServiceProbeRegistry | None = None,
        current_service_configuration: Callable[[], tuple[TargetRegistry, ServiceProbeRegistry]]
        | None = None,
    ):
        self._http = http
        self._portal_url = portal_url
        self._referer = referer
        self._extractor = extractor
        # Shared with collector jobs when supplied, so background work cannot exceed the cap.
        self._request_gate = request_gate or asyncio.Semaphore(4)
        self._traversal_gate = asyncio.Semaphore(2)
        self._detail_reads = ConcurrentDetailReads()
        self._inventory_registry = inventory_registry or TargetRegistry([])
        self._service_probe_registry = service_probe_registry or ServiceProbeRegistry(
            [], self._inventory_registry
        )
        self._current_service_configuration = current_service_configuration or (
            lambda: (self._inventory_registry, self._service_probe_registry)
        )
        self._tls_context = tls_context or ssl.create_default_context()
        # Set once operation storage is up; None means changes are made but not recorded.
        self.audit_log: AuditLog | None = None

    def anonymous(self) -> ReadServices:
        return self._build(SharingClient(self._http, self._portal_url, gate=self._request_gate))

    def for_session(
        self,
        lease: SessionLease,
        observer: RequestObserver | None = None,
        probe_writer: Callable[[PerformanceProbeResult], Awaitable[None]] | None = None,
        cohort_writer: CohortWriter | None = None,
        reference_owner: ReverseIndexOwner | None = None,
        sharing_clock: Clock | None = None,
        *,
        share_item_reads: bool = False,
    ) -> ReadServices:
        """Per-request services with optional overlapping read reuse for this session.
        `observer` records each outbound Portal request in the request's trace. Reverse-reference
        services share the factory's process-wide traversal and request gates."""
        client = SharingClient(
            self._http,
            self._portal_url,
            session=lease,
            referer=self._referer,
            scope_name=f"Signed-in Portal user {lease.username}",
            gate=self._request_gate,
            observer=observer,
        )
        services = self._build(
            client,
            signed_in=True,
            username=lease.username,
            detail_reads=partial(self._detail_reads.read, lease.session_reference)
            if share_item_reads
            else None,
        )
        reverse_index = reverse_lookup = reverse_refresh = reverse_url_lookup = None
        if reference_owner is not None:
            reverse_index = ReverseIndexer(client, services.content, reference_owner, self._traversal_gate)
            reverse_lookup = ReverseLookup(services.content, reference_owner, self._traversal_gate)
            reverse_url_lookup = ReverseUrlLookup(services.content, reference_owner, self._traversal_gate)
            reverse_refresh = ReverseSourceRefresher(services.content, reference_owner, self._traversal_gate)
        inventory_client = InventoryClient(
            self._http, TrustedTarget(self._portal_url), lease, self._referer, self._request_gate, observer
        )
        inventory = InventoryService(
            inventory_client,
            self._inventory_registry,
            GatewayInspector(self._tls_context, self._request_gate, lease, observer),
            self._portal_url,
            lease.username,
        )

        def probe_client(
            probe_observer: RequestObserver, network: NetworkPhaseObserver | None = None
        ) -> InventoryClient:
            return InventoryClient(
                self._http,
                TrustedTarget(self._portal_url),
                lease,
                self._referer,
                self._request_gate,
                probe_observer,
                transport_trace=network.trace if network is not None else None,
            )

        return ReadServices(
            services.content,
            services.dependencies,
            services.access,
            services.directory,
            inventory,
            MonitoringService(
                inventory_client,
                self._inventory_registry,
                lease.confirm,
                lease.username,
                current_registry=lambda: self._inventory_registry,
            ),
            PerformanceProbeService(
                lambda network, probe_observer: SharingClient(
                    self._http,
                    self._portal_url,
                    session=lease,
                    referer=self._referer,
                    gate=self._request_gate,
                    observer=probe_observer,
                    transport_trace=network.trace,
                ),
                lease.confirm,
                observer,
                on_result=probe_writer,
            ),
            ServerInformationProbeService(
                lambda admission_observer: MonitoringSourceResolver(
                    probe_client(admission_observer),
                    self._inventory_registry,
                ),
                lambda network, probe_observer: probe_client(probe_observer, network),
                lease.confirm,
                observer,
                on_result=probe_writer,
            ),
            ServiceQueryProbeService(
                self._service_probe_registry,
                lambda admission_observer: MonitoringSourceResolver(
                    probe_client(admission_observer),
                    self._inventory_registry,
                ),
                probe_client,
                lambda network, probe_observer: probe_client(probe_observer, network),
                lease.confirm,
                observer,
                on_result=probe_writer,
            ),
            ServiceLifecycleService(
                inventory_client,
                self._inventory_registry,
                self._service_probe_registry,
                self._current_service_configuration,
                lease.confirm,
            ),
            CohortQueryProbeService(
                inventory_client,
                self._inventory_registry,
                self._service_probe_registry,
                self._current_service_configuration,
                lease.confirm,
                cohort_writer,
                lambda network, probe_observer: probe_client(probe_observer, network),
                observer,
            )
            if cohort_writer is not None
            else None,
            reverse_index,
            reverse_lookup,
            reverse_refresh,
            services.item_sharing,
            reverse_url_lookup,
            GroupSharingImpactService(
                SharingEvidenceReader(inventory_client, lease.confirm, clock=sharing_clock),
                services.dependencies,
                services.access,
                Actor.of(inventory_client.portal_target.base_url, lease.username),
                lease.confirm,
            ),
        )

    def people_admin(self, lease):
        """Member administration for one signed-in session (plans and changes; see app.people)."""
        from app.people import switch
        from app.people.service import PeopleAdmin

        services = self.for_session(lease)
        client = InventoryClient(
            self._http, TrustedTarget(self._portal_url), lease, self._referer, self._request_gate, None
        )
        audit = self.audit_log.record if self.audit_log is not None else None
        return PeopleAdmin(
            client,
            services.directory,
            lease.confirm,
            switch.enabled,
            audit,
            (self._portal_url, lease.username),
        )

    def monitoring_sources(self) -> list[MonitoringSource]:
        return configured_sources(self._inventory_registry)

    def service_probe_options(self) -> list[ServiceProbeOption]:
        return [
            ServiceProbeOption(key=probe.key, label=probe.label, source_key=probe.source)
            for probe in self._service_probe_registry.probes
        ]

    def _build(
        self,
        client: SharingClient,
        signed_in: bool = False,
        username: str | None = None,
        detail_reads: ReadItemDetail | None = None,
    ) -> ReadServices:
        content = ContentService(client, self._extractor, detail_reads)
        # The probe reuses the factory's shared HTTP client (its TLS
        # context and timeout), so a service address is checked with the
        # same trust the Console already uses — and no Portal token,
        # cookie, or Referer is ever sent to an external host.
        dependencies = DependencyService(
            content, gate=self._traversal_gate, probe=ServiceAddressProbe(self._http)
        )
        directory = DirectoryService(DirectoryClient(client), username=username)
        # Membership evidence needs a verified identity; anonymous investigations are never enriched.
        evidence = MembershipEvidenceService(directory, AccessEvidenceClient(client)) if signed_in else None
        return ReadServices(
            content,
            dependencies,
            AccessService(dependencies, evidence),
            directory,
            item_sharing=ItemSharingService(content, AccessEvidenceClient(client)) if signed_in else None,
        )
