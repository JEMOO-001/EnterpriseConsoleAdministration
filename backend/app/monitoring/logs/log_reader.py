"""Progress-safe ArcGIS log paging through the existing verified JSON transport."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.inventory.models import Observation
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_codes import LogCodeSelection, parse_log_codes
from app.monitoring.logs.log_models import LogQuery, LogSourceResult
from app.monitoring.logs.log_projection import log_time, project_log, row_fingerprint


class ArcGISLogReader:
    PAGE_SIZE = 200
    MAX_PAGES = 3
    MAX_SCANNED = 600

    def __init__(self, client: InventoryClient):
        self._client = client

    @staticmethod
    def validate_query(query: LogQuery, portal: bool) -> LogCodeSelection:
        selection = parse_log_codes(query.codes)
        selection.native_codes(portal=portal)
        now = datetime.now(UTC)
        if query.to_time > now + timedelta(minutes=1) or query.from_time < now - timedelta(days=90):
            raise ValueError("Log queries must fall within the last 90 days and cannot be in the future.")
        components = (
            ("SHARING", "PORTAL ADMIN", "PORTAL")
            if portal
            else ("ADMIN", "REST", "SERVER", "SOAP", "DATA STORE")
        )
        if query.component and query.component not in components:
            raise ValueError("The selected component is not supported by this log source.")
        return selection

    async def read(
        self,
        query: LogQuery,
        target_key: str,
        *,
        target: TrustedTarget | None = None,
        token: SecretStr | None = None,
        result: LogSourceResult | None = None,
    ) -> LogSourceResult:
        portal = target is None
        selection = self.validate_query(query, portal)
        # The owner retains this accumulator if its overall deadline expires.
        result = result if result is not None else LogSourceResult(target=target_key)
        template = "portaladmin/logs/query" if portal else "serveradmin/logs/query"
        filters: dict = {}
        if selection.canonical:
            filters["codes"] = selection.native_codes(portal=portal)
        if query.request_id:
            filters["requestIds"] = [query.request_id]
        if portal and query.user:
            filters["users"] = [query.user]
        if portal and query.component in ("SHARING", "PORTAL ADMIN", "PORTAL"):
            filters["source"] = [query.component]
        if not portal:
            filters["machines"] = [query.machine] if query.machine else "*"
            filters["services"] = [query.service] if query.service else "*"
            if query.component in ("ADMIN", "REST", "SERVER", "SOAP", "DATA STORE"):
                filters["component"] = query.component
        params = {
            "startTime": int(query.to_time.timestamp() * 1000),
            "endTime": int(query.from_time.timestamp() * 1000),
            "level": query.level,
            "filterType": "json",
            "filter": json.dumps(filters, separators=(",", ":")),
            "pageSize": self.PAGE_SIZE,
        }
        if portal:
            # Never use Portal aggregation to cause contact to unconfigured federated URLs.
            params["federatedServers"] = ""
        # ArcGIS has no stable per-event identity. Preserve repetitions within a
        # page; remove at most the multiplicity observed at the prior boundary.
        # A collision there is explicitly ambiguous, never complete coverage.
        overlap: Counter[str] = Counter()
        for _ in range(self.MAX_PAGES):
            checked_at = datetime.now(UTC)

            def validate(body: dict) -> None:
                if not isinstance(body.get("logMessages"), list) or type(body.get("hasMore")) is not bool:
                    raise SharingError("INVALID_RESPONSE", "The log response had an unexpected structure.")

            try:
                if portal:
                    response = await self._client.portal_read(
                        ("portaladmin", "logs", "query"), template, params=params, validate=validate
                    )
                else:
                    response = await self._client.read(
                        target, ("logs", "query"), template, token=token, params=params, validate=validate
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
                        message="This log source could not be read. Check visibility, privileges and connection trust.",
                    )
                )
                return result
            body = response.body
            observation = Observation(
                source=template,
                checked_at=checked_at,
                http_status=response.http_status,
                duration_ms=response.duration_ms,
                message="A bounded log page was read; its diagnostic patterns are projected, not original text.",
            )
            result.observations.append(observation)
            rows = body["logMessages"]
            malformed = False
            boundary: Counter[str] = Counter()
            cursor = body.get("endTime")
            for row in rows[: self.PAGE_SIZE]:
                result.scanned += 1
                if (
                    not isinstance(row, dict)
                    or log_time(row.get("time")) is None
                    or row.get("type") not in ("SEVERE", "WARNING", "INFO", "FINE", "VERBOSE", "DEBUG")
                ):
                    malformed = True
                    continue
                if selection.canonical and not selection.matches(row.get("code")):
                    limitation = (
                        "Events with missing, invalid or nonmatching native codes were omitted; "
                        "code-filter coverage is incomplete."
                    )
                    if limitation not in result.limitations:
                        result.limitations.append(limitation)
                    continue
                fingerprint = row_fingerprint(row)
                if type(cursor) is int and row["time"] == cursor:
                    boundary[fingerprint] += 1
                if row["time"] == params["startTime"] and overlap[fingerprint] > 0:
                    overlap[fingerprint] -= 1
                    limitation = (
                        "Identical records at a page boundary may be overlapping or distinct events; "
                        "reported counts omit matched overlap and coverage is uncertain."
                    )
                    if limitation not in result.limitations:
                        result.limitations.append(limitation)
                    continue
                projected = project_log(
                    row,
                    target_key,
                    query,
                    result.scanned,
                    elapsed_unit="unverified" if portal else "ms",
                    native_component_filter="component" in filters,
                )
                if projected is not None:
                    result.logs.append(projected)
            if malformed:
                result.limitations.append(
                    "Malformed timestamps or records were omitted; coverage is incomplete."
                )
            if len(rows) > self.PAGE_SIZE:
                result.limitations.append(
                    "The source exceeded the requested page size; extra records were omitted."
                )
                return result
            if not body["hasMore"]:
                result.complete = not result.limitations
                return result
            if type(cursor) is not int or not params["endTime"] <= cursor < params["startTime"] or not rows:
                observation.failure = "PAGINATION_STOPPED"
                result.limitations.append(
                    "The source's paging cursor did not advance; earlier observations are retained."
                )
                return result
            params["startTime"] = cursor
            overlap = boundary
        result.limitations.append(
            "Log inspection is limited to three pages and 600 scanned records per source."
        )
        return result
