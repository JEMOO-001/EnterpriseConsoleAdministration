import re
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from time import perf_counter

import httpx

from app.health.models import HealthStatus, ProbeResult


@dataclass(frozen=True)
class ProbeDefinition:
    id: str
    name: str
    path: str
    layer: str


PORTAL_PROBES = (
    ProbeDefinition("portal", "Portal health endpoint", "portaladmin/healthCheck", "Platform"),
    ProbeDefinition("sharing", "Sharing API", "sharing/rest/info", "Platform"),
)


class PortalClient:
    """Read-only probes against a fixed, server-configured Portal origin."""

    def __init__(self, client: httpx.AsyncClient, portal_url: str, slow_threshold_ms: int):
        self._client = client
        self._portal_url = portal_url
        self._slow_threshold_ms = slow_threshold_ms

    async def probe(self, definition: ProbeDefinition) -> ProbeResult:
        started = perf_counter()
        endpoint = f"{self._portal_url}/{definition.path}"
        fields = {
            "id": definition.id,
            "name": definition.name,
            "layer": definition.layer,
            "endpoint": endpoint,
            "checked_at": datetime.now(UTC),
        }
        try:
            response = await self._client.get(endpoint, params={"f": "json"})
        except httpx.TimeoutException:
            return self._failure(
                fields,
                started,
                "TIMEOUT",
                "The check timed out.",
                "Check connectivity from the Console host and try again.",
            )
        except httpx.RequestError:
            return self._failure(
                fields,
                started,
                "CONNECTION",
                "The Console could not establish a verified connection.",
                "Check DNS, routing, proxy settings, and the trusted certificate chain on this host.",
            )

        duration_ms = round((perf_counter() - started) * 1000)
        fields.update(duration_ms=duration_ms, http_status=response.status_code)
        if response.status_code in (401, 403):
            return ProbeResult(
                **fields,
                status=HealthStatus.UNKNOWN,
                error_class="PERMISSION",
                message="This endpoint requires additional access.",
                next_step="Check Web Adaptor access rules and configure authenticated monitoring in the next increment.",
            )
        if response.status_code >= 500:
            return ProbeResult(
                **fields,
                status=HealthStatus.DOWN,
                error_class="HTTP_SERVER",
                message="The endpoint returned a server error.",
                next_step="Inspect Portal and gateway logs; this check cannot identify the failing machine.",
            )
        if response.status_code != 200:
            return ProbeResult(
                **fields,
                status=HealthStatus.UNKNOWN,
                error_class="HTTP_RESPONSE",
                message="The endpoint did not return the expected response.",
                next_step="Verify the endpoint path and Web Adaptor rules. Redirects are not followed.",
            )
        try:
            body = response.json()
        except ValueError:
            return ProbeResult(
                **fields,
                status=HealthStatus.UNKNOWN,
                error_class="INVALID_RESPONSE",
                message="The endpoint returned a non-JSON response.",
                next_step="Check for a sign-in page or proxy response at this endpoint.",
            )
        if not isinstance(body, dict):
            return ProbeResult(
                **fields,
                status=HealthStatus.UNKNOWN,
                error_class="INVALID_RESPONSE",
                message="The JSON response does not match the expected Portal structure.",
            )
        if "error" in body:
            error = body.get("error")
            code = error.get("code") if isinstance(error, dict) else None
            return ProbeResult(
                **fields,
                status=HealthStatus.UNKNOWN,
                error_class="AUTH_REQUIRED" if code in (498, 499, 401, 403) else "ARCGIS_ERROR",
                message="ArcGIS returned an error inside the response.",
                next_step="Review endpoint permissions and Portal logs. HTTP 200 alone does not establish health.",
            )
        if definition.id == "portal" and body.get("status") != "success":
            return ProbeResult(
                **fields,
                status=HealthStatus.UNKNOWN,
                error_class="UNEXPECTED_STATUS",
                message="Portal did not provide the expected success status.",
                next_step="Inspect the Portal health endpoint and machine logs.",
            )
        if definition.id == "sharing" and not self._valid_sharing_info(body):
            return ProbeResult(
                **fields,
                status=HealthStatus.UNKNOWN,
                error_class="INVALID_RESPONSE",
                message="The response does not contain valid Sharing API information.",
            )
        slow = duration_ms >= self._slow_threshold_ms
        return ProbeResult(
            **fields,
            status=HealthStatus.DEGRADED if slow else HealthStatus.HEALTHY,
            message="The endpoint responded successfully, above the configured response-time threshold."
            if slow
            else "The endpoint returned the expected Portal response.",
            next_step="Compare repeated timings before attributing a performance cause." if slow else None,
        )

    @staticmethod
    def _valid_sharing_info(body: dict) -> bool:
        auth_info = body.get("authInfo")
        if "authInfo" in body and (
            not isinstance(auth_info, dict) or not isinstance(auth_info.get("isTokenBasedSecurity"), bool)
        ):
            return False
        version = body.get("currentVersion")
        if "currentVersion" in body:
            valid_number = type(version) in (int, float) and isfinite(version) and version > 0
            valid_string = isinstance(version, str) and re.fullmatch(r"[1-9]\d*(?:\.\d+)*", version)
            if not (valid_number or valid_string):
                return False
        return "authInfo" in body or "currentVersion" in body

    @staticmethod
    def _failure(fields: dict, started: float, error_class: str, message: str, next_step: str) -> ProbeResult:
        return ProbeResult(
            **fields,
            duration_ms=round((perf_counter() - started) * 1000),
            status=HealthStatus.UNKNOWN,
            error_class=error_class,
            message=message,
            next_step=next_step,
        )
