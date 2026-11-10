"""Opt-in synthetic native logging state; never routes requests to a real environment."""

from datetime import UTC, datetime
from typing import Literal
from urllib.parse import parse_qs

import httpx

from tests.fixture_log_settings import PORTAL_ENDPOINT, PRIVATE_SETTINGS, SERVER_ENDPOINT
from tests.inventory_fixture import SERVER

LOG_DEBUG_FIXTURE_LABEL = "Synthetic temporary logging — no live Portal or Server changes"
PORTAL = "https://fixture.test/portal"
RECOVERY_USERNAME = "fixture-log-recovery"
RECOVERY_TOKEN = "synthetic-log-debug-recovery"
RECOVERY_SERVER_TOKEN = "synthetic-log-debug-recovery-server"
ORIGINAL_TOKEN = "synthetic-fixture-owner"
ORIGINAL_SERVER_TOKEN = "synthetic-server-fixture"
DIRECTORY = "D:/" + PRIVATE_SETTINGS
EXPIRES_AT = datetime(2099, 1, 1, tzinfo=UTC)
INITIAL_LEVELS = {"Portal": "OFF", SERVER["key"]: "WARNING"}


class FixtureLogDebug:
    """Fixed peers for the real logging workflow, including one unknown original POST."""

    label = LOG_DEBUG_FIXTURE_LABEL

    def __init__(self, enabled: bool, outcome: Literal["reported", "timeout"] = "reported"):
        if outcome not in ("reported", "timeout"):
            raise ValueError("Unknown synthetic temporary logging outcome.")
        self.enabled, self.outcome = enabled, outcome
        self.requests: list[httpx.Request] = []
        self.native = {
            source: {
                "logLevel": level,
                "logDir": DIRECTORY,
                "maxLogFileAge": 0,
                **({} if source == "Portal" else {"maxErrorReportsCount": 0}),
            }
            for source, level in INITIAL_LEVELS.items()
        }
        self._timed_out = False

    def configuration(self) -> dict:
        return {
            "log_debug_enabled": self.enabled,
            "log_debug_recovery_worker_enabled": self.enabled,
            "log_debug_grants": [
                {"portal_url": PORTAL, "username": "fixture-owner", "source": source}
                for source in INITIAL_LEVELS
            ]
            if self.enabled
            else [],
            "log_debug_recovery": {
                "username": RECOVERY_USERNAME,
                "token": RECOVERY_TOKEN,
                "expires_at": EXPIRES_AT,
                "sources": list(INITIAL_LEVELS),
            }
            if self.enabled
            else None,
        }

    @staticmethod
    def _refused() -> httpx.Response:
        return httpx.Response(
            200, json={"error": {"code": 403, "message": "Synthetic fixed logging refusal"}}
        )

    @staticmethod
    def _read(request: httpx.Request, token: str | None) -> bool:
        return (
            request.method == "GET"
            and list(request.url.params.multi_items()) == [("f", "json")]
            and not request.url.fragment
            and not request.headers.get("cookie")
            and not request.headers.get("authorization")
            and request.headers.get("x-esri-authorization") == ("Bearer " + token if token else None)
        )

    def response(self, request: httpx.Request) -> httpx.Response | None:
        if not self.enabled:
            return None
        endpoint = str(request.url.copy_with(query=None, fragment=None))
        settings = {PORTAL_ENDPOINT: "Portal", SERVER_ENDPOINT: SERVER["key"]}
        if endpoint in settings:
            self.requests.append(request)
            source = settings[endpoint]
            credentials = (
                (ORIGINAL_TOKEN, RECOVERY_TOKEN)
                if source == "Portal"
                else (ORIGINAL_SERVER_TOKEN, RECOVERY_SERVER_TOKEN)
            )
            if not any(self._read(request, token) for token in credentials):
                return self._refused()
            return httpx.Response(200, json={"settings": self.native[source].copy()})
        if endpoint in {key + "/edit" for key in settings}:
            self.requests.append(request)
            source = settings[endpoint.removesuffix("/edit")]
            try:
                form = parse_qs(request.content.decode("ascii"), keep_blank_values=True)
            except UnicodeDecodeError:
                return self._refused()
            original = ORIGINAL_TOKEN if source == "Portal" else ORIGINAL_SERVER_TOKEN
            recovery = RECOVERY_TOKEN if source == "Portal" else RECOVERY_SERVER_TOKEN
            token = form.get("token", [None])[0]
            level = "FINE" if token == original else INITIAL_LEVELS[source]
            expected = {
                "f": ["json"],
                "token": [token],
                "logLevel": [level],
                "logDir": [DIRECTORY],
                "maxLogFileAge": ["0"],
                **({} if source == "Portal" else {"maxErrorReportsCount": ["0"]}),
            }
            if (
                request.method != "POST"
                or request.url.params
                or request.url.fragment
                or request.headers.get("cookie")
                or request.headers.get("authorization")
                or request.headers.get("x-esri-authorization")
                or token not in (original, recovery)
                or form != expected
            ):
                return self._refused()
            self.native[source]["logLevel"] = level
            if token == original and self.outcome == "timeout" and not self._timed_out:
                self._timed_out = True
                raise httpx.ReadTimeout("Synthetic response lost after fixed edit", request=request)
            return httpx.Response(200, json={"status": "success"})
        if (
            endpoint == PORTAL + "/sharing/rest/community/self"
            and request.headers.get("x-esri-authorization") == "Bearer " + RECOVERY_TOKEN
        ):
            self.requests.append(request)
            if not self._read(request, RECOVERY_TOKEN):
                return self._refused()
            return httpx.Response(
                200,
                json={
                    "username": RECOVERY_USERNAME,
                    "role": "org_admin",
                    "disabled": False,
                    "orgId": "fixture-org",
                },
            )
        if endpoint == SERVER["public_url"] + "/rest/info":
            self.requests.append(request)
            if not self._read(request, None):
                return self._refused()
            return httpx.Response(200, json={"owningSystemUrl": PORTAL})
        if endpoint == PORTAL + "/sharing/rest/generateToken":
            try:
                form = parse_qs(request.content.decode("ascii"), keep_blank_values=True)
            except UnicodeDecodeError:
                return self._refused()
            if "serverUrl" not in form:
                return None  # Existing fixture login remains owned by its original handler.
            self.requests.append(request)
            token = form.get("token", [None])[0]
            if (
                request.method != "POST"
                or request.url.params
                or request.url.fragment
                or request.headers.get("cookie")
                or request.headers.get("authorization")
                or request.headers.get("x-esri-authorization")
                or token not in (ORIGINAL_TOKEN, RECOVERY_TOKEN)
                or form != {"f": ["json"], "token": [token], "serverUrl": [SERVER["public_url"]]}
            ):
                return self._refused()
            return httpx.Response(
                200,
                json={
                    "token": RECOVERY_SERVER_TOKEN if token == RECOVERY_TOKEN else ORIGINAL_SERVER_TOKEN,
                    "expires": int(EXPIRES_AT.timestamp() * 1000),
                    "ssl": True,
                },
            )
        return None
