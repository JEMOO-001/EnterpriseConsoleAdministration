import asyncio
from dataclasses import dataclass

import httpx

from app.access.service import AccessService
from app.auth.store import SessionLease
from app.clients.directory import DirectoryClient
from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.service import ContentService
from app.dependencies.service import DependencyService
from app.directory.service import DirectoryService


@dataclass(frozen=True)
class ReadServices:
    content: ContentService
    dependencies: DependencyService
    access: AccessService
    directory: DirectoryService


class ConnectionFactory:
    """Builds read services for one identity while sharing HTTP, request, and traversal limits."""

    def __init__(self, http: httpx.AsyncClient, portal_url: str, referer: str, extractor: ReferenceExtractor):
        self._http = http
        self._portal_url = portal_url
        self._referer = referer
        self._extractor = extractor
        self._request_gate = asyncio.Semaphore(4)
        self._traversal_gate = asyncio.Semaphore(2)

    def anonymous(self) -> ReadServices:
        return self._build(SharingClient(self._http, self._portal_url, gate=self._request_gate))

    def for_session(self, lease: SessionLease) -> ReadServices:
        """Per-request services; nothing is cached, so no identity outlives its request."""
        return self._build(
            SharingClient(
                self._http,
                self._portal_url,
                session=lease,
                referer=self._referer,
                scope_name=f"Signed-in Portal user {lease.username}",
                gate=self._request_gate,
            )
        )

    def _build(self, client: SharingClient) -> ReadServices:
        content = ContentService(client, self._extractor)
        dependencies = DependencyService(content, gate=self._traversal_gate)
        return ReadServices(
            content, dependencies, AccessService(dependencies), DirectoryService(DirectoryClient(client))
        )
