"""Actual durable inventory jobs and schedules; backend identity is separate from browser sessions."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from tests.operations_support import (
    browser,
    console,
    ok,
    persisted_text,
    post,
    route_outbound,
    settle,
    sign_in,
    sign_out,
)
from tests.test_inventory import SERVER, EnterprisePortal


@pytest.fixture
def enterprise(monkeypatch):
    portal = EnterprisePortal()
    route_outbound(monkeypatch, portal)
    return portal


def collector_settings():
    return {
        "inventory_targets": [SERVER],
        "collector_username": "alice",
        "collector_token": SecretStr("backend-inventory-token"),
        "collector_token_expires_at": datetime.now(UTC) + timedelta(hours=1),
    }


def test_collector_runs_with_backend_identity_after_browser_signout_and_saves_actual_trace(
    enterprise, isolated_operation_storage
):
    async def run():
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            assert (await client.get("/api/inventory/collector-status")).json()["available"]
            queued = await post(client, "/api/jobs", {"kind": "enterprise_inventory"})
            assert queued.status_code == 201, queued.text
            identifier = queued.json()["id"]
            await sign_out(client)
            await app.state.operations.worker.pump()
            await settle(app)
            await sign_in(client)
            job = next(j for j in (await client.get("/api/jobs")).json()["jobs"] if j["id"] == identifier)
            assert job["status"] == "succeeded", job
            result = job["result"]
            report = (await client.get("/api/inventory/latest")).json()
            assert result["snapshot_id"] == report["id"]
            assert result["resources"] == len(report["resources"]) > 0
            trace = (await client.get(f"/api/traces/{job['trace_id']}")).json()
            assert trace["trace"]["operation"] == "jobs.enterprise_inventory"
            assert trace["trace"]["step_count"] == report["request_count"] + 1
            assert trace["steps"][0]["endpoint"] == "sharing/rest/community/self"
            inventory_reads = [
                request for request in enterprise.calls if request.url.path.endswith("/portals/self")
            ]
            assert inventory_reads[-1].headers["X-Esri-Authorization"] == "Bearer backend-inventory-token"
        assert "backend-inventory-token" not in persisted_text(isolated_operation_storage)

    asyncio.run(run())


def test_missing_configuration_and_foreign_actor_cannot_queue_or_schedule_inventory(enterprise):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            status = (await client.get("/api/inventory/collector-status")).json()
            assert not status["available"]
            response = await post(client, "/api/jobs", {"kind": "enterprise_inventory"})
            assert response.status_code == 409
            assert response.json()["code"] == "COLLECTOR_NOT_CONFIGURED"
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client, "other-user")
            assert not (await client.get("/api/inventory/collector-status")).json()["available"]
            for path, body in (
                ("/api/jobs", {"kind": "enterprise_inventory"}),
                ("/api/schedules", {"kind": "enterprise_inventory", "interval_seconds": 60, "enabled": True}),
            ):
                refused = await post(client, path, body)
                assert refused.status_code == 403
                assert "alice" not in refused.text
            assert (await client.get("/api/jobs")).json()["jobs"] == []

    asyncio.run(run())


def test_mismatched_backend_identity_fails_without_collecting_or_saving_a_snapshot(enterprise):
    enterprise.overrides["sharing/rest/community/self"] = lambda request: ok(
        {
            "username": "alice"
            if "synthetic-token" in request.headers.get("X-Esri-Authorization", "")
            else "intruder",
            "disabled": False,
            "role": "org_admin",
        }
    )

    async def run():
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            assert (await post(client, "/api/jobs", {"kind": "enterprise_inventory"})).status_code == 201
            await app.state.operations.worker.pump()
            await settle(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert job["status"] == "failed" and job["result"] is None
            assert (await client.get("/api/inventory/latest")).json() is None
            assert not enterprise.sent("portaladmin/machines")

    asyncio.run(run())


def test_inventory_cancellation_stops_real_held_request_without_snapshot(enterprise):
    async def run():
        started = asyncio.Event()

        async def held(request):
            started.set()
            await asyncio.Event().wait()

        enterprise.overrides["portaladmin/machines"] = held
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            queued = (await post(client, "/api/jobs", {"kind": "enterprise_inventory"})).json()
            await app.state.operations.worker.pump()
            async with asyncio.timeout(5):
                await started.wait()
            assert (await post(client, f"/api/jobs/{queued['id']}/cancel")).status_code == 200
            await settle(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert job["status"] == "cancelled"
            assert (await client.get("/api/inventory/latest")).json() is None

    asyncio.run(run())


@pytest.mark.parametrize(
    "changes",
    [
        {"collector_username": "alice"},
        {"collector_token": SecretStr("invalid token")},
        {"collector_token_expires_at": datetime(2030, 1, 1)},
    ],
)
def test_partial_or_ambiguous_collector_configuration_is_rejected_without_secrets(changes):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **changes)
    assert "invalid token" not in str(error.value)
