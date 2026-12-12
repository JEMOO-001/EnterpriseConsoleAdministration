"""Private failure evidence through real queued collectors and isolated migrated storage."""

import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import insert, select, update

from app.alerts.notices.job_failure_store import JobFailureRepository
from app.health.collector import HealthCollector
from app.storage.schema import jobs, traces
from tests.operations_support import (
    FakePortal,
    ManualClock,
    browser,
    console,
    ok,
    post,
    route_outbound,
    settle,
    sign_in,
    sign_out,
)


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    monkeypatch.setattr(HealthCollector, "BACKOFF_SECONDS", 0.001)
    peer.overrides["sharing/rest/info"] = lambda request: ok({"error": {"code": 403}})
    return peer


async def failed_job(app, client):
    response = await post(client, "/api/jobs", {"kind": "portal_health"})
    assert response.status_code == 201
    await app.state.operations.worker.pump()
    await settle(app)
    job = next(
        row for row in (await client.get("/api/jobs")).json()["jobs"] if row["id"] == response.json()["id"]
    )
    assert job["status"] == "failed" and job["result"]["status"] == "unknown"
    return job


def test_failed_collection_evidence_is_owned_allowlisted_read_only_and_not_component_health(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            await sign_in(client)
            job = await failed_job(app, client)
            peer.overrides["sharing/rest/info"] = peer.default
            peer.overrides["portaladmin/healthCheck"] = lambda request: httpx.Response(503)
            succeeded = await post(client, "/api/jobs", {"kind": "portal_health"})
            await app.state.operations.worker.pump()
            await settle(app)
            latest = next(
                row
                for row in (await client.get("/api/jobs")).json()["jobs"]
                if row["id"] == succeeded.json()["id"]
            )
            assert latest["status"] == "succeeded" and latest["result"]["status"] == "down"
            await sign_in(other, "bob")
            record = next(
                record
                for record in app.state.auth_service._store._records.values()
                if record.state == "authenticated" and record.identity and record.identity.username == "alice"
            )
            seen, native = record.last_seen, len(peer.calls)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(jobs).where(jobs.c.id == job["id"]).values(message="private-job-marker")
                )
                await session.execute(
                    update(traces)
                    .where(traces.c.id == job["trace_id"])
                    .values(summary="private-trace-marker")
                )
                before = (
                    (await session.execute(select(jobs))).all(),
                    (await session.execute(select(traces))).all(),
                )
            response = await client.get("/api/alerts/job-failures")
            assert response.status_code == 200, response.text
            page = response.json()
            assert page["start"] == 0 and page["next_start"] == -1 and page["examined"] == 1
            assert page["limited"] is False and page["at_limit"] is False
            assert len(page["records"]) == 1
            candidate = page["records"][0]
            assert candidate["id"] == job["id"] and candidate["trace_id"] == job["trace_id"]
            assert candidate["trace_evidence"] == "matched_failed"
            assert set(candidate) == {
                "id",
                "kind",
                "attempt",
                "created_at",
                "started_at",
                "finished_at",
                "trace_id",
                "trace_evidence",
            }
            assert "private-job-marker" not in response.text and "private-trace-marker" not in response.text
            assert "result" not in candidate and "error_class" not in candidate and "health" not in candidate
            assert (await other.get("/api/alerts/job-failures")).json()["records"] == []
            assert record.last_seen == seen and len(peer.calls) == native
            async with app.state.operations.database.transaction() as session:
                after = (
                    (await session.execute(select(jobs))).all(),
                    (await session.execute(select(traces))).all(),
                )
            assert before == after

    asyncio.run(run())


def test_trace_uncertainty_keeps_the_recorded_job_failure_without_leaking_foreign_trace(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            job = await failed_job(app, client)
            database = app.state.operations.database
            async with database.transaction() as session:
                original = dict((await session.execute(select(traces))).one()._mapping)
            variants = [
                ({"actor_key": "bob", "actor": "bob"}, "missing"),
                ({"portal": "https://different.test/portal"}, "missing"),
                ({"actor_key": "Alice", "actor": "Alice"}, "missing"),
                ({"operation": "jobs.metric_collection"}, "inconsistent"),
                ({"status": "succeeded"}, "inconsistent"),
                ({"job_id": "f" * 32}, "inconsistent"),
                ({"finished_at": original["finished_at"] + timedelta(microseconds=1)}, "inconsistent"),
                ({"started_at": original["started_at"] + timedelta(microseconds=1)}, "inconsistent"),
            ]
            for patch, expected in variants:
                async with database.transaction() as session:
                    await session.execute(
                        update(traces).where(traces.c.id == job["trace_id"]).values({**original, **patch})
                    )
                response = await client.get("/api/alerts/job-failures")
                assert response.status_code == 200, response.text
                candidate = response.json()["records"][0]
                assert candidate["id"] == job["id"] and candidate["trace_evidence"] == expected
                assert candidate["trace_id"] is None and job["trace_id"] not in response.text
                assert response.json()["limited"] is True
            async with database.transaction() as session:
                await session.execute(insert(traces).values({**original, "id": "invalid-trace-id"}))
                await session.execute(
                    update(jobs).where(jobs.c.id == job["id"]).values(trace_id="invalid-trace-id")
                )
            candidate = (await client.get("/api/alerts/job-failures")).json()["records"][0]
            assert candidate["id"] == job["id"] and candidate["trace_evidence"] == "inconsistent"
            assert candidate["trace_id"] is None
            async with database.transaction() as session:
                await session.execute(update(jobs).where(jobs.c.id == job["id"]).values(trace_id=None))
            candidate = (await client.get("/api/alerts/job-failures")).json()["records"][0]
            assert candidate["id"] == job["id"] and candidate["trace_evidence"] == "missing"

    asyncio.run(run())


def test_unknown_jobs_consume_positions_and_empty_limited_page_has_next(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            job = await failed_job(app, client)
            clock = ManualClock()
            app.state.operations.alerts.clock = clock
            async with app.state.operations.database.transaction() as session:
                original = dict((await session.execute(select(jobs))).one()._mapping)
                for index in range(20):
                    await session.execute(
                        insert(jobs).values(
                            {
                                **original,
                                "id": f"{index:032x}",
                                "kind": "legacy_unknown",
                                "finished_at": clock.now(),
                                "updated_at": clock.now(),
                            }
                        )
                    )
            first = await client.get("/api/alerts/job-failures?start=0")
            assert first.status_code == 200, first.text
            assert first.json()["records"] == [] and first.json()["limited"] is True
            assert first.json()["examined"] == 20 and first.json()["next_start"] == 20
            second = (await client.get("/api/alerts/job-failures?start=20")).json()
            assert [entry["id"] for entry in second["records"]] == [job["id"]]
            assert second["limited"] is False and second["next_start"] == -1
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(jobs)
                    .where(jobs.c.id == job["id"])
                    .values(finished_at=clock.now() + timedelta(microseconds=1))
                )
            # The new future row moves to the first page but is withheld, rather than rounded to now.
            first = (await client.get("/api/alerts/job-failures")).json()
            assert first["records"] == [] and first["limited"] is True

    asyncio.run(run())


def test_page_bounds_are_closed_and_final_inspection_cap_remains_incomplete(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            async with browser(app) as anonymous:
                await anonymous.get("/api/auth/session")
                denied = await anonymous.get("/api/alerts/job-failures?start=bad")
                assert denied.status_code == 403 and denied.json()["code"] == "SIGN_IN_REQUIRED"
            async with browser(app, cookie="forged-session") as forged:
                assert (await forged.get("/api/alerts/job-failures?start=bad")).status_code == 401
            await sign_in(client)
            for query in ("start=-20", "start=1", "start=10020", "start=0&start=20", "owner=bob"):
                assert (await client.get("/api/alerts/job-failures?" + query)).status_code == 422
            clock = ManualClock()
            app.state.operations.alerts.clock = clock
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(jobs),
                    [
                        {
                            "id": "e" + f"{index:031x}",
                            "kind": "legacy_unknown",
                            "portal": "https://example.test/portal",
                            "actor_key": "alice",
                            "actor": "alice",
                            "status": "failed",
                            "created_at": clock.now(),
                            "started_at": clock.now(),
                            "finished_at": clock.now(),
                            "updated_at": clock.now(),
                            "attempt": 1,
                            "cancel_requested": False,
                            "message": "Synthetic count fixture",
                        }
                        for index in range(10_021)
                    ],
                )
            native = len(peer.calls)
            page = (await client.get("/api/alerts/job-failures?start=10000")).json()
            assert page["records"] == [] and page["examined"] == 20
            assert page["at_limit"] is True and page["limited"] is True and page["next_start"] == -1
            assert len(peer.calls) == native

    asyncio.run(run())


def test_delayed_failure_read_loses_real_session_authority_and_new_signin_can_read(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            job = await failed_job(app, client)
            entered, release = asyncio.Event(), asyncio.Event()
            original = JobFailureRepository.page

            async def waiting(self, *args):
                rows = await original(self, *args)
                entered.set()
                await release.wait()
                return rows

            monkeypatch.setattr(JobFailureRepository, "page", waiting)
            pending = asyncio.create_task(client.get("/api/alerts/job-failures"))
            await entered.wait()
            await sign_out(client)
            release.set()
            denied = await pending
            assert denied.status_code == 401 and job["id"] not in denied.text
            monkeypatch.setattr(JobFailureRepository, "page", original)
            await sign_in(client)
            assert (await client.get("/api/alerts/job-failures")).json()["records"][0]["id"] == job["id"]

    asyncio.run(run())
