"""Explicit synthetic log/statistics upstream responses for the real Console readers."""

import json
import time

import httpx

from tests.fixture_usage_comparison import (
    COMPARISON_REPORT_NAME,
    comparison_data,
    comparison_definition,
)


def monitoring_response(request: httpx.Request, username: str) -> httpx.Response | None:
    path = request.url.path
    portal = path == "/portal/portaladmin/logs/query"
    server = path.startswith("/arcgis/admin/") and request.url.host == "admin.fixture.test"
    if not portal and not (server and (path.endswith("/logs/query") or "/usagereports" in path)):
        return None
    if portal and username != "fixture-owner":
        return httpx.Response(
            200, json={"error": {"code": 403, "message": "Synthetic permission refusal private-password"}}
        )
    now = int(time.time() * 1000)
    if path.endswith("/logs/query"):
        filters = json.loads(request.url.params.get("filter", "{}"))
        if filters.get("machines") == ["fixture-empty"]:
            return httpx.Response(200, json={"logMessages": [], "hasMore": False})
        source = "PORTAL" if portal else "Maps/Parcels.MapServer"
        return httpx.Response(
            200,
            json={
                "logMessages": [
                    {
                        "time": now - (5 + i) * 60_000,
                        "type": "WARNING" if i < 2 else "SEVERE",
                        "code": 1100 + i,
                        "source": source,
                        "machine": "fixture-private-machine",
                        "requestID": f"fixture-request-{i}",
                        "elapsed": 250 + i * 100,
                        "message": message,
                    }
                    for i, message in enumerate(
                        [
                            "Synthetic request timeout private-query",
                            "Synthetic database deadlock private-user",
                            "Synthetic certificate expiry private-path",
                        ]
                    )
                ],
                "hasMore": False,
            },
        )
    definition = {
        "reportname": "synthetic-existing-report",
        "since": "LAST_DAY",
        "aggregationInterval": 30,
        "queries": [
            {
                "resourceURIs": ["services/Maps/Parcels.MapServer"],
                "metrics": ["RequestCount", "RequestAvgResponseTime", "ServiceRunningInstancesMax"],
            }
        ],
    }
    if path.endswith("/usagereports"):
        return httpx.Response(200, json={"metrics": [definition, comparison_definition()]})
    if path.endswith(f"/usagereports/{COMPARISON_REPORT_NAME}"):
        return httpx.Response(200, json=comparison_definition())
    if path.endswith(f"/usagereports/{COMPARISON_REPORT_NAME}/data"):
        return httpx.Response(200, json=comparison_data())
    if not path.endswith("/data"):
        return httpx.Response(200, json=definition)
    return httpx.Response(
        200,
        json={
            "report": {
                "reportname": definition["reportname"],
                # Stable native UTC half-hour boundaries exercise honest retained buckets.
                "time-slices": [(now // 1_800_000 - (7 - i)) * 1_800_000 for i in range(8)],
                "report-data": [
                    [
                        {
                            "resourceURI": "services/Maps/Parcels.MapServer",
                            "metric-type": metric,
                            "data": values,
                        }
                        for metric, values in [
                            ("RequestCount", [50, 70, 0, None, 90, 180, 130, 100]),
                            ("RequestAvgResponseTime", [0.2, 0.3, None, None, 0.5, 1.2, 0.6, 0.4]),
                            ("ServiceRunningInstancesMax", [1, 2, 1, None, 2, 4, 3, 2]),
                        ]
                    ]
                ],
            }
        },
    )
