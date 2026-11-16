"""Actual monitoring job/schedule admission, backend identity, private storage and cancellation."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.main import create_app
from app.monitoring import collector as collector_module
from app.monitoring.collector import MonitoringCollector
from app.monitoring.logs.log_projection import opaque_reference
from tests.operations_support import browser, console, ok, persisted_text, post, settle, sign_in, sign_out
from tests.test_monitoring_api import SERVER
from tests.test_monitoring_api import portal as portal


def selections():
    return [
        {"kind": "logs", "source": "Portal", "window_seconds": 600},
        {
            "kind": "usage",
            "source": "gis",
            "report_ref": opaque_reference("private-report-name", "gis", "report"),
        },
    ]


def collector_settings(**changes):
    return {
        "inventory_targets": [SERVER],
        "collector_username": "alice",
        "collector_token": SecretStr("backend-monitoring-credential"),
        "collector_token_expires_at": datetime.now(UTC) + timedelta(hours=1),
        "monitoring_collection_plans": selections(),
        **changes,
    }


def backend_identity(peer, username="alice"):
    peer.overrides["sharing/rest/community/self"] = lambda request: (
        ok({"username": username, "disabled": False})
        if request.headers.get("X-Esri-Authorization") == "Bearer backend-monitoring-credential"
        else peer.default(request)
    )


def test_monitoring_runs_after_browser_signout_with_separate_identity_and_private_native_collections(
    portal, isolated_operation_storage
):
    backend_identity(portal)

    async def run():
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            assert (await client.get("/api/monitoring/collector-status")).json()["available"]
            queued = await post(client, "/api/jobs", {"kind": "monitoring_collection"})
            assert queued.status_code == 201, queued.text
            identifier = queued.json()["id"]
            await sign_out(client)
            await app.state.operations.worker.pump()
            await settle(app)
            await sign_in(client)
            job = next(j for j in (await client.get("/api/jobs")).json()["jobs"] if j["id"] == identifier)
            assert job["status"] == "succeeded", job
            assert job["result"]["complete"] and job["result"]["planned"] == 2
            assert len(job["result"]["collections"]) == 2
            logs = (
                await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            ).json()
            usage = (
                await client.get("/api/monitoring/latest", params={"kind": "usage", "source": "gis"})
            ).json()
            assert logs["report"]["scope"] == "Backend collector Portal user alice"
            event = logs["report"]["result"]["logs"][0]
            assert event["elapsed_value"] == 40 and event["elapsed_unit"] == "unverified"
            assert usage["report"]["series"][0]["points"][0]["value"] is None
            trace = (await client.get(f"/api/traces/{job['trace_id']}")).json()
            assert trace["trace"]["operation"] == "jobs.monitoring_collection"
            assert trace["steps"][0]["endpoint"] == "sharing/rest/community/self"
            native = portal.sent("portaladmin/logs/query")
            assert native[-1].headers["X-Esri-Authorization"] == "Bearer backend-monitoring-credential"
            await sign_out(client)
            await sign_in(client, "other")
            assert (
                await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            ).json() is None
        stored = persisted_text(isolated_operation_storage)
        for private in (
            "backend-monitoring-credential",
            "private-password",
            "private-report-name",
            "services/private.MapServer",
        ):
            assert private not in stored

    asyncio.run(run())


def test_missing_plans_and_case_sensitive_foreign_actor_cannot_queue_monitoring(portal):
    backend_identity(portal)

    async def run():
        async with (
            console(**collector_settings(monitoring_collection_plans=[])) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            response = await post(client, "/api/jobs", {"kind": "monitoring_collection"})
            assert response.status_code == 409
            assert response.json()["code"] == "MONITORING_COLLECTOR_NOT_CONFIGURED"
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client, "Alice")
            assert not (await client.get("/api/monitoring/collector-status")).json()["available"]
            for path, body in (
                ("/api/jobs", {"kind": "monitoring_collection"}),
                (
                    "/api/schedules",
                    {"kind": "monitoring_collection", "enabled": True, "interval_seconds": 60},
                ),
            ):
                response = await post(client, path, body)
                assert response.status_code == 403 and response.json()["code"] == "COLLECTOR_IDENTITY"
        assert not portal.sent("portaladmin/logs/query")

    asyncio.run(run())


def test_changed_backend_identity_stops_before_any_native_monitoring_contact(portal):
    backend_identity(portal, "intruder")

    async def run():
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            assert (await post(client, "/api/jobs", {"kind": "monitoring_collection"})).status_code == 201
            await app.state.operations.worker.pump()
            await settle(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert job["status"] == "failed" and job["result"]["collections"] == []
            assert (
                await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            ).json() is None
        assert not portal.sent("portaladmin/logs/query")

    asyncio.run(run())


def test_queued_job_rechecks_backend_expiry_before_identity_or_native_contact(portal):
    backend_identity(portal)
    configuration = Settings(_env_file=None, portal_url="https://example.test/portal", **collector_settings())
    app = create_app(configuration)

    async def run():
        async with app.router.lifespan_context(app), browser(app) as client:
            await sign_in(client)
            assert (await post(client, "/api/jobs", {"kind": "monitoring_collection"})).status_code == 201
            calls = len(portal.calls)
            configuration.collector_token_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await app.state.operations.worker.pump()
            await settle(app)
            assert (await client.get("/api/jobs")).json()["jobs"][0]["status"] == "failed"
            assert len(portal.calls) == calls

    asyncio.run(run())


def test_monitoring_cancellation_stops_held_request_and_leaves_no_collection(portal):
    backend_identity(portal)

    async def run():
        started = asyncio.Event()

        async def held(request):
            started.set()
            await asyncio.Event().wait()

        portal.overrides["portaladmin/logs/query"] = held
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            job = (await post(client, "/api/jobs", {"kind": "monitoring_collection"})).json()
            await app.state.operations.worker.pump()
            async with asyncio.timeout(5):
                await started.wait()
            await post(client, f"/api/jobs/{job['id']}/cancel")
            await settle(app)
            assert (await client.get("/api/jobs")).json()["jobs"][0]["status"] == "cancelled"
            assert (
                await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            ).json() is None

    asyncio.run(run())


def test_monitoring_batch_deadline_retains_previous_source_without_claiming_complete(portal, monkeypatch):
    backend_identity(portal)
    timeouts = []
    second_started = asyncio.Event()

    def batch_timeout(seconds):
        assert seconds == MonitoringCollector.BATCH_SECONDS
        timeout = asyncio.timeout(None)
        timeouts.append(timeout)
        return timeout

    # Arm the real batch timeout only after the first snapshot has committed.
    # Replace this module's reference; unrelated worker/client deadlines remain real.
    monkeypatch.setattr(collector_module, "asyncio", SimpleNamespace(timeout=batch_timeout))

    async def held(request):
        assert len(timeouts) == 1
        second_started.set()
        timeouts[0].reschedule(asyncio.get_running_loop().time())
        await asyncio.Event().wait()

    portal.overrides["/server/admin/usagereports"] = held

    async def run():
        async with asyncio.timeout(5), console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            await post(client, "/api/jobs", {"kind": "monitoring_collection"})
            await app.state.operations.worker.pump()
            await settle(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert second_started.is_set() and timeouts[0].expired()
            assert job["status"] == "failed" and not job["result"]["complete"]
            assert len(job["result"]["collections"]) == 1
            assert (
                await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            ).json() is not None

    asyncio.run(run())


def test_retention_omissions_cannot_make_a_collector_run_appear_complete(portal):
    backend_identity(portal)
    data_path = "/server/admin/usagereports/private-report-name/data"
    native_data = portal.overrides[data_path]

    def expired_slices(request):
        payload = native_data(request).json()
        payload["report"]["time-slices"] = [int((datetime.now(UTC) - timedelta(days=15)).timestamp() * 1000)]
        return ok(payload)

    portal.overrides[data_path] = expired_slices

    async def run():
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            await post(client, "/api/jobs", {"kind": "monitoring_collection"})
            await app.state.operations.worker.pump()
            await settle(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert job["status"] == "failed" and not job["result"]["complete"]
            assert [saved["complete"] for saved in job["result"]["collections"]] == [True, False]
            saved = (
                await client.get("/api/monitoring/latest", params={"kind": "usage", "source": "gis"})
            ).json()["report"]
            assert not saved["complete"] and all(not series["points"] for series in saved["series"])
            assert any("Retention omitted" in limit for limit in saved["limitations"])

    asyncio.run(run())


def test_two_reports_for_one_source_require_an_unambiguous_saved_view():
    plans = selections()
    plans.append({**plans[1], "report_ref": opaque_reference("another-report", "gis", "report")})
    with pytest.raises(ValidationError, match="one monitoring selection per kind and source"):
        Settings(_env_file=None, **collector_settings(monitoring_collection_plans=plans))


@pytest.mark.parametrize(
    "plan",
    [
        {"kind": "usage", "source": "Portal", "report_ref": "report-" + "a" * 16},
        {"kind": "logs", "source": "untrusted"},
        {"kind": "logs", "source": "Portal", "window_seconds": 0},
        {"kind": "logs", "source": "Portal", "level": "DEBUG"},
        {"kind": "logs", "source": "Portal", "url": "https://untrusted.test"},
    ],
)
def test_invalid_backend_selection_is_rejected_without_contacts(plan):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, monitoring_collection_plans=[plan])
