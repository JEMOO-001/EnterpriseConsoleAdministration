"""Real protected routes, sessions, transport observers and temporary durable traces."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import pytest

from app.inventory.registry import InventoryTarget
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.service import MonitoringService
from tests.operations_support import (
    FakePortal,
    browser,
    console,
    ok,
    persisted_text,
    route_outbound,
    sign_in,
    sign_out,
)

SERVER = InventoryTarget(
    key="gis",
    kind="server",
    label="Configured GIS",
    public_url="https://gis.example/server",
    admin_url="https://gis.example/server/admin",
)


def window(**values):
    now = datetime.now(UTC) - timedelta(seconds=2)
    return {"from_time": (now - timedelta(hours=1)).isoformat(), "to_time": now.isoformat(), **values}


def log_page(**values):
    row = {
        "time": int((datetime.now(UTC) - timedelta(minutes=5)).timestamp() * 1000),
        "type": "WARNING",
        "source": "PORTAL",
        "code": 123,
        "message": "timeout private-password alice 10.0.0.1 query=secret",
        "machine": "private-machine",
        "requestID": "private-request",
        "elapsed": 40,
    }
    return {"logMessages": [row], "hasMore": False, **values}


@pytest.fixture
def portal(monkeypatch):
    portal = FakePortal()
    portal.overrides["portaladmin/logs/query"] = lambda _: ok(log_page())
    portal.overrides["sharing/rest/portals/self"] = lambda _: ok({"id": "org1"})
    portal.overrides["sharing/rest/portals/org1/servers"] = lambda _: ok(
        {"servers": [{"id": "server1", "url": SERVER.public_url, "adminUrl": SERVER.admin_url}]}
    )

    def credentials(request):
        form = parse_qs(request.content.decode())
        if "serverUrl" not in form:
            return portal.default(request)
        assert form["serverUrl"] == [SERVER.public_url]
        return ok(
            {"token": "separate-server-credential", "ssl": True, "expires": int((time.time() + 3600) * 1000)}
        )

    portal.overrides["sharing/rest/generateToken"] = credentials
    portal.overrides["/server/admin/logs/query"] = lambda _: ok(log_page())
    report = {
        "reportname": "private-report-name",
        "since": "LAST_DAY",
        "aggregationInterval": 30,
        "queries": [
            {
                "resourceURIs": ["services/private.MapServer"],
                "metrics": ["RequestCount", "RequestAvgResponseTime"],
            }
        ],
    }
    portal.overrides["/server/admin/usagereports"] = lambda _: ok({"metrics": [report]})
    portal.overrides["/server/admin/usagereports/private-report-name"] = lambda _: ok(report)
    portal.overrides["/server/admin/usagereports/private-report-name/data"] = lambda _: ok(
        {
            "report": {
                "reportname": report["reportname"],
                "time-slices": [int(time.time() * 1000)],
                "report-data": [
                    [
                        {
                            "resourceURI": "services/private.MapServer",
                            "metric-type": "RequestCount",
                            "data": [None],
                        },
                        {
                            "resourceURI": "services/private.MapServer",
                            "metric-type": "RequestAvgResponseTime",
                            "data": [0.25],
                        },
                    ]
                ],
            }
        }
    )
    route_outbound(monkeypatch, portal)
    return portal


@pytest.mark.parametrize(
    "path,params",
    [
        ("/api/monitoring/sources", {}),
        ("/api/logs", window()),
        ("/api/monitoring/reports", {"source": "gis"}),
        ("/api/monitoring/report", {"source": "gis", "report_ref": "report-" + "a" * 16}),
    ],
)
def test_monitoring_requires_sign_in_before_any_contact(portal, path, params):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            response = await client.get(path, params=params)
            assert response.status_code == 403
            assert portal.calls == []

    asyncio.run(run())


def test_sources_are_configuration_not_discovered_or_verified_trust(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            count = len(portal.calls)
            response = await client.get("/api/monitoring/sources")
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            assert [(r["key"], r["trust"]) for r in response.json()] == [
                ("Portal", "configured"),
                ("gis", "registration_unverified"),
                ("Console", "configured"),
            ]
            assert len(portal.calls) == count
            assert "https://gis.example" not in response.text

    asyncio.run(run())


def test_portal_logs_are_private_with_actual_trace_and_safe_patterns(portal, isolated_operation_storage):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/logs", params=window())
            assert response.status_code == 200
            body = response.json()
            assert body["result"]["complete"]
            assert body["patterns"][0]["count"] == 1 and body["patterns"][0]["pattern"] == "timeout"
            assert body["result"]["logs"][0]["elapsed_unit"] == "unverified"
            request = portal.sent("portaladmin/logs/query")[0]
            assert request.url.params["federatedServers"] == ""
            detail = (await client.get("/api/traces/" + response.headers["x-console-trace-id"])).json()
            assert len(detail["steps"]) == 1
            step = detail["steps"][0]
            assert step["name"] == "Query Portal logs" and step["http_status"] == 200
            private = response.text + persisted_text(isolated_operation_storage)
            for text in (
                "private-password",
                "private-machine",
                "private-request",
                "10.0.0.1",
                "query=secret",
            ):
                assert text not in private
            async with browser(app) as bob:
                await sign_in(bob, "bob")
                assert (
                    await bob.get("/api/traces/" + response.headers["x-console-trace-id"])
                ).status_code == 404

    asyncio.run(run())


def test_federated_logs_require_exact_registration_and_distinct_server_credential(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/logs", params=window(source="gis"))
            assert response.status_code == 200 and response.json()["result"]["complete"]
            server_requests = [r for r in portal.calls if r.url.host == "gis.example"]
            assert len(server_requests) == 1
            assert server_requests[0].headers["X-Esri-Authorization"] == "Bearer separate-server-credential"
            assert (
                not server_requests[0].headers.get("cookie") and "token" not in server_requests[0].url.params
            )
            portal.overrides["sharing/rest/portals/org1/servers"] = lambda _: ok(
                {
                    "servers": [
                        {"id": "s", "url": SERVER.public_url, "adminUrl": "https://attacker.example/admin"}
                    ]
                }
            )
            response = await client.get("/api/logs", params=window(source="gis"))
            assert not response.json()["result"]["complete"]
            assert len([r for r in portal.calls if r.url.host == "gis.example"]) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "params",
    [
        window(source="https://attacker.example"),
        window(source="gis", component="SHARING"),
        window(source="gis", from_time="2000-01-01T00:00:00Z", to_time="2000-01-01T01:00:00Z"),
        window(machine="host\x00private"),
        window(extra="private-invalid-input"),
    ],
)
def test_invalid_input_is_safe_and_causes_no_source_contact(portal, params):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            count = len(portal.calls)
            response = await client.get("/api/logs", params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert len(portal.calls) == count and "private-invalid-input" not in response.text

    asyncio.run(run())


def test_unknown_configured_key_causes_no_contact_and_stays_incomplete(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            count = len(portal.calls)
            response = await client.get("/api/logs", params=window(source="unknown"))
            result = response.json()["result"]
            assert result["logs"] == [] and not result["complete"]
            assert result["observations"][0]["failure"] == "TARGET_UNCONFIGURED"
            assert len(portal.calls) == count

    asyncio.run(run())


def test_usage_reads_only_existing_reports_preserving_seconds_and_missing_data(
    portal, isolated_operation_storage
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            catalog = await client.get("/api/monitoring/reports", params={"source": "gis"})
            assert catalog.status_code == 200 and catalog.json()["complete"]
            reference = catalog.json()["reports"][0]["report_ref"]
            result = await client.get(
                "/api/monitoring/report", params={"source": "gis", "report_ref": reference}
            )
            assert result.status_code == 200 and result.json()["complete"]
            count, duration = result.json()["series"]
            assert count["points"][0]["value"] is None
            assert count["points"][0]["missing"] == "not_reported"
            assert duration["unit"] == "seconds" and duration["points"][0]["value"] == 0.25
            assert reference == opaque_reference("private-report-name", "gis", "report")
            for request in portal.calls:
                assert request.method == "GET" or request.url.path.endswith("generateToken")
            private = catalog.text + result.text + persisted_text(isolated_operation_storage)
            assert "private-report-name" not in private and "services/private.MapServer" not in private

    asyncio.run(run())


def test_partial_deadline_keeps_completed_page(portal, monkeypatch):
    monkeypatch.setattr(MonitoringService, "DEADLINE_SECONDS", 0.5)

    async def respond(request):
        if len(portal.sent("portaladmin/logs/query")) == 1:
            body = log_page(hasMore=True)
            body["endTime"] = body["logMessages"][0]["time"]
            return ok(body)
        await asyncio.sleep(2)
        return ok(log_page())

    portal.overrides["portaladmin/logs/query"] = respond

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/logs", params=window())
            assert response.status_code == 200
            result = response.json()["result"]
            assert not result["complete"] and len(result["logs"]) == 1
            assert result["observations"][0]["http_status"] == 200
            assert result["observations"][-1]["failure"] == "TIMEOUT"

    asyncio.run(run())


def test_sign_out_withholds_late_monitoring_result(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()

        async def respond(_):
            arrived.set()
            await release.wait()
            return ok(log_page())

        portal.overrides["portaladmin/logs/query"] = respond
        async with console() as app, browser(app) as client:
            await sign_in(client)
            pending = asyncio.create_task(client.get("/api/logs", params=window()))
            await arrived.wait()
            await sign_out(client)
            release.set()
            response = await pending
            assert response.status_code == 401 and "logMessages" not in response.text

    asyncio.run(run())


def test_arcgis_error_inside_http_200_has_actual_safe_failure_facts(portal):
    portal.overrides["portaladmin/logs/query"] = lambda _: ok(
        {"status": "error", "code": 403, "messages": ["private-password"]}
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/logs", params=window())
            result = response.json()["result"]
            assert not result["complete"] and result["logs"] == []
            assert result["observations"][0]["http_status"] == 200
            assert result["observations"][0]["arcgis_code"] == 403
            assert "private-password" not in response.text

    asyncio.run(run())
