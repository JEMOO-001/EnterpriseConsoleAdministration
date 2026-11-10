import asyncio
import json
import math
from collections.abc import Awaitable, Callable
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import SecretStr

from app.clients.endpoints import sharing_endpoint
from app.clients.observer import RequestObserver, arcgis_error_code, unobserved


class SharingError(Exception):
    """A safe failure description; external response bodies are never exposed."""

    def __init__(self, code: str, message: str, status: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class PortalAuthenticationError(Exception):
    """A browser session credential ended or was rejected; deliberately not a SharingError,
    so visibility handlers cannot report it as missing metadata."""

    code = "SESSION_EXPIRED"
    message = "The Portal session has ended. Sign in again or continue anonymously."


class SessionCredential(Protocol):
    def token(self) -> SecretStr:
        """Return the live session token or raise PortalAuthenticationError."""

    def reject(self) -> None:
        """Invalidate the owning session after Portal rejected its token."""


def scalar_text(value: str) -> bool:
    """A projected native string must be encodable as UTF-8. JSON escapes can carry lone
    surrogates; valid escaped pairs have already become one scalar during JSON decoding."""
    return not any(0xD800 <= ord(char) <= 0xDFFF for char in value)


def safe_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 4096 or not scalar_text(value):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in ("https", "http") or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    except ValueError:
        return None


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate native JSON property.")
        result[key] = value
    return result


def _nonfinite_constant(value: str) -> object:
    raise ValueError("Non-JSON numeric constant.")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Nonfinite native number.")
    return number


async def read_json(response: httpx.Response, limit: int, *, strict: bool = False) -> object:
    """Read a bounded JSON body; the body itself never appears in raised errors."""
    chunks = bytearray()
    async for chunk in response.aiter_bytes():
        if len(chunks) + len(chunk) > limit:
            raise SharingError("RESPONSE_LIMIT", "Portal response exceeded the inspection size limit.")
        chunks.extend(chunk)
    try:
        if strict:
            return json.loads(
                bytes(chunks).decode("utf-8"),
                object_pairs_hook=_unique_object,
                parse_constant=_nonfinite_constant,
                parse_float=_finite_float,
            )
        return json.loads(bytes(chunks))
    except (ValueError, UnicodeError):
        raise SharingError("INVALID_RESPONSE", "Portal returned an unexpected JSON response.") from None


class SharingClient:
    MAX_RESPONSE_BYTES = 2 * 1024 * 1024

    def __init__(
        self,
        http: httpx.AsyncClient,
        portal_url: str,
        token: SecretStr | None = None,
        *,
        session: SessionCredential | None = None,
        referer: str | None = None,
        scope_name: str | None = None,
        gate: asyncio.Semaphore | None = None,
        observer: RequestObserver | None = None,
        transport_trace: Callable[[str, object], Awaitable[None]] | None = None,
    ):
        self._http = http
        self.portal_url = portal_url
        self._token = token
        self._session = session
        self._referer = referer
        self._scope_name = scope_name
        self._gate = gate or asyncio.Semaphore(4)
        self._observer = observer
        self._transport_trace = transport_trace

    @property
    def scope(self) -> str:
        if self._scope_name:
            return self._scope_name
        return "Configured Portal identity" if self._token else "Anonymous Portal visibility"

    async def search(
        self, query: str, start: int, num: int, *, sort_field: str = "modified", sort_order: str = "desc"
    ) -> dict:
        return await self.read(
            "search",
            {"q": query, "start": start, "num": num, "sortField": sort_field, "sortOrder": sort_order},
        )

    async def item(self, item_id: str) -> dict:
        return await self.read(f"content/items/{item_id}")

    async def data(self, item_id: str) -> dict | list | None:
        return await self.read(f"content/items/{item_id}/data", object_required=False)

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        token = self._session.token() if self._session else self._token
        if token:
            headers["X-Esri-Authorization"] = f"Bearer {token.get_secret_value()}"
        if self._referer:
            headers["Referer"] = self._referer
        return headers

    def _reject_session(self):
        self._session.reject()
        raise PortalAuthenticationError()

    def confirm_session(self) -> None:
        """Raise PortalAuthenticationError if the browser session has ended; other identities pass."""
        if self._session:
            self._session.token()

    async def read(
        self,
        path: str,
        params: dict | None = None,
        object_required: bool = True,
        *,
        response_validator: Callable[[object], None] | None = None,
    ):
        """GET one Sharing API path; callers pre-encode any user-supplied path segment."""
        endpoint, target = sharing_endpoint(path)
        observe = self._observer.request if self._observer else unobserved
        try:
            # The observer records the step before waiting for the shared request slot, so its
            # storage writes never hold a slot; a step's duration includes any wait for one.
            async with observe("GET", endpoint, target) as span, self._gate:
                headers = self._headers()
                span.exchange_started = True
                async with self._http.stream(
                    "GET",
                    f"{self.portal_url}/sharing/rest" + (f"/{path}" if path else ""),
                    params={"f": "json", **(params or {})},
                    headers=headers,
                    **({"extensions": {"trace": self._transport_trace}} if self._transport_trace else {}),
                ) as response:
                    span.http_status = response.status_code
                    if response.status_code in (401, 498, 499) and self._session:
                        self._reject_session()
                    if response.status_code in (401, 403, 404):
                        raise SharingError(
                            "NOT_VISIBLE",
                            "The requested Portal resource or operation is not visible to the Console identity.",
                            404,
                        )
                    if response.status_code != 200:
                        raise SharingError("HTTP_RESPONSE", "Portal did not return the expected response.")
                    body = await read_json(response, self.MAX_RESPONSE_BYTES)
                if isinstance(body, dict) and "error" in body:
                    span.arcgis_code, span.failure = arcgis_error_code(body), "ARCGIS_ERROR"
                    error = body["error"]
                    code = error.get("code") if isinstance(error, dict) else None
                    if self._session and code in (498, 499):
                        self._reject_session()
                    message = (
                        "ArcGIS rejected the request; check the Console identity and resource visibility."
                    )
                    raise SharingError(
                        "NOT_VISIBLE" if code in (400, 401, 403, 498, 499) else "ARCGIS_ERROR",
                        message,
                        404 if code in (400, 401, 403) else 502,
                    )
                if object_required and not isinstance(body, dict):
                    raise SharingError("INVALID_RESPONSE", "Portal returned an unexpected object structure.")
                if not object_required and body is not None and not isinstance(body, (dict, list)):
                    raise SharingError(
                        "INVALID_RESPONSE", "This item does not contain inspectable JSON configuration."
                    )
                if response_validator is not None:
                    response_validator(body)
        except httpx.TimeoutException:
            raise SharingError(
                "TIMEOUT", "The Portal request timed out. Check connectivity and retry.", 504
            ) from None
        except httpx.RequestError:
            raise SharingError(
                "CONNECTION", "A verified Portal connection could not be established.", 503
            ) from None
        # A response that arrives after sign-out or expiry is not returned to the browser.
        self.confirm_session()
        return body
