"""Worker budget attribution on queued synthetic jobs and migrated isolated storage."""

import asyncio

import pytest
from sqlalchemy import select

from app.health.collector import HealthCollector
from app.operations.catalog import GUIDANCE, ErrorClass
from app.storage.schema import jobs, traces
from tests.operations_support import (
    FakePortal,
    browser,
    console,
    job_tasks,
    post,
    route_outbound,
    settle,
    sign_in,
)


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


@pytest.mark.parametrize("phase", ["before_steps", "after_steps", "inner_deadline"])
def test_unrelated_timeout_does_not_claim_worker_budget_expiry(peer, monkeypatch, phase, caplog):
    async def fail(self, job, trace, checkpoint):
        if phase == "after_steps":
            steps = await trace.plan(
                [("Finished preparation", None, None), ("Local wait", None, None), ("Unstarted", None, None)]
            )
            finished = await trace.start(steps[0])
            await trace.complete(
                finished,
                error_class=None,
                http_status=None,
                arcgis_code=None,
                retries=0,
                message="Finished local preparation.",
                recovery=None,
            )
            await trace.start(steps[1])
        if phase == "inner_deadline":
            async with asyncio.timeout(0):
                await asyncio.Event().wait()
        raise TimeoutError("raw-handler-marker-do-not-copy")

    monkeypatch.setattr(HealthCollector, "run", fail)
    monkeypatch.setattr(HealthCollector, "timeout_seconds", 30)

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            await sign_in(client)
            await sign_in(other, "bob")
            native_before = len(peer.calls)
            queued = await post(client, "/api/jobs", {"kind": "portal_health"})
            assert queued.status_code == 201
            operations = app.state.operations
            await operations.worker.pump()
            await settle(app)
            public_jobs = (await client.get("/api/jobs")).json()["jobs"]
            assert len(public_jobs) == 1
            public_job = public_jobs[0]
            assert public_job["id"] == queued.json()["id"]
            assert public_job["status"] == "failed" and public_job["result"] is None
            assert public_job["message"] == GUIDANCE[ErrorClass.CONSOLE_INTERNAL][0]
            public_trace = await client.get(f"/api/traces/{public_job['trace_id']}")
            assert public_trace.status_code == 200
            detail = public_trace.json()
            assert detail["trace"]["status"] == "failed"
            assert detail["trace"]["job_id"] == public_job["id"]
            assert detail["trace"]["summary"] == GUIDANCE[ErrorClass.CONSOLE_INTERNAL][0]
            assert "time budget" not in str(public_jobs) + public_trace.text
            assert "raw-handler-marker-do-not-copy" not in str(public_jobs) + public_trace.text + caplog.text
            if phase == "after_steps":
                assert [(step["status"], step["error_class"]) for step in detail["steps"]] == [
                    ("ok", None),
                    ("failed", "CONSOLE_INTERNAL"),
                    ("skipped", None),
                ]
                assert detail["steps"][0]["message"] == "Finished local preparation."
            else:
                assert detail["steps"] == []
            async with operations.database.transaction() as session:
                stored_job = (await session.execute(select(jobs))).one()
                stored_trace = (await session.execute(select(traces))).one()
                assert stored_job.error_class == stored_trace.error_class == "CONSOLE_INTERNAL"
                assert stored_job.lease_owner is None and stored_job.lease_expires_at is None
                assert stored_job.finished_at == stored_trace.finished_at
            assert (await other.get(f"/api/traces/{public_job['trace_id']}")).status_code == 404
            assert (await other.get("/api/jobs")).json()["jobs"] == []
            await operations.worker.pump()
            await settle(app)
            assert len((await client.get("/api/jobs")).json()["jobs"]) == 1
            assert len(peer.calls) == native_before
            assert job_tasks() == []

    asyncio.run(run())


def test_real_worker_deadline_keeps_timeout_class_and_drains_handler(peer, monkeypatch):
    drained = []

    async def wait(self, job, trace, checkpoint):
        try:
            await asyncio.Event().wait()
        finally:
            drained.append(job.id)

    monkeypatch.setattr(HealthCollector, "run", wait)
    monkeypatch.setattr(HealthCollector, "timeout_seconds", 0.2)

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            native_before = len(peer.calls)
            queued = await post(client, "/api/jobs", {"kind": "portal_health"})
            assert queued.status_code == 201
            await app.state.operations.worker.pump()
            await settle(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert job["status"] == "failed" and job["result"] is None
            assert job["message"] == "The job exceeded its time budget of 0.2 seconds."
            detail = (await client.get(f"/api/traces/{job['trace_id']}")).json()
            assert detail["trace"]["summary"] == job["message"]
            async with app.state.operations.database.transaction() as session:
                stored_job = (await session.execute(select(jobs))).one()
                stored_trace = (await session.execute(select(traces))).one()
                assert stored_job.error_class == stored_trace.error_class == "TIMEOUT"
            assert drained == [job["id"]]
            assert len(peer.calls) == native_before and job_tasks() == []

    asyncio.run(run())
