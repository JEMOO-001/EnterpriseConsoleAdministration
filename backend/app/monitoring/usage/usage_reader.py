"""Read existing reports only, resolving private names from a fresh source catalog."""

import json
from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import SecretStr

from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.inventory.models import Observation
from app.inventory.targets import TrustedTarget
from app.monitoring.usage.usage_models import ReportCatalog, UsageQuery, UsageReportResult
from app.monitoring.usage.usage_projection import declared_series, descriptor, project_usage, report_name


class ArcGISUsageReader:
    MAX_REPORTS = 100

    def __init__(self, client: InventoryClient):
        self._client = client

    async def catalog(
        self, target_key: str, target: TrustedTarget, token: SecretStr, result: ReportCatalog | None = None
    ) -> ReportCatalog:
        result, _ = await self._catalog(target_key, target, token, result)
        return result

    async def read(
        self,
        query: UsageQuery,
        target_key: str,
        target: TrustedTarget,
        token: SecretStr,
        result: UsageReportResult | None = None,
    ) -> UsageReportResult:
        result = (
            result
            if result is not None
            else UsageReportResult(target=target_key, checked_at=datetime.now(UTC))
        )
        catalog = ReportCatalog(target=target_key, checked_at=result.checked_at)
        # Share only the safe accumulators; a cancelled catalog read retains completed exchanges.
        catalog.observations, catalog.limitations = result.observations, result.limitations
        catalog, names = await self._catalog(target_key, target, token, catalog)
        name = names.get(query.report_ref)
        if name is None:
            result.limitations.append(
                "The selected report was not observed in the bounded catalog. No report address was guessed."
            )
            return result
        result.report = next(report for report in catalog.reports if report.report_ref == query.report_ref)
        expected: set[tuple[str, str]] = set()

        def definition(body: dict) -> None:
            nonlocal expected
            projected = descriptor(body, target_key)
            if projected.report_ref != query.report_ref:
                raise ValueError("Report identity mismatch.")
            result.report = projected
            expected, complete = declared_series(body, target_key)
            if not complete:
                result.limitations.append(
                    "The bounded report definition contains unsupported or malformed queries; coverage is incomplete."
                )

        template = "serveradmin/usagereports/{report}"
        if await self._read(target, ("usagereports", name), template, token, result, definition) is None:
            return result
        params = {"filter": '{"machines":"*"}'}
        if query.machine:
            params["filter"] = json.dumps({"machines": [query.machine]}, separators=(",", ":"))

        def data(body: dict) -> None:
            project_usage(body, target_key, result, expected)

        template = "serveradmin/usagereports/{report}/data"
        if (
            await self._read(target, ("usagereports", name, "data"), template, token, result, data, params)
            is None
        ):
            result.complete = False
        return result

    async def _catalog(
        self, target_key: str, target: TrustedTarget, token: SecretStr, result: ReportCatalog | None = None
    ) -> tuple[ReportCatalog, dict[str, str]]:
        result = (
            result if result is not None else ReportCatalog(target=target_key, checked_at=datetime.now(UTC))
        )
        names: dict[str, str] = {}

        def validate(body: dict) -> None:
            if not isinstance(body.get("metrics"), list):
                raise ValueError("Catalog structure mismatch.")

        body = await self._read(
            target, ("usagereports",), "serveradmin/usagereports", token, result, validate
        )
        if body is None:
            return result, names
        if len(body["metrics"]) > self.MAX_REPORTS:
            result.limitations.append("Only the first 100 report definitions were inspected.")
        for item in body["metrics"][: self.MAX_REPORTS]:
            name = report_name(item.get("reportname")) if isinstance(item, dict) else None
            if name is None:
                result.limitations.append("An unusable report identifier was omitted.")
                continue
            projected = descriptor(item, target_key)
            if projected.report_ref in names:
                result.limitations.append("A repeated report identifier was omitted.")
                continue
            names[projected.report_ref] = name
            result.reports.append(projected)
        result.complete = not result.limitations
        return result, names

    async def _read(
        self,
        target: TrustedTarget,
        segments: tuple[str, ...],
        template: str,
        token: SecretStr,
        result: ReportCatalog | UsageReportResult,
        validate: Callable[[dict], None],
        params: dict | None = None,
    ) -> dict | None:
        checked_at = datetime.now(UTC)
        try:
            response = await self._client.read(
                target, segments, template, token=token, params=params, validate=validate
            )
        except SharingError as error:
            result.observations.append(
                Observation(
                    source=template,
                    checked_at=checked_at,
                    availability="unavailable",
                    failure=error.code,
                    http_status=getattr(error, "http_status", None),
                    arcgis_code=getattr(error, "arcgis_code", None),
                    duration_ms=getattr(error, "duration_ms", 0),
                    message="The existing usage report could not be read. Check visibility, privileges and source configuration.",
                )
            )
            return None
        result.observations.append(
            Observation(
                source=template,
                checked_at=checked_at,
                http_status=response.http_status,
                duration_ms=response.duration_ms,
                message="An existing usage report resource was read without creating or changing a report.",
            )
        )
        return response.body
