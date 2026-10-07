import asyncio
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import SecretStr


class SharingError(Exception):
    """A safe failure description; external response bodies are never exposed."""

    def __init__(self, code: str, message: str, status: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def safe_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 4096:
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


class SharingClient:
    MAX_RESPONSE_BYTES = 2 * 1024 * 1024

    def __init__(self, http: httpx.AsyncClient, portal_url: str, token: SecretStr | None = None):
        self._http = http
        self.portal_url = portal_url
        self._token = token
        self._gate = asyncio.Semaphore(4)

    @property
    def scope(self) -> str:
        return "Configured Portal identity" if self._token else "Anonymous Portal visibility"

    async def search(self, query: str, start: int, num: int) -> dict:
        return await self._read(
            "search", {"q": query, "start": start, "num": num, "sortField": "modified", "sortOrder": "desc"}
        )

    async def item(self, item_id: str) -> dict:
        return await self._read(f"content/items/{item_id}")

    async def data(self, item_id: str) -> dict | list | None:
        return await self._read(f"content/items/{item_id}/data", object_required=False)

    async def _read(self, path: str, params: dict | None = None, object_required: bool = True):
        headers = {"Accept": "application/json"}
        if self._token:
            headers["X-Esri-Authorization"] = f"Bearer {self._token.get_secret_value()}"
        try:
            async with (
                self._gate,
                self._http.stream(
                    "GET",
                    f"{self.portal_url}/sharing/rest/{path}",
                    params={"f": "json", **(params or {})},
                    headers=headers,
                ) as response,
            ):
                if response.status_code in (401, 403, 404):
                    raise SharingError(
                        "NOT_VISIBLE", "The item or operation is not visible to the Console identity.", 404
                    )
                if response.status_code != 200:
                    raise SharingError("HTTP_RESPONSE", "Portal did not return the expected response.")
                chunks = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(chunks) + len(chunk) > self.MAX_RESPONSE_BYTES:
                        raise SharingError(
                            "RESPONSE_LIMIT", "Portal response exceeded the 2 MB inspection limit."
                        )
                    chunks.extend(chunk)
                try:
                    body = httpx.Response(200, content=bytes(chunks)).json()
                except (ValueError, UnicodeError):
                    raise SharingError(
                        "INVALID_RESPONSE", "Portal returned an unexpected JSON response."
                    ) from None
        except httpx.TimeoutException:
            raise SharingError(
                "TIMEOUT", "The Portal request timed out. Check connectivity and retry.", 504
            ) from None
        except httpx.RequestError:
            raise SharingError(
                "CONNECTION", "A verified Portal connection could not be established.", 503
            ) from None
        if isinstance(body, dict) and "error" in body:
            error = body["error"]
            code = error.get("code") if isinstance(error, dict) else None
            message = "ArcGIS rejected the request; check the configured identity and item visibility."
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
        return body
