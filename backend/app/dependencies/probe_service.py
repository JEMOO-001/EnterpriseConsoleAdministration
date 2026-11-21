"""Credential-free reachability probe for service addresses in a dependency report.

A dependency report can name a service address with no matching Portal item
— an external service such as World Imagery, or a style file on a CDN.
Leaving those addresses unprobed made the graph say "Not checked" for a
service that answers, which reads like a verdict. This probe checks the
address itself, server-side, so the browser never fetches a third-party
host and no Portal credential ever leaves the Console:

- GET only, no request body, no token, no cookie, no Referer.
- One short timeout; at most two redirects, each re-validated.
- The response body is bounded and never returned: only a fixed sentence
  names the outcome, never raw response text.
- SSRF guard: the host must resolve to public addresses only. Private,
  loopback, link-local and other non-public addresses are never contacted,
  and the address stays Not checked with the reason why.

Verdicts: an address that answers is Responding; one that was contacted
and did not give a usable answer is Blocked, with a visible, actionable
reason; one the probe could not run for at all stays Not checked.

A transport failure is Not checked, not Blocked: when no HTTP response
was ever received the Console cannot tell a down service from its own
network being unable to reach the host — a browser on the same machine
can answer while the backend process cannot, because the backend only
honours proxy settings from its environment, never the operating
system's proxy. Calling that Blocked would paint a reachable public
service red for a Console-side connectivity problem. Blocked is reserved
for a host that was actually contacted and gave a bad answer (an HTTP
error status, or a 200 whose body is not a usable service response), and
for a host that was contacted but did not answer in time.
"""

import asyncio
import ipaddress
import json
import re
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import perf_counter
from typing import Literal
from urllib.parse import urlsplit

import httpx

ProbeOutcome = Literal["responding", "blocked", "not_checked"]

# An ArcGIS REST service endpoint: /rest/services/<name>/<ServerType>[/<layer>].
# Only these get ?f=json; anything else (a style file, a tile JSON) is a plain GET.
_SERVICE_PATH = re.compile(
    r"/(?:Feature|Map|Image|VectorTile|Scene|GeoData|Globe)Server(?:/\d+)?$",
    re.IGNORECASE,
)

MAX_PROBE_BYTES = 256 * 1024
MAX_REDIRECTS = 2

# Fixed reason when the Console itself could not reach the host: the
# service was never contacted, so this is Not checked — and the reason
# must say whose connectivity is suspect, not blame the service.
_CONSOLE_UNREACHABLE = (
    "The Console could not reach this service address from this machine. "
    "Check the Console's network or proxy settings — this does not mean "
    "the service is down."
)


@dataclass(frozen=True)
class ServiceAddressProbeResult:
    outcome: ProbeOutcome
    # Fixed sentence only: never raw response text, never the probed URL.
    reason: str
    http_status: int | None = None
    duration_ms: int | None = None


# The resolver answers "which public addresses does this host resolve to?"
# None means the host could not be resolved, or resolved to an address the
# Console must not contact. Tests inject a stub; production resolves DNS.
Resolver = Callable[[str], Awaitable[list[str] | None]]


async def _resolve_public(host: str) -> list[str] | None:
    """Public addresses for a host, or None when it must not be contacted."""
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        return [host] if literal.is_global else None
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, None, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        return None
    addresses = {info[4][0] for info in infos}
    if not addresses:
        return None
    try:
        parsed = [ipaddress.ip_address(address) for address in addresses]
    except ValueError:
        return None
    return sorted(addresses) if all(address.is_global for address in parsed) else None


class ServiceAddressProbe:
    """Check one service address with a plain GET; no credentials, no body."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        timeout_seconds: float = 5.0,
        resolver: Resolver | None = None,
    ) -> None:
        self._http = http
        self._timeout = timeout_seconds
        self._resolve = resolver or _resolve_public

    async def probe(self, address: str) -> ServiceAddressProbeResult:
        """Probe one address; a probe failure is a result, never an exception."""
        started = perf_counter()
        target = self._target(address)
        if target is None:
            return self._result("not_checked", "Service address is not a valid http or https address.")
        url, params, is_service = target
        host = urlsplit(url).hostname or ""
        status = await self._host_status(host)
        if status != "public":
            return self._result(
                "not_checked",
                "Service address was not checked: it points to a private or internal address."
                if status == "private"
                else "Service address was not checked: its host could not be resolved to a public address.",
                started,
            )
        try:
            return await self._request(url, params, is_service, started)
        except ResponseTooLarge:
            return self._result(
                "blocked",
                "Service address returned a response larger than the probe size limit.",
                started,
            )
        except httpx.ReadTimeout:
            # The host was contacted and did not answer in time: that is a
            # property of the service, so it is Blocked.
            return self._result(
                "blocked",
                "Service address did not answer within the probe time limit. Check the service and try again.",
                started,
            )
        except httpx.TimeoutException:
            # Connect, write and pool timeouts mean the host was never
            # reached: the Console cannot tell a down service from its own
            # network being unable to get out, so this is Not checked.
            return self._result(
                "not_checked",
                _CONSOLE_UNREACHABLE,
                started,
            )
        except httpx.RequestError:
            # No HTTP response was ever received (connection refused,
            # DNS failure at connect time, proxy failure): the service
            # was never contacted, so it is Not checked, not Blocked.
            return self._result(
                "not_checked",
                _CONSOLE_UNREACHABLE,
                started,
            )

    async def _host_status(self, host: str) -> Literal["public", "private", "unresolved"]:
        """Whether a host may be contacted: public, private, or unresolvable.

        A literal private address is rejected here, not by the resolver: a
        test stub (or any future resolver) must not be able to bypass it.
        The same check guards every redirect hop, not just the first host.
        """
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            literal = None
        if literal is not None:
            return "public" if literal.is_global else "private"
        return "public" if await self._resolve(host) is not None else "unresolved"

    def _result(
        self,
        outcome: ProbeOutcome,
        reason: str,
        started: float | None = None,
        http_status: int | None = None,
    ) -> ServiceAddressProbeResult:
        duration = round((perf_counter() - started) * 1000) if started is not None else None
        return ServiceAddressProbeResult(
            outcome=outcome, reason=reason, http_status=http_status, duration_ms=duration
        )

    @staticmethod
    def _target(address: str) -> tuple[str, dict[str, str], bool] | None:
        """Validated probe target: (url, query, is ArcGIS service) or None.

        The query and fragment are dropped: the probe checks the address
        itself, and a query could carry a token that must not be sent to
        an external host. A service URL gets ?f=json so the answer is
        structured; anything else is a plain GET.
        """
        if not isinstance(address, str) or not address or len(address) > 2048:
            return None
        try:
            parsed = urlsplit(address.strip())
        except ValueError:
            return None
        if parsed.scheme not in ("http", "https"):
            return None
        if not parsed.hostname or parsed.username or parsed.password:
            return None
        path = parsed.path or "/"
        url = f"{parsed.scheme}://{parsed.netloc}{path}"
        is_service = _SERVICE_PATH.search(path) is not None
        return url, {"f": "json"} if is_service else {}, is_service

    async def _request(
        self, url: str, params: dict[str, str], is_service: bool, started: float
    ) -> ServiceAddressProbeResult:
        """GET with at most two redirects, each re-validated as public."""
        current_url, current_params, current_is_service = url, params, is_service
        for _ in range(MAX_REDIRECTS + 1):
            async with self._http.stream(
                "GET", current_url, params=current_params, timeout=self._timeout, follow_redirects=False
            ) as response:
                status = response.status_code
                if status in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if location is None:
                        return self._result(
                            "blocked",
                            "Service address returned a redirect without a destination.",
                            started,
                            status,
                        )
                    nxt = self._target(location)
                    if nxt is None:
                        return self._result(
                            "not_checked",
                            "Service address redirected to an address the Console does not check.",
                            started,
                            status,
                        )
                    host = urlsplit(nxt[0]).hostname or ""
                    if await self._host_status(host) != "public":
                        return self._result(
                            "not_checked",
                            "Service address redirected to a host that could not be resolved to a public address.",
                            started,
                            status,
                        )
                    current_url, current_params, current_is_service = nxt
                    continue
                content = await self._read(response) if status == 200 else b""
                return self._verdict(status, content, current_is_service, started)
        return self._result(
            "blocked",
            "Service address redirected too many times.",
            started,
        )

    async def _read(self, response: httpx.Response) -> bytes:
        """Bounded body; the body itself is never returned or logged."""
        content = bytearray()
        async for chunk in response.aiter_bytes():
            if len(content) + len(chunk) > MAX_PROBE_BYTES:
                raise ResponseTooLarge()
            content.extend(chunk)
        return bytes(content)

    def _verdict(
        self, status: int, content: bytes, is_service: bool, started: float
    ) -> ServiceAddressProbeResult:
        """Map one HTTP exchange to a verdict; the body is evidence, never shown."""
        if status in (401, 403):
            return self._result(
                "blocked",
                "Service address requires sign-in or additional access. The Console checks without credentials.",
                started,
                status,
            )
        if status == 404:
            return self._result(
                "blocked",
                "Service address returned Not found. Check the address and try again.",
                started,
                status,
            )
        if status >= 500:
            return self._result(
                "blocked",
                "Service address returned a server error. Check the service and try again.",
                started,
                status,
            )
        if status != 200:
            return self._result(
                "blocked",
                "Service address did not return the expected response.",
                started,
                status,
            )
        if not is_service:
            return self._result("responding", "Service address answered when checked.", started, status)
        try:
            body = json.loads(content)
        except (ValueError, UnicodeError, RecursionError):
            return self._result(
                "blocked",
                "Service address did not return the expected response.",
                started,
                status,
            )
        if not isinstance(body, dict):
            return self._result(
                "blocked",
                "Service address did not return the expected response.",
                started,
                status,
            )
        if "error" in body:
            return self._result(
                "blocked",
                "Service address returned an error. Check the service and try again.",
                started,
                status,
            )
        return self._result("responding", "Service address answered when checked.", started, status)


class ResponseTooLarge(Exception):
    """Probe body exceeded the size limit; handled as a blocked check."""
