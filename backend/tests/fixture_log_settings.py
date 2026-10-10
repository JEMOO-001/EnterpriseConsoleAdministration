"""Fixed synthetic settings replies; the production projection still owns every public field."""

import httpx

from tests.inventory_fixture import SERVER

LOG_SETTINGS_FIXTURE_LABEL = "Synthetic current logging settings — no live Portal or Server data"
PRIVATE_SETTINGS = "synthetic-private-settings-directory-payload"
PORTAL_ENDPOINT = "https://fixture.test/portal/portaladmin/logs/settings"
SERVER_ENDPOINT = SERVER["admin_url"] + "/logs/settings"


def log_settings_response(request: httpx.Request) -> httpx.Response | None:
    endpoint = str(request.url.copy_with(query=None, fragment=None))
    if endpoint not in (PORTAL_ENDPOINT, SERVER_ENDPOINT):
        return None
    if request.method != "GET" or list(request.url.params.multi_items()) != [("f", "json")]:
        return httpx.Response(200, json={"error": {"code": 400, "message": "Synthetic fixed-read refusal"}})
    portal = endpoint == PORTAL_ENDPOINT
    credential = "synthetic-fixture-owner" if portal else "synthetic-server-fixture"
    if request.headers.get("X-Esri-Authorization") != "Bearer " + credential or request.headers.get("cookie"):
        return httpx.Response(
            200,
            json={
                "error": {"code": 403, "message": "Synthetic settings permission refusal " + PRIVATE_SETTINGS}
            },
        )
    settings = {
        "logLevel": "OFF" if portal else "WARNING",
        "logDir": "D:/" + PRIVATE_SETTINGS,
        "rawPrivateMetadata": PRIVATE_SETTINGS,
    }
    if portal:
        settings["maxLogFileAge"] = 0
        # Server-only data must be ignored when returned by this Portal fixture.
        settings["maxErrorReportsCount"] = 123
    else:
        # Keep one native missing field visible rather than substituting a default.
        settings["maxErrorReportsCount"] = 0
    return httpx.Response(200, json={"settings": settings, "rawPrivateMetadata": PRIVATE_SETTINGS})
