import json
from hashlib import sha256

from fastapi import Request, Response

from app.auth.errors import ConsoleAuthError, invalid_input


def origin_rejected() -> ConsoleAuthError:
    return ConsoleAuthError(403, "ORIGIN_REJECTED", "Requests must come from the configured Console origin.")


class BrowserBoundary:
    """HTTP-facing session rules: the cookie, the configured origin, and bounded JSON bodies."""

    MAX_JSON_BYTES = 8 * 1024
    COOKIE_PATH = "/api"

    def __init__(self, console_origin: str):
        self.origin = console_origin
        self._secure = console_origin.startswith("https://")
        # Distinct origins (for example a fixture and the live Console) cannot share a cookie.
        self.cookie_name = f"portal_console_session_{sha256(console_origin.encode()).hexdigest()[:12]}"

    def session_id(self, request: Request) -> str | None:
        return request.cookies.get(self.cookie_name) or None

    @staticmethod
    def client_key(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def set_cookie(self, response: Response, session_id: str) -> None:
        # No Max-Age or Expires: a browser-session cookie, never a remembered sign-in.
        # HTTP is accepted only because the Console origin is validated as loopback.
        # `Secure` is therefore off on the default HTTP loopback origin by design:
        # it cannot be set on plain HTTP, and loopback traffic is not visible to
        # other hosts. If non-loopback serving is ever allowed, it must require
        # HTTPS and set `Secure` (consider the `__Host-` prefix) first.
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
        if (origin is not None and origin != self.origin) or (
            site is not None and site not in ("same-origin", "none")
        ):
            raise origin_rejected()

    def check_status_read(self, request: Request) -> None:
        self.check_read(request)
        if request.headers.get("x-console-request") != "1":
            raise ConsoleAuthError(403, "CONSOLE_HEADER_REQUIRED", "The Console request header is missing.")

    def check_mutation(self, request: Request) -> None:
        site = request.headers.get("sec-fetch-site")
        if request.headers.get("origin") != self.origin or (site is not None and site != "same-origin"):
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
