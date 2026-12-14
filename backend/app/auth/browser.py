import json
from hashlib import sha256
from urllib.parse import urlsplit

from fastapi import Request, Response

from app.auth.errors import ConsoleAuthError, invalid_input
from app.core.config import is_local_network_host, is_loopback_host


def origin_rejected() -> ConsoleAuthError:
    return ConsoleAuthError(403, "ORIGIN_REJECTED", "Requests must come from the configured Console origin.")


class BrowserBoundary:
    """HTTP-facing session rules: the cookie, the configured origin, and bounded JSON bodies."""

    MAX_JSON_BYTES = 8 * 1024
    COOKIE_PATH = "/api"

    def __init__(self, console_origin: str, public_origin: str = ""):
        # With a public origin the Console is served for other people over HTTPS: that exact
        # origin is accepted besides the machine's own loopback address, and the cookie is Secure.
        self._public_origin = public_origin
        console_origin = public_origin or console_origin
        self.origin = console_origin
        self._secure = console_origin.startswith("https://")
        # The configured origin stays loopback (see Settings.validate_console_origin).
        # A browser on this machine's local network reaches the Console through the
        # same Vite server on the same scheme and port, so its Origin is the same
        # origin with a local-network host instead of a loopback one; that is
        # accepted too, and nothing else is.
        parsed = urlsplit(console_origin)
        self._origin_scheme = parsed.scheme
        self._origin_port = parsed.port or {"http": 80, "https": 443}[parsed.scheme]
        # Distinct origins (for example a fixture and the live Console) cannot share a cookie.
        self.cookie_name = f"enterprise_console_session_{sha256(console_origin.encode()).hexdigest()[:12]}"

    def _accepts_origin(self, origin: str | None) -> bool:
        """The configured origin, or the same scheme and port on a local-network host."""
        if origin is None:
            return False
        if self._public_origin and origin == self._public_origin:
            return True
        try:
            parsed = urlsplit(origin)
            port = parsed.port
        except ValueError:
            return False
        if parsed.scheme != self._origin_scheme:
            return False
        if (port or {"http": 80, "https": 443}[parsed.scheme]) != self._origin_port:
            return False
        if self._public_origin:
            # Public mode: besides the exact public origin, only this machine's own loopback
            # address (so setup can still be done here); no other local-network host.
            return bool(parsed.hostname) and is_loopback_host(parsed.hostname)
        return bool(parsed.hostname) and is_local_network_host(parsed.hostname)

    def session_id(self, request: Request) -> str | None:
        return request.cookies.get(self.cookie_name) or None

    @staticmethod
    def client_key(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def set_cookie(self, response: Response, session_id: str) -> None:
        # No Max-Age or Expires: a browser-session cookie, never a remembered sign-in.
        # HTTP is accepted because the Console origin is loopback or a local-network
        # address. `Secure` is therefore off on the default HTTP origin by design:
        # it cannot be set on plain HTTP. Loopback traffic is not visible to other
        # hosts, but local-network traffic is visible to other hosts on that network,
        # so use this setup only on a trusted local network and never expose it
        # beyond the LAN (no port-forwarding, no public address).
        response.set_cookie(
            self.cookie_name,
            session_id,
            path=self.COOKIE_PATH,
            httponly=True,
            samesite="strict",
            secure=self._secure,
        )

    def check_read(self, request: Request) -> None:
        origin = request.headers.get("origin")
        site = request.headers.get("sec-fetch-site")
        if (origin is not None and not self._accepts_origin(origin)) or (
            site is not None and site not in ("same-origin", "none")
        ):
            raise origin_rejected()

    def check_status_read(self, request: Request) -> None:
        self.check_read(request)
        if request.headers.get("x-console-request") != "1":
            raise ConsoleAuthError(403, "CONSOLE_HEADER_REQUIRED", "The Console request header is missing.")

    def check_mutation(self, request: Request) -> None:
        site = request.headers.get("sec-fetch-site")
        if not self._accepts_origin(request.headers.get("origin")) or (
            site is not None and site != "same-origin"
        ):
            raise origin_rejected()

    async def read_json(self, request: Request) -> object:
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            raise ConsoleAuthError(415, "UNSUPPORTED_MEDIA_TYPE", "Send the request as JSON.")
        too_large = ConsoleAuthError(413, "REQUEST_TOO_LARGE", "The request body is too large.")
        declared = request.headers.get("content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > self.MAX_JSON_BYTES):
            raise too_large
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > self.MAX_JSON_BYTES:
                raise too_large
            body.extend(chunk)
        try:
            return json.loads(bytes(body))
        except (ValueError, UnicodeError, RecursionError):
            raise invalid_input("The request body is not valid JSON.") from None
