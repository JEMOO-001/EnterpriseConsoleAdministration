"""One bounded collection and its partial observations; no transport or persistence ownership."""

import time
from datetime import UTC, datetime

from pydantic import SecretStr

from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.inventory.models import CatalogResult, Category, InventoryResource, Observation
from app.inventory.targets import TrustedTarget


class InspectionLimit(Exception):
    pass


class CollectionRun:
    MAX_REQUESTS = 120
    MAX_RESOURCES = 300

    def __init__(self, client: InventoryClient):
        self.client = client
        self.requests = 0
        self.resources: list[InventoryResource] = []
        self.catalogs: list[CatalogResult] = []
        self.limitations: list[str] = []
        self.limited = False

    def admit(self) -> None:
        if self.requests >= self.MAX_REQUESTS:
            raise InspectionLimit()
        self.requests += 1

    def limit(self, reason: str) -> None:
        self.limited = True
        if reason not in self.limitations:
            self.limitations.append(reason)

    def add(self, resource: InventoryResource) -> None:
        if len(self.resources) >= self.MAX_RESOURCES:
            raise InspectionLimit()
        self.resources.append(resource)

    def catalog(
        self, category: Category, target: str, observation: Observation, count: int, complete: bool
    ) -> CatalogResult:
        result = CatalogResult(
            category=category, target=target, observation=observation, count=count, complete=complete
        )
        self.catalogs.append(result)
        return result

    async def read(
        self,
        path: tuple[str, ...],
        template: str,
        *,
        target: TrustedTarget | None = None,
        token: SecretStr | None = None,
        params: dict | None = None,
        lists: tuple[str, ...] = (),
    ) -> tuple[dict | None, Observation]:
        self.admit()
        checked = datetime.now(UTC)
        began = time.monotonic()

        def validate(body: dict) -> None:
            if any(not isinstance(body.get(key), list) for key in lists):
                raise SharingError("INVALID_RESPONSE", "Inventory catalog had an unexpected structure.")

        try:
            if target is None:
                response = await self.client.portal_read(path, template, params=params, validate=validate)
            else:
                response = await self.client.read(
                    target, path, template, token=token, params=params, validate=validate
                )
            return response.body, Observation(
                source=template,
                checked_at=checked,
                duration_ms=response.duration_ms,
                http_status=response.http_status,
                message="Resource metadata was observed; this alone does not establish component health.",
            )
        except SharingError as error:
            return None, Observation(
                source=template,
                checked_at=checked,
                duration_ms=round((time.monotonic() - began) * 1000),
                http_status=getattr(error, "http_status", None),
                arcgis_code=getattr(error, "arcgis_code", None),
                availability="unavailable",
                failure=error.code,
                message="This resource could not be inspected. Check connection trust, privileges and endpoint availability.",
            )

    async def exchange(self, target: TrustedTarget) -> SecretStr | None:
        token, _failure = await self.exchange_with_failure(target)
        return token

    async def exchange_with_failure(
        self, target: TrustedTarget
    ) -> tuple[SecretStr | None, str | None]:
        """Server token, plus the allowlisted failure code when Portal refused it.

        Callers that only need the token keep using exchange(); callers that
        report the failure to an operator use this so the cause is not lost.
        """
        self.admit()
        try:
            return await self.client.exchange(target), None
        except SharingError as error:
            return None, error.code

    @staticmethod
    def unconfigured(source: str, message: str) -> Observation:
        return Observation(
            source=source, checked_at=datetime.now(UTC), availability="not_configured", message=message
        )
