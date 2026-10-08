"""Monitoring schedule dispatch on migrated storage, with only clock and outbound HTTP synthetic."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx

from app.operations.models import ScheduleRequest
from app.operations.records import Actor
from app.operations.runtime import operations_runtime
from tests.operations_support import (
    PORTAL,
    ManualClock,
    browser,
    console,
    ok,
    patch,
    post,
    settings,
    settle,
    sign_in,
    sign_out,
    table,
)
from tests.test_monitoring_api import log_page
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_collector import backend_identity, collector_settings


def scheduled_clock() -> ManualClock:
    # Advance missed schedule occurrences without asking the native reader for future logs.
    return ManualClock(datetime.now(UTC) - timedelta(hours=2))


def scheduled_source(peer, clock: ManualClock) -> None:
    backend_identity(peer)

    def logs(_):
        payload = log_page()
        payload["logMessages"][0]["time"] = int((clock.now() - timedelta(seconds=30)).timestamp() * 1000)
        return ok(payload)

    peer.overrides["portaladmin/logs/query"] = logs


def scheduled_settings():
    return collector_settings(
        monitoring_collection_plans=[{"kind": "logs", "source": "Portal", "window_seconds": 120}]
    )


def test_monitoring_schedule_runs_after_logout_and_resumes_once_after_restart(portal, monkeypatch):
    clock = scheduled_clock()
    scheduled_source(portal, clock)
    monkeypatch.setattr("app.operations.runtime.Clock", lambda: clock)

    async def first_process():
        async with console(**scheduled_settings()) as app, browser(app) as client:
            await sign_in(client)
            response = await post(
                client,
                "/api/schedules",
                {"kind": "monitoring_collection", "interval_seconds": 60, "enabled": True},
            )
            assert response.status_code == 201, response.text
            identifier = response.json()["id"]
            await sign_out(client)
            await app.state.operations.worker.pump()
            assert not portal.sent("portaladmin/logs/query")
            clock.advance(61)
            await app.state.operations.worker.pump()
            await settle(app)
            await sign_in(client)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert job["status"] == "succeeded" and job["schedule_id"] == identifier
            assert job["result"]["complete"] and job["result"]["planned"] == 1
            saved = (
                await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            ).json()
            assert saved["id"] == job["result"]["collections"][0]["collection_id"]
            assert len(saved["report"]["result"]["logs"]) == 1
            paused = await patch(client, f"/api/schedules/{identifier}", {"enabled": False})
            assert paused.status_code == 200 and paused.json()["next_run_at"] is None
            clock.advance(120)
            await app.state.operations.worker.pump()
            await settle(app)
            assert (await client.get("/api/jobs")).json()["total"] == 1
            resumed = await patch(client, f"/api/schedules/{identifier}", {"enabled": True})
            assert resumed.status_code == 200
            assert datetime.fromisoformat(resumed.json()["next_run_at"]) == clock.now() + timedelta(
                seconds=60
            )
            await sign_out(client)
            return identifier, job["id"]

    async def restarted_process(identifier, previous_job):
        clock.advance(3600)
        async with console(**scheduled_settings()) as app, browser(app) as client:
            # No new browser session is required for the separate backend identity to collect.
            await app.state.operations.worker.pump()
            await settle(app)
            await app.state.operations.worker.pump()
            await settle(app)
            await sign_in(client)
            schedule = (await client.get("/api/schedules")).json()["schedules"][0]
            jobs = (await client.get("/api/jobs")).json()["jobs"]
            assert len(jobs) == 2
            assert all(job["status"] == "succeeded" and job["schedule_id"] == identifier for job in jobs)
            assert jobs[1]["id"] == previous_job
            assert schedule["last_job_id"] == jobs[0]["id"]
            assert datetime.fromisoformat(schedule["next_run_at"]) == clock.now() + timedelta(seconds=60)
            trace = (await client.get(f"/api/traces/{jobs[0]['trace_id']}")).json()
            assert trace["trace"]["operation"] == "jobs.monitoring_collection"
            assert trace["trace"]["status"] == "succeeded"

    identifier, previous_job = asyncio.run(first_process())
    asyncio.run(restarted_process(identifier, previous_job))
    native = portal.sent("portaladmin/logs/query")
    assert len(native) == 2
    assert all(
        request.headers["X-Esri-Authorization"] == "Bearer backend-monitoring-credential"
        for request in native
    )


def test_competing_workers_coalesce_missed_monitoring_occurrences_into_one_private_collection(
    portal, isolated_operation_storage
):
    clock = scheduled_clock()
    scheduled_source(portal, clock)
    actor = Actor.of(PORTAL, "alice")
    configuration = settings(**scheduled_settings())

    async def run():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http,
            operations_runtime(configuration, http, asyncio.Semaphore(4), clock=clock) as one,
            operations_runtime(configuration, http, asyncio.Semaphore(4), clock=clock) as two,
        ):
            schedule = await one.schedules.create(
                actor, ScheduleRequest(kind="monitoring_collection", interval_seconds=60, enabled=True)
            )
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            assert (await one.jobs.page(actor, 1, 20)).total == 0
            clock.advance(3600)
            await asyncio.gather(one.worker.pump(), two.worker.pump(), one.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            jobs = (await one.jobs.page(actor, 1, 20)).jobs
            assert len(jobs) == 1
            job = jobs[0]
            assert job.status == "succeeded" and job.schedule_id == schedule.id
            assert job.result.complete and len(job.result.collections) == 1
            latest = (await two.schedules.page(actor)).schedules[0]
            assert latest.last_job_id == job.id and latest.next_run_at == clock.now() + timedelta(seconds=60)

    asyncio.run(run())
    assert len(portal.sent("portaladmin/logs/query")) == 1
    assert table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections") == [(1,)]
    assert table(isolated_operation_storage, "SELECT count(*), count(DISTINCT job_id) FROM traces") == [
        (1, 1)
    ]
