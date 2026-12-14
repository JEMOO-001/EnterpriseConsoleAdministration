import math
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from pydantic import SecretStr

from app.clients.sharing import SharingError, read_json


class PortalSignInError(Exception):
    """A safe sign-in failure; Portal error bodies and details are never carried."""

    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class IssuedToken:
    token: SecretStr
    expires_at: float  # Epoch seconds reported by Portal.


@dataclass(frozen=True)
class PortalIdentity:
    username: str
    full_name: str
    role: str
    org_id: str | None
    # Portal's own list for this person (community/self), so Console access follows Portal.
    privileges: tuple[str, ...] = ()


class PortalAuthClient:
    """Built-in Portal sign-in against the fixed configured origin; never follows redirects."""

    MAX_RESPONSE_BYTES = 256 * 1024
    TOKEN_MINUTES = 60
    MIN_REMAINING_SECONDS = 120

    def __init__(
        self,
        http: httpx.AsyncClient,
        portal_url: str,
        referer: str,
        wall_clock: Callable[[], float] = time.time,
    ):
        self._http = http
        self._portal_url = portal_url
        self._referer = referer
        self._wall_clock = wall_clock
        # Requested Portal token lifetime; Portal may grant less and its expiry is what counts.
        self.token_minutes = self.TOKEN_MINUTES

    async def generate_token(self, username: str, password: SecretStr) -> IssuedToken:
        body = await self._exchange(
            "POST",
            "generateToken",
            data={
                "f": "json",
                "username": username,
                "password": password.get_secret_value(),
                "client": "referer",
                "referer": self._referer,
                "expiration": str(self.token_minutes),
            },
        )
        if "error" in body:
            raise PortalSignInError("INVALID_CREDENTIALS", "Portal did not accept these credentials.", 401)
        token, expires = body.get("token"), body.get("expires")
        if not isinstance(token, str) or not token or len(token) > 4096 or not token.isprintable():
            raise PortalSignInError("INVALID_RESPONSE", "Portal returned an unusable sign-in token.", 502)
        if (
            type(expires) not in (int, float)
            or not math.isfinite(expires)
            or expires / 1000 - self._wall_clock() < self.MIN_REMAINING_SECONDS
        ):
            raise PortalSignInError(
                "INVALID_RESPONSE",
                "Portal returned a token expiry that is missing, past, or inconsistent with this host clock.",
                502,
            )
        if "ssl" in body and not isinstance(body["ssl"], bool):
            raise PortalSignInError(
                "INVALID_RESPONSE", "Portal returned an unexpected sign-in response.", 502
            )
        return IssuedToken(SecretStr(token), expires / 1000)

    async def identity(self, token: SecretStr, expected_username: str) -> PortalIdentity:
        body = await self._exchange(
            "GET",
            "community/self",
            params={"f": "json"},
            headers={"X-Esri-Authorization": f"Bearer {token.get_secret_value()}"},
        )
        unverified = PortalSignInError(
            "IDENTITY_UNVERIFIED", "Portal did not confirm an enabled identity for this sign-in.", 401
        )
        username, full_name, role = body.get("username"), body.get("fullName", ""), body.get("role")
        org_id = body.get("orgId")
        if (
            "error" in body
            or body.get("disabled", False) is not False
            or not isinstance(username, str)
            or not 0 < len(username) <= 128
            or username.casefold() != expected_username.casefold()
            or not isinstance(full_name, str)
            or not isinstance(role, str)
            or not 0 < len(role) <= 64
            or (org_id is not None and (not isinstance(org_id, str) or len(org_id) > 64))
        ):
            raise unverified
        reported = body.get("privileges")
        privileges = (
            tuple(name for name in reported[:2000] if isinstance(name, str) and 0 < len(name) <= 128)
            if isinstance(reported, list)
            else ()
        )
        return PortalIdentity(username, full_name[:256], role, org_id, privileges)

    async def _exchange(self, method: str, path: str, **request) -> dict:
        headers = {"Accept": "application/json", "Referer": self._referer, **request.pop("headers", {})}
        try:
            async with self._http.stream(
                method, f"{self._portal_url}/sharing/rest/{path}", headers=headers, **request
            ) as response:
                if response.status_code != 200:
                    raise PortalSignInError(
                        "HTTP_RESPONSE",
                        "Portal built-in sign-in is not available at the configured endpoint.",
                        502,
                    )
                body = await read_json(response, self.MAX_RESPONSE_BYTES)
        except httpx.TimeoutException:
            raise PortalSignInError(
                "TIMEOUT", "Portal sign-in timed out. Check connectivity and retry.", 504
            ) from None
        except httpx.RequestError:
            raise PortalSignInError(
                "CONNECTION", "A verified Portal connection could not be established.", 503
            ) from None
        except SharingError:
            raise PortalSignInError(
                "INVALID_RESPONSE", "Portal returned an unexpected sign-in response.", 502
            ) from None
        if not isinstance(body, dict):
            raise PortalSignInError(
                "INVALID_RESPONSE", "Portal returned an unexpected sign-in response.", 502
            )
        return body
