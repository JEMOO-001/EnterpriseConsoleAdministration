"""The synthetic UI fixture runs the production operations composition on its own storage."""

import asyncio

from app.core.config import LOCAL_DATABASE
from app.health.collector import HealthCollector
from tests import ui_fixture
from tests.operations_support import browser as client
from tests.operations_support import mutation, settle

JOB = {"kind": "portal_health"}


async def sign_in(browser, username: str) -> None:
    token = (await browser.get("/api/auth/session")).json()["csrf_token"]
    response = await browser.post(
        "/api/auth/login",
        json={"username": username, "password": "fixture-password"},
        headers=mutation(token, ui_fixture.ORIGIN),
    )
    assert response.status_code == 200


async def queue(browser) -> None:
    token = (await browser.get("/api/auth/session")).json()["csrf_token"]
    response = await browser.post("/api/jobs", json=JOB, headers=mutation(token, ui_fixture.ORIGIN))
    assert response.status_code == 201


def test_fixture_storage_is_separate_from_the_console_database(monkeypatch, isolated_operation_storage):
    assert ui_fixture.fixture_database().sqlite_path == isolated_operation_storage.resolve()
    monkeypatch.delenv("CONSOLE_FIXTURE_DATABASE_URL")
    fixed = ui_fixture.fixture_database().sqlite_path
    assert fixed == ui_fixture.FIXTURE_DATABASE.resolve() and fixed != LOCAL_DATABASE.resolve()


def test_fixture_collector_cycles_through_controlled_outcomes_with_labeled_private_records(monkeypatch):
    monkeypatch.setattr(ui_fixture.ControlledProbes, "PROBE_SECONDS", 0.001)
    monkeypatch.setattr(HealthCollector, "BACKOFF_SECONDS", 0.001)
    app = ui_fixture.app

    async def run():
        async with (
            app.router.lifespan_context(app),
            client(app) as owner,
            client(app) as reader,
            client(app) as public,
        ):
            await sign_in(owner, "fixture-owner")
            await sign_in(reader, "fixture-reader")
            counts = [
                (await browser.get("/api/content")).json()["total"] for browser in (owner, reader, public)
            ]
            for _ in range(3):
                await queue(owner)
                await app.state.operations.worker.pump()
                await settle(app)
            jobs = (await owner.get("/api/jobs")).json()
            traces = [(await owner.get(f"/api/traces/{job['trace_id']}")).json() for job in jobs["jobs"]]
            reader_jobs = (await reader.get("/api/jobs")).json()
            hidden = await reader.get(f"/api/traces/{jobs['jobs'][0]['trace_id']}")
            history = (await owner.get("/api/traces", params={"operation": "content.search"})).json()
        return counts, jobs, traces, reader_jobs, hidden, history

    counts, jobs, traces, reader_jobs, hidden, history = asyncio.run(run())
    assert counts == [8, 6, 4]
    oldest_first = list(reversed(jobs["jobs"]))
    assert [(job["status"], job["result"]["status"]) for job in oldest_first] == [
        ("succeeded", "healthy"),
        ("succeeded", "healthy"),
        ("failed", "unknown"),
    ]
    steps = [
        [(step["status"], step["retries"], step["arcgis_code"]) for step in trace["steps"]]
        for trace in reversed(traces)
    ]
    assert steps == [
        [("ok", 0, None), ("ok", 0, None)],
        [("ok", 1, None), ("ok", 0, None)],
        [("ok", 0, None), ("failed", 0, 403)],
    ]
    assert jobs["scope"].startswith(ui_fixture.LABEL)
    assert (reader_jobs["total"], hidden.status_code) == (0, 404)
    assert history["total"] == 1 and history["traces"][0]["actor"] == "fixture-owner"
