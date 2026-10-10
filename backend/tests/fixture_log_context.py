"""Opt-in synthetic Server hour context through the actual native log reader.

CONSOLE_FIXTURE_LOG_CONTEXT=true also enables the existing private comparison
seed. It never resets history and is only read by this local test composition.
The latest completed hour includes an inclusive upper-boundary record, so the
production half-open projection must show incomplete coverage. Week three has
one acquired record beside an unknown retained usage hour; other hours are empty.
"""

import json
import os
from datetime import UTC, datetime, timedelta

import httpx

from tests import fixture_usage_comparison
from tests.fixture_usage_comparison import COMPARISON_RESOURCE
from tests.inventory_fixture import SERVER

LOG_CONTEXT_FIXTURE_LABEL = "Synthetic Server logs-for-hour context — fresh bounded fixture evidence"


def log_context_enabled() -> bool:
    return os.environ.get("CONSOLE_FIXTURE_LOG_CONTEXT") == "true"


def log_context_response(request: httpx.Request) -> httpx.Response | None:
    """Only the exact configured synthetic Server and fixed native hour query."""
    base = str(request.url.copy_with(path="/arcgis/admin", query=None, fragment=None))
    if (
        not log_context_enabled()
        or base != SERVER["admin_url"]
        or request.url.path != "/arcgis/admin/logs/query"
    ):
        return None
    params = dict(request.url.params)
    if (
        request.method != "GET"
        or set(params) != {"f", "startTime", "endTime", "level", "filterType", "filter", "pageSize"}
        or params["f"] != "json"
        or params["level"] != "WARNING"
        or params["filterType"] != "json"
        or params["pageSize"] != "200"
    ):
        return None
    try:
        if json.loads(params["filter"]) != {"machines": "*", "services": "*"}:
            return None
        start = datetime.fromtimestamp(int(params["endTime"]) / 1000, UTC)
        end = datetime.fromtimestamp(int(params["startTime"]) / 1000, UTC)
    except (ValueError, TypeError, OverflowError, OSError):
        return None
    if start.minute or start.second or start.microsecond or end != start + timedelta(hours=1):
        return None
    if request.headers.get("X-Esri-Authorization") != "Bearer synthetic-server-fixture" or bool(
        request.headers.get("cookie")
    ):
        return httpx.Response(200, json={"error": {"code": 498, "message": "Synthetic scoped refusal"}})
    latest = fixture_usage_comparison.completed_hour_start()
    if start == latest:
        entries = [
            (end, "WARNING", 7203, 100),
            (start + timedelta(minutes=45), "SEVERE", 7202, 250),
            (start + timedelta(minutes=15), "WARNING", 7201, 0),
        ]
    elif start == latest - timedelta(weeks=3):
        entries = [(start + timedelta(minutes=20), "WARNING", 7210, 0)]
    else:
        entries = []
    return httpx.Response(
        200,
        json={
            "logMessages": [
                {
                    "time": int(at.timestamp() * 1000),
                    "type": level,
                    "code": code,
                    "source": COMPARISON_RESOURCE.removeprefix("services/"),
                    "machine": "synthetic-context-private-machine",
                    "requestID": f"synthetic-context-private-request-{code}",
                    "elapsed": elapsed,
                    "message": "Synthetic timeout context private-original-payload",
                }
                for at, level, code, elapsed in entries
            ],
            "hasMore": False,
        },
    )
