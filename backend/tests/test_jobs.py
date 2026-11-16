"""Jobs, schedules, and the worker on real migrated storage. Only outbound HTTP is synthetic;
the collector, repositories, scheduler dispatch, leases, and responses are the production code."""

import asyncio
import time
from datetime import timedelta

import httpx
import pytest

from app.health.collector import HealthCollector
from app.operations.job_store import JobRepository
from app.operations.models import ScheduleRequest
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.operations.runtime import operations_runtime
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace
from app.operations.worker import WorkerTiming
from app.storage.migrations import SchemaMigrator
from tests.operations_support import (
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    job_tasks,
    mutation,
    ok,
    patch,
    post,
    route_outbound,
    settings,
    settle,
    sign_in,
    table,
)

HEALTH = "portaladmin/healthCheck"
INFO = "sharing/rest/info"
JOB = {"kind": "portal_health"}


@pytest.fixture
def portal(monkeypatch) -> FakePortal:
    fake = FakePortal()
    route_outbound(monkeypatch, fake)
    # Retries keep their bounded exponential shape, scaled down for tests.
    monkeypatch.setattr(HealthCollector, "BACKOFF_SECONDS", 0.001)
    return fake


def hold(portal: FakePortal, path: str) -> tuple[asyncio.Event, asyncio.Event]:
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(request):
        entered.set()
        await release.wait()
        return portal.default(request)

    portal.overrides[path] = held
    return entered, release


async def run_jobs(app) -> None:
    await app.state.operations.worker.pump()
    await settle(app)


async def queue(client) -> dict:
    response = await post(client, "/api/jobs", JOB)
    assert response.status_code == 201, response.text
    return response.json()


def runtime(http: httpx.AsyncClient, **options):
    return operations_runtime(settings(), http, asyncio.Semaphore(4), **options)


def outbound(portal: FakePortal) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(portal))


ALICE = Actor.of(PORTAL, "alice")


def test_run_now_job_runs_the_public_collector_and_stores_its_observations(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            queued = await queue(client)
            before = len(portal.sent(HEALTH))
            await run_jobs(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            trace = (await client.get(f"/api/traces/{job['trace_id']}")).json()
        return queued, before, job, trace

    queued, before, job, trace = asyncio.run(run())
    assert (queued["status"], queued["attempt"], queued["result"], queued["actor"]) == (
        "pending",
        1,
        None,
        "alice",
    )
    assert before == 0  # Queuing alone contacts nothing; the worker runs the probes.
    assert (job["id"], job["status"], job["cancel_requested"]) == (queued["id"], "succeeded", False)
    assert job["message"] == "Collected 2 checks. Observed overall status: healthy."
    assert job["result"]["status"] == "healthy" and job["result"]["trace_id"] == job["trace_id"]
    assert [check["status"] for check in job["result"]["checks"]] == ["healthy", "healthy"]
    assert job["started_at"] and job["finished_at"]
    assert (trace["trace"]["operation"], trace["trace"]["job_id"], trace["trace"]["status"]) == (
        "jobs.portal_health",
        job["id"],
        "succeeded",
    )
    assert trace["trace"]["step_count"] == 2
    assert [
        (step["number"], step["name"], step["status"], step["endpoint"], step["http_status"], step["retries"])
        for step in trace["steps"]
    ] == [
        (1, "Portal health endpoint", "ok", "portaladmin/healthCheck", 200, 0),
        (2, "Sharing API", "ok", "sharing/rest/info", 200, 0),
    ]
    # The public collector never carries the operator's session or any Portal credential.
    for request in portal.sent(HEALTH) + portal.sent(INFO):
        assert "X-Esri-Authorization" not in request.headers and "cookie" not in request.headers


def timeout(request):
    raise httpx.ReadTimeout("synthetic timeout", request=request)


@pytest.mark.parametrize(
    ("scenario", "job_status", "health", "step"),
    [
        # HTTP 200 carrying an ArcGIS error: the collector could not establish health.
        ("arcgis_error", "failed", "unknown", (2, "failed", 200, 403, "PERMISSION", 0)),
        # A server error on every bounded attempt is a definite Down observation.
        ("down", "succeeded", "down", (1, "failed", 503, None, "SERVER_ERROR", 2)),
        ("transient", "succeeded", "healthy", (1, "ok", 200, None, None, 1)),
        ("timeout", "failed", "unknown", (1, "failed", None, None, "NETWORK", 2)),
    ],
)
def test_collector_outcome_is_distinct_from_observed_health(portal, scenario, job_status, health, step):
    attempts = []

    def flaky(request):
        attempts.append(request)
        return httpx.Response(503) if len(attempts) == 1 else portal.default(request)

    portal.overrides.update(
        {
            "arcgis_error": {
                INFO: lambda request: ok({"error": {"code": 403, "message": "upstream-sentinel"}})
            },
            "down": {HEALTH: lambda request: httpx.Response(503)},
            "transient": {HEALTH: flaky},
            "timeout": {HEALTH: timeout},
        }[scenario]
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            await queue(client)
            await run_jobs(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            trace = (await client.get(f"/api/traces/{job['trace_id']}")).json()
        return job, trace

    job, trace = asyncio.run(run())
    assert (job["status"], job["result"]["status"]) == (job_status, health)
    number = step[0]
    observed = trace["steps"][number - 1]
    assert (
        number,
        observed["status"],
        observed["http_status"],
        observed["arcgis_code"],
        observed["error_class"],
        observed["retries"],
    ) == step
    assert "upstream-sentinel" not in str(job) + str(trace)
    if job_status == "failed":
        assert "remain Unknown" in job["message"]


def test_job_and_schedule_changes_require_session_origin_csrf_and_strict_json(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app:
            async with browser(app) as anonymous:
                token = (await anonymous.get("/api/auth/session")).json()["csrf_token"]
                refused = [await anonymous.post("/api/jobs", json=JOB, headers=mutation(token))]
            async with browser(app, cookie="forged-session") as forged:
                refused.append(await forged.post("/api/jobs", json=JOB, headers=mutation("forged")))
            async with browser(app) as client:
                await sign_in(client)
                token = (await client.get("/api/auth/session")).json()["csrf_token"]
                refused += [
                    await client.post("/api/jobs", json=JOB, headers=mutation(None)),
                    await client.post("/api/jobs", json=JOB, headers=mutation(token, "http://evil.test")),
                    await client.post("/api/jobs", content="kind=portal_health", headers=mutation(token)),
                    await client.post(
                        "/api/jobs",
                        content=b"{",
                        headers={**mutation(token), "Content-Type": "application/json"},
                    ),
                    await client.post(
                        "/api/jobs",
                        content=b'{"kind": "portal_health", "pad": "' + b"x" * 9000 + b'"}',
                        headers={**mutation(token), "Content-Type": "application/json"},
                    ),
                ]
                invalid = [
                    await client.post(path, json=body, headers=mutation(token))
                    for path, body in (
                        ("/api/jobs", {"kind": "kind-sentinel"}),
                        ("/api/jobs", {"kind": "portal_health", "actor": "bob-sentinel"}),
                        ("/api/jobs", ["portal_health"]),
                        (
                            "/api/schedules",
                            {"kind": "portal_health", "interval_seconds": 59, "enabled": True},
                        ),
                        (
                            "/api/schedules",
                            {"kind": "portal_health", "interval_seconds": 3601, "enabled": True},
                        ),
                        (
                            "/api/schedules",
                            {"kind": "portal_health", "interval_seconds": "60", "enabled": True},
                        ),
                        (
                            "/api/schedules",
                            {"kind": "portal_health", "interval_seconds": 60.5, "enabled": True},
                        ),
                        (
                            "/api/schedules",
                            {"kind": "portal_health", "interval_seconds": 60, "enabled": "yes"},
                        ),
                        ("/api/schedules", {"kind": "portal_health", "interval_seconds": 60}),
                    )
                ]
                schedule = (
                    await post(client, "/api/schedules", {**JOB, "interval_seconds": 60, "enabled": False})
                ).json()
                invalid += [
                    await client.patch(f"/api/schedules/{schedule['id']}", json=body, headers=mutation(token))
                    for body in (
                        {},
                        {"enabled": None},
                        {"interval_seconds": True},
                        {"name": "label-sentinel"},
                    )
                ]
        return refused, invalid

    refused, invalid = asyncio.run(run())
    assert [(response.status_code, response.json()["code"]) for response in refused] == [
        (403, "SIGN_IN_REQUIRED"),
        (403, "CSRF_REJECTED"),
        (403, "CSRF_REJECTED"),
        (403, "ORIGIN_REJECTED"),
        (415, "UNSUPPORTED_MEDIA_TYPE"),
        (422, "INVALID_INPUT"),
        (413, "REQUEST_TOO_LARGE"),
    ]
    for response in invalid:
        assert (response.status_code, response.json()["code"]) == (422, "INVALID_INPUT")
        assert "sentinel" not in response.text
    assert table(isolated_operation_storage, "SELECT count(*) FROM jobs") == [(0,)]


def test_each_operator_has_bounded_jobs_and_schedules(portal):
    async def run():
        async with console() as app, browser(app) as alice, browser(app) as bob:
            await sign_in(alice)
            await sign_in(bob, "bob")
            jobs = [await post(alice, "/api/jobs", JOB) for _ in range(4)]
            other = await post(bob, "/api/jobs", JOB)
            schedules = [
                await post(alice, "/api/schedules", {**JOB, "interval_seconds": 60, "enabled": False})
                for _ in range(6)
            ]
        return jobs, other, schedules

    jobs, other, schedules = asyncio.run(run())
    assert [response.status_code for response in jobs] == [201, 201, 201, 429]
    assert jobs[-1].json()["code"] == "JOB_LIMIT"
    assert other.status_code == 201
    assert [response.status_code for response in schedules] == [201] * 5 + [429]
    assert schedules[-1].json()["code"] == "SCHEDULE_LIMIT"


def test_cancel_is_atomic_for_queued_jobs_and_stops_running_ones(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            queued = await queue(client)
            cancelled = await post(client, f"/api/jobs/{queued['id']}/cancel")
            again = await post(client, f"/api/jobs/{queued['id']}/cancel")
            await run_jobs(app)
            untouched = len(portal.sent(HEALTH))

            entered, release = hold(portal, HEALTH)
            running = await queue(client)
            await app.state.operations.worker.pump()
            await entered.wait()
            requested = await post(client, f"/api/jobs/{running['id']}/cancel")
            await settle(app)
            stopped = (await client.get("/api/jobs")).json()["jobs"][0]
            trace = (await client.get(f"/api/traces/{stopped['trace_id']}")).json()
            leftover = job_tasks()

            portal.overrides.clear()
            done = await queue(client)
            await run_jobs(app)
            finished = await post(client, f"/api/jobs/{done['id']}/cancel")
        return cancelled, again, untouched, requested, stopped, trace, leftover, finished

    cancelled, again, untouched, requested, stopped, trace, leftover, finished = asyncio.run(run())
    assert (cancelled.status_code, cancelled.json()["status"], cancelled.json()["cancel_requested"]) == (
        200,
        "cancelled",
        True,
    )
    assert again.json()["status"] == "cancelled" and untouched == 0
    assert requested.status_code == 200 and requested.json()["cancel_requested"] is True
    assert (stopped["status"], stopped["message"]) == (
        "cancelled",
        "Cancelled by the operator while running.",
    )
    assert trace["trace"]["status"] == "cancelled"
    assert [(step["status"], step["error_class"]) for step in trace["steps"]] == [
        ("cancelled", "CANCELLED"),
        ("skipped", None),
    ]
    assert leftover == []
    assert (finished.status_code, finished.json()["code"]) == (409, "JOB_FINISHED")


def test_cancellation_stored_by_another_process_reaches_the_running_job(portal):
    entered, release = hold(portal, HEALTH)
    timing = WorkerTiming(heartbeat_seconds=0.05)

    async def run():
        async with outbound(portal) as http, runtime(http, timing=timing) as owner, runtime(http) as other:
            job = await owner.jobs.create(ALICE, "portal_health")
            await owner.worker.pump()
            await entered.wait()
            # The other runtime has no local task; only the stored request reaches the owner.
            assert other.worker.active_jobs == frozenset()
            await other.jobs.cancel(ALICE, job.id)
            await settle(owner.worker)
            return (await other.jobs.page(ALICE, 1, 20)).jobs[0]

    stopped = asyncio.run(run())
    assert (stopped.status, stopped.cancel_requested) == ("cancelled", True)


def test_recovered_cancellation_is_not_automatically_replayed(portal):
    clock = ManualClock()

    async def run():
        async with outbound(portal) as http, runtime(http, clock=clock) as operations:
            job, _ = await abandoned_claim(operations, clock)
            requested = await operations.jobs.cancel(ALICE, job.id)
            assert requested.cancel_requested and requested.status == "running"
            clock.advance(31)
            await operations.worker.pump()
            await settle(operations.worker)
            return (await operations.jobs.page(ALICE, 1, 20)).jobs

    history = asyncio.run(run())
    assert len(history) == 1
    assert history[0].status == "interrupted" and history[0].cancel_requested
    assert portal.sent(HEALTH) == [] and portal.sent(INFO) == []


@pytest.mark.parametrize("failure", ["response_limit", "body_timeout"])
def test_collector_preserves_received_headers_when_response_body_fails(portal, failure):
    class FailedBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            if failure == "response_limit":
                yield b"x" * (256 * 1024 + 1)
            else:
                raise httpx.ReadTimeout("synthetic stalled body")

    portal.overrides[HEALTH] = lambda request: httpx.Response(200, stream=FailedBody())

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            await queue(client)
            await run_jobs(app)
            stored = (await client.get("/api/jobs")).json()["jobs"][0]
            trace = (await client.get(f"/api/traces/{stored['trace_id']}")).json()
            return stored, trace

    job, trace = asyncio.run(run())
    assert job["status"] == "failed" and job["result"]["checks"][0]["status"] == "unknown"
    assert job["result"]["checks"][0]["http_status"] == 200
    assert trace["steps"][0]["http_status"] == 200 and trace["steps"][0]["status"] == "failed"
    assert trace["steps"][0]["error_class"] == (
        "RESPONSE_LIMIT" if failure == "response_limit" else "NETWORK"
    )


def test_retry_creates_a_new_attempt_and_keeps_the_failed_one(portal):
    portal.overrides[INFO] = lambda request: ok({"error": {"code": 403}})

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            failed = await queue(client)
            await run_jobs(app)
            pending_retry = await post(client, f"/api/jobs/{failed['id']}/retry")
            not_yet = await post(client, f"/api/jobs/{pending_retry.json()['id']}/retry")
            portal.overrides.clear()
            await run_jobs(app)
            history = (await client.get("/api/jobs")).json()["jobs"]
            repeat = await post(client, f"/api/jobs/{pending_retry.json()['id']}/retry")
        return failed, pending_retry, not_yet, history, repeat

    failed, pending_retry, not_yet, history, repeat = asyncio.run(run())
    retry = pending_retry.json()
    assert pending_retry.status_code == 201
    assert retry["id"] != failed["id"] and (retry["attempt"], retry["status"]) == (2, "pending")
    assert [(job["id"], job["status"], job["attempt"]) for job in history] == [
        (retry["id"], "succeeded", 2),
        (failed["id"], "failed", 1),
    ]
    assert history[0]["trace_id"] != history[1]["trace_id"]
    assert (not_yet.status_code, not_yet.json()["code"]) == (409, "JOB_NOT_RETRYABLE")
    assert (repeat.status_code, repeat.json()["code"]) == (409, "JOB_NOT_RETRYABLE")


def test_operators_cannot_see_or_control_each_others_jobs_or_schedules(portal):
    async def run():
        async with console() as app, browser(app) as alice, browser(app) as capital, browser(app) as bob:
            for client, name in ((alice, "alice"), (capital, "Alice"), (bob, "bob")):
                await sign_in(client, name)
            job = await queue(alice)
            schedule = (
                await post(alice, "/api/schedules", {**JOB, "interval_seconds": 60, "enabled": True})
            ).json()
            unknown = await post(alice, f"/api/jobs/{'f' * 32}/cancel")
            results = {}
            for name, client in (("Alice", capital), ("bob", bob)):
                results[name] = {
                    "jobs": (await client.get("/api/jobs")).json(),
                    "schedules": (await client.get("/api/schedules")).json(),
                    "health": (await client.get("/api/system/self-health")).json(),
                    "control": [
                        await post(client, f"/api/jobs/{job['id']}/cancel"),
                        await post(client, f"/api/jobs/{job['id']}/retry"),
                        await patch(client, f"/api/schedules/{schedule['id']}", {"enabled": False}),
                    ],
                }
            own = (await alice.get("/api/jobs")).json()
            own_health = (await alice.get("/api/system/self-health")).json()
        return unknown, results, own, own_health

    unknown, results, own, own_health = asyncio.run(run())
    for result in results.values():
        assert (result["jobs"]["total"], result["schedules"]["schedules"]) == (0, [])
        assert result["health"]["worker"]["pending"] == 0
        for response in result["control"]:
            assert (response.status_code, response.json()) == (unknown.status_code, unknown.json())
    assert unknown.status_code == 404
    assert own["total"] == 1 and own["jobs"][0]["status"] == "pending"
    assert own_health["worker"]["pending"] == 1


def test_competing_workers_claim_each_job_exactly_once(portal, isolated_operation_storage):
    async def run():
        async with outbound(portal) as http, runtime(http) as one, runtime(http) as two:
            created = [await one.jobs.create(Actor.of(PORTAL, f"user{n}"), "portal_health") for n in range(4)]
            await asyncio.gather(one.worker.pump(), two.worker.pump(), one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            return created, one.worker.instance, two.worker.instance

    created, first, second = asyncio.run(run())
    assert first != second
    assert table(isolated_operation_storage, "SELECT status, count(*) FROM jobs GROUP BY status") == [
        ("succeeded", 4)
    ]
    assert table(isolated_operation_storage, "SELECT count(*), count(DISTINCT job_id) FROM traces") == [
        (4, 4)
    ]
    # Two probes per job: no job ran twice.
    assert len(portal.sent(HEALTH)) == len(portal.sent(INFO)) == len(created)


def test_due_schedule_dispatches_once_across_workers_and_coalesces_missed_runs(
    portal, isolated_operation_storage
):
    clock = ManualClock()

    async def run():
        async with (
            outbound(portal) as http,
            runtime(http, clock=clock) as one,
            runtime(http, clock=clock) as two,
        ):
            schedule = await one.schedules.create(
                ALICE, ScheduleRequest(kind="portal_health", interval_seconds=60, enabled=True)
            )
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            not_due = table(isolated_operation_storage, "SELECT count(*) FROM jobs")
            clock.advance(61)
            await asyncio.gather(one.worker.pump(), two.worker.pump(), one.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            first = (await one.schedules.page(ALICE)).schedules[0]
            dispatched_at = clock.now()
            clock.advance(3600)  # Sixty missed occurrences while nothing ran.
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            later = (await one.schedules.page(ALICE)).schedules[0]
            jobs = (await one.jobs.page(ALICE, 1, 20)).jobs
            return schedule, not_due, first, dispatched_at, later, jobs

    schedule, not_due, first, dispatched_at, later, jobs = asyncio.run(run())
    assert schedule.next_run_at == clock.now() - timedelta(seconds=3661) + timedelta(seconds=60)
    assert not_due == [(0,)]
    assert len(jobs) == 2 and {job.schedule_id for job in jobs} == {schedule.id}
    assert first.last_job_id == jobs[1].id and first.last_run_at == dispatched_at
    assert first.next_run_at == dispatched_at + timedelta(seconds=60)
    assert later.last_job_id == jobs[0].id and later.next_run_at == clock.now() + timedelta(seconds=60)
    assert [job.status for job in jobs] == ["succeeded", "succeeded"]


def test_schedule_controls_and_results_survive_a_restart(portal):
    async def first_process():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            created = await post(client, "/api/schedules", {**JOB, "interval_seconds": 120, "enabled": True})
            schedule = created.json()
            paused = (await patch(client, f"/api/schedules/{schedule['id']}", {"enabled": False})).json()
            resumed = (await patch(client, f"/api/schedules/{schedule['id']}", {"enabled": True})).json()
            changed = (
                await patch(client, f"/api/schedules/{schedule['id']}", {"interval_seconds": 300})
            ).json()
            await queue(client)
            await run_jobs(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
        return created, paused, resumed, changed, job

    async def second_process():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            schedules = (await client.get("/api/schedules")).json()["schedules"]
            jobs = (await client.get("/api/jobs")).json()["jobs"]
            trace = (await client.get(f"/api/traces/{jobs[0]['trace_id']}")).json()
        return schedules, jobs, trace

    created, paused, resumed, changed, job = asyncio.run(first_process())
    schedules, jobs, trace = asyncio.run(second_process())
    assert created.status_code == 201 and created.json()["enabled"] is True
    assert (paused["enabled"], paused["next_run_at"]) == (False, None)
    assert resumed["enabled"] is True and resumed["next_run_at"] is not None
    assert changed["interval_seconds"] == 300 and changed["updated_at"] >= resumed["updated_at"]
    assert schedules == [changed]
    assert jobs == [job] and job["result"]["status"] == "healthy"
    assert trace["trace"]["status"] == "succeeded" and len(trace["steps"]) == 2


async def abandoned_claim(operations, clock: ManualClock, owner: str = "d" * 32):
    """A worker that claimed a job, started its first step, and then stopped without a trace of
    its process: the state a crash leaves behind."""
    job = await operations.jobs.create(ALICE, "portal_health")
    jobs, traces = JobRepository(), TraceRepository()
    trace_id = new_id()
    async with operations.database.transaction() as session:
        claimed = await jobs.claim(session, job.id, owner, clock.now(), clock.now() + timedelta(seconds=30))
        await traces.start(session, trace_id, ALICE, "jobs.portal_health", clock.now(), job_id=job.id)
        await jobs.attach_trace(session, job.id, trace_id)
    trace = JobTrace(operations.database, traces, trace_id, clock)
    steps = await trace.plan([("Portal health endpoint", "GET", HEALTH), ("Sharing API", "GET", INFO)])
    await trace.start(steps[0])
    return claimed, trace_id


def test_expired_lease_is_recovered_as_interrupted_and_retried_once(portal, isolated_operation_storage):
    clock = ManualClock()

    async def run():
        async with outbound(portal) as http, runtime(http, clock=clock) as operations:
            job, trace_id = await abandoned_claim(operations, clock)
            await operations.worker.pump()
            unexpired = (await operations.jobs.page(ALICE, 1, 20)).jobs
            clock.advance(31)
            await operations.worker.pump()
            await settle(operations.worker)
            recovered = (await operations.jobs.page(ALICE, 1, 20)).jobs
            trace = await operations.traces.detail(ALICE, trace_id)
            async with operations.database.transaction() as session:
                late = await JobRepository().finish(
                    session, job.id, "d" * 32, "succeeded", clock.now(), "Late.", None, None
                )
            after = (await operations.jobs.page(ALICE, 1, 20)).jobs
            return job, unexpired, recovered, trace, late, after

    job, unexpired, recovered, trace, late, after = asyncio.run(run())
    assert [entry.status for entry in unexpired] == ["running"]
    retry, original = recovered
    assert (original.id, original.status) == (job.id, "interrupted")
    assert (retry.attempt, retry.status) == (2, "succeeded")
    assert table(isolated_operation_storage, f"SELECT retry_of FROM jobs WHERE id = '{retry.id}'") == [
        (job.id,)
    ]
    assert trace.trace.status == "interrupted"
    assert [(step.status, step.error_class) for step in trace.steps] == [
        ("interrupted", "INTERRUPTED"),
        ("skipped", None),
    ]
    # The stopped owner can no longer record an outcome over the recovered state.
    assert late is False and after[1].status == "interrupted"


def test_heartbeats_renew_the_lease_of_a_running_job(portal, isolated_operation_storage):
    entered, release = hold(portal, HEALTH)

    async def run():
        timing = WorkerTiming(heartbeat_seconds=0.05)
        async with outbound(portal) as http, runtime(http, timing=timing) as operations:
            await operations.jobs.create(ALICE, "portal_health")
            await operations.worker.pump()
            await entered.wait()
            leases = [table(isolated_operation_storage, "SELECT lease_expires_at FROM jobs")[0][0]]
            await asyncio.sleep(0.3)
            leases.append(table(isolated_operation_storage, "SELECT lease_expires_at FROM jobs")[0][0])
            release.set()
            await settle(operations.worker)
            return leases, job_tasks()

    leases, leftover = asyncio.run(run())
    assert leases[1] > leases[0]
    assert leftover == []


def test_replay_unsafe_work_is_never_requeued_after_an_interruption(
    portal, monkeypatch, isolated_operation_storage
):
    monkeypatch.setattr(HealthCollector, "replay_safe", False)
    clock = ManualClock()

    async def run():
        async with outbound(portal) as http, runtime(http, clock=clock) as operations:
            await abandoned_claim(operations, clock)
            clock.advance(31)
            await operations.worker.pump()

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT status, attempt FROM jobs") == [("interrupted", 1)]


def test_shutdown_interrupts_running_jobs_within_its_budget_and_leaves_no_tasks(
    portal, isolated_operation_storage
):
    entered, _ = hold(portal, HEALTH)

    async def run():
        async with outbound(portal) as http:
            async with runtime(http) as operations:
                await operations.jobs.create(ALICE, "portal_health")
                await operations.worker.pump()
                await entered.wait()
                started = time.monotonic()
            return time.monotonic() - started, job_tasks()

    elapsed, leftover = asyncio.run(run())
    assert elapsed < 3 and leftover == []
    assert table(
        isolated_operation_storage, "SELECT status, attempt, message FROM jobs ORDER BY attempt"
    ) == [
        ("interrupted", 1, "Interrupted: the Console stopped while this job was running."),
        ("pending", 2, "Queued automatically as attempt 2 after an interruption."),
    ]
    assert table(isolated_operation_storage, "SELECT status FROM traces") == [("interrupted",)]
    assert table(isolated_operation_storage, "SELECT status FROM trace_steps ORDER BY number") == [
        ("interrupted",),
        ("skipped",),
    ]


def test_job_time_budget_is_enforced(portal, monkeypatch, isolated_operation_storage):
    monkeypatch.setattr(HealthCollector, "timeout_seconds", 0.2)
    hold(portal, HEALTH)

    async def run():
        async with outbound(portal) as http, runtime(http) as operations:
            await operations.jobs.create(ALICE, "portal_health")
            await operations.worker.pump()
            await settle(operations.worker)
            return (await operations.jobs.page(ALICE, 1, 20)).jobs[0], job_tasks()

    job, leftover = asyncio.run(run())
    assert (job.status, job.message) == ("failed", "The job exceeded its time budget of 0.2 seconds.")
    assert leftover == []
    assert table(
        isolated_operation_storage, "SELECT status, error_class FROM trace_steps ORDER BY number"
    ) == [
        ("failed", "TIMEOUT"),
        ("skipped", None),
    ]


def test_admission_gate_holds_limits_across_competing_runtimes(
    portal, monkeypatch, isolated_operation_storage
):
    """SQLite evidence only: on PostgreSQL the same gate is a SELECT ... FOR UPDATE row lock,
    whose SQL is rendered in test_storage; live PostgreSQL contention remains unverified."""
    clock = ManualClock()

    async def attempt(call):
        try:
            await call
            return "queued"
        except OperationsError as refusal:
            return refusal.code

    entered, release = hold(portal, HEALTH)

    async def run():
        async with (
            outbound(portal) as http,
            runtime(http, clock=clock) as one,
            runtime(http, clock=clock) as two,
        ):
            services = (one, two)
            request = ScheduleRequest(kind="portal_health", interval_seconds=60, enabled=True)
            schedules = await asyncio.gather(
                *(attempt(services[n % 2].schedules.create(BOB, request)) for n in range(12))
            )
            # Five due schedules dispatched by two workers and four manual queues compete for Bob's
            # three slots; held probes keep claimed jobs active while they compete.
            clock.advance(61)
            await asyncio.gather(
                one.worker.pump(),
                two.worker.pump(),
                *(attempt(services[n % 2].jobs.create(BOB, "portal_health")) for n in range(4)),
            )
            bob_active = table(isolated_operation_storage, "SELECT count(*) FROM jobs WHERE actor = 'bob'")
            release.set()
            await asyncio.gather(settle(one.worker), settle(two.worker))
            jobs = await asyncio.gather(
                *(attempt(services[n % 2].jobs.create(ALICE, "portal_health")) for n in range(10))
            )
            # Alice's three are pending; the global queue then has room for four more.
            monkeypatch.setattr("app.operations.policy.MAX_PENDING_JOBS", 7)
            others = await asyncio.gather(
                *(
                    attempt(services[n % 2].jobs.create(Actor.of(PORTAL, f"user{n}"), "portal_health"))
                    for n in range(8)
                )
            )
            return schedules, bob_active, jobs, others

    schedules, bob_active, jobs, others = asyncio.run(run())
    assert (schedules.count("queued"), schedules.count("SCHEDULE_LIMIT")) == (5, 7)
    assert bob_active == [(3,)]
    assert (jobs.count("queued"), jobs.count("JOB_LIMIT")) == (3, 7)
    assert (others.count("queued"), others.count("QUEUE_FULL")) == (4, 4)
    assert table(isolated_operation_storage, "SELECT count(*) FROM jobs WHERE status = 'pending'") == [(7,)]


BOB = Actor.of(PORTAL, "bob")


def test_worker_only_collects_recovers_and_prunes_its_configured_portal(portal):
    """A reused database may hold a different Portal's work; a collector cannot target it
    using this process's configured URL, even when the canonical usernames match."""
    other_url = "https://other.example.test/portal"
    other_actor = Actor.of(other_url, "alice")
    other_portal = FakePortal()
    clock = ManualClock()

    async def run():
        async with (
            outbound(portal) as http,
            outbound(other_portal) as other_http,
            runtime(http, clock=clock) as one,
            operations_runtime(
                settings().model_copy(update={"portal_url": other_url}),
                other_http,
                asyncio.Semaphore(4),
                clock=clock,
            ) as two,
        ):
            old = await two.jobs.create(other_actor, "portal_health")
            await two.worker.pump()
            await settle(two.worker)
            old = (await two.jobs.page(other_actor, 1, 20)).jobs[0]
            queued = await two.jobs.create(other_actor, "portal_health")
            crashed = await two.jobs.create(other_actor, "portal_health")
            schedule = await two.schedules.create(
                other_actor, ScheduleRequest(kind="portal_health", interval_seconds=60, enabled=True)
            )
            request_trace = new_id()
            async with two.database.transaction() as session:
                await JobRepository().claim(
                    session, crashed.id, "d" * 32, clock.now(), clock.now() + timedelta(seconds=30)
                )
                await TraceRepository().start(
                    session,
                    request_trace,
                    other_actor,
                    "content.search",
                    clock.now(),
                    lease_expires_at=clock.now() + timedelta(minutes=5),
                )
            clock.advance(31 * 24 * 3600)
            current = await one.jobs.create(ALICE, "portal_health")
            await one.worker.pump()
            await settle(one.worker)
            foreign = (await two.jobs.page(other_actor, 1, 20)).jobs
            untouched = await two.traces.detail(other_actor, request_trace)
            retained = await two.traces.detail(other_actor, old.trace_id)
            schedule_before = (await two.schedules.page(other_actor)).schedules[0]
            assert {job.id: job.status for job in foreign} == {
                old.id: "succeeded",
                queued.id: "pending",
                crashed.id: "running",
            }
            assert untouched.trace.status == "running" and retained is not None
            assert schedule_before.id == schedule.id and schedule_before.last_job_id is None
            assert len(other_portal.sent(HEALTH)) == len(other_portal.sent(INFO)) == 1
            assert len(portal.sent(HEALTH)) == len(portal.sent(INFO)) == 1

            # Its own runtime can recover, dispatch, collect, and prune these same rows.
            await two.worker.pump()
            await settle(two.worker)
            recovered = await two.traces.detail(other_actor, request_trace)
            retained = await two.traces.detail(other_actor, old.trace_id)
            current = (await one.jobs.page(ALICE, 1, 20)).jobs[0]
            assert recovered.trace.status == "interrupted" and retained is None
            assert current.status == "succeeded"
            assert len(other_portal.sent(HEALTH)) >= 2

    asyncio.run(run())


def test_self_health_reports_own_queue_and_storage_and_anonymous_liveness(portal):
    async def run():
        async with console() as app:
            async with browser(app) as anonymous, browser(app, cookie="forged-session") as forged:
                liveness = await anonymous.get("/api/system/self-health")
                ended = await forged.get("/api/system/self-health")
            async with browser(app) as client:
                await sign_in(client)
                await queue(client)
                queued = (await client.get("/api/system/self-health")).json()
                await run_jobs(app)
                finished = (await client.get("/api/system/self-health")).json()
        return liveness, ended, queued, finished

    liveness, ended, queued, finished = asyncio.run(run())
    assert liveness.json() == {"status": "ok", "mode": "local-read-only"}
    assert (ended.status_code, ended.json()["code"]) == (401, "SESSION_EXPIRED")
    assert set(queued) == {"checked_at", "storage", "worker", "limitations", "scope"}
    assert queued["storage"] == {
        "status": "available",
        "engine": "sqlite",
        "schema_version": SchemaMigrator().head,
        "message": queued["storage"]["message"],
    }
    assert "PostgreSQL" in queued["storage"]["message"]
    assert (queued["worker"]["status"], queued["worker"]["pending"]) == ("stopped", 1)
    assert "disabled by configuration" in queued["worker"]["message"]
    assert finished["worker"]["pending"] == 0 and finished["worker"]["last_success_at"] is not None
    assert any("SQLite" in text for text in queued["limitations"]) and "alice" in queued["scope"]


def test_enabled_worker_runs_queued_jobs_on_scheduler_ticks_and_stops_cleanly(portal):
    async def run():
        async with console(worker_enabled=True) as app, browser(app) as client:
            await sign_in(client)
            state = (await client.get("/api/system/self-health")).json()["worker"]["status"]
            job = await queue(client)
            async with asyncio.timeout(10):
                while (await client.get("/api/jobs")).json()["jobs"][0]["status"] != "succeeded":
                    await asyncio.sleep(0.05)
            scheduler = app.state.operations.worker
        return state, job, scheduler.running, job_tasks()

    state, job, still_running, leftover = asyncio.run(run())
    assert state == "running" and job["status"] == "pending"
    assert still_running is False and leftover == []


def test_public_health_signed_in_reads_and_collectors_share_one_outbound_gate(portal):
    active = peak = 0
    release = asyncio.Event()

    async def counted(request):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        try:
            await release.wait()
            return portal.default(request)
        finally:
            active -= 1

    for path in (HEALTH, INFO, "sharing/rest/search"):
        portal.overrides[path] = counted

    async def run():
        async with console() as app, browser(app) as anonymous, browser(app) as client:
            await sign_in(client)
            await queue(client)
            # Two public probes, six signed-in searches, and one collector probe want
            # nine slots against the shared gate of eight: the peak must equal the
            # gate size, proving all of them share the one gate.
            pending = [
                asyncio.create_task(anonymous.get("/api/health/overview")),
                *(
                    asyncio.create_task(client.get("/api/content", params={"q": f"term{n}"}))
                    for n in range(6)
                ),
                asyncio.create_task(app.state.operations.worker.pump()),
            ]
            async with asyncio.timeout(5):
                while active < 8:
                    await asyncio.sleep(0.01)
            await asyncio.sleep(0.2)
            waiting = peak
            release.set()
            responses = await asyncio.gather(*pending)
            await settle(app)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
        return waiting, responses, job

    waiting, responses, job = asyncio.run(run())
    assert waiting == peak == 8
    assert all(response.status_code == 200 for response in responses if response is not None)
    assert job["status"] == "succeeded"


def test_retention_prunes_old_records_and_records_its_policy(portal, isolated_operation_storage):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            await client.get("/api/content/" + "a" * 32)
            await queue(client)
            await run_jobs(app)
        later = ManualClock()
        later.advance(31 * 24 * 3600)
        async with outbound(portal) as http, runtime(http, clock=later) as operations:
            await operations.worker.pump()

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT count(*) FROM traces") == [(0,)]
    assert table(isolated_operation_storage, "SELECT count(*) FROM jobs") == [(0,)]
    [(policy, traces_deleted, jobs_deleted)] = table(
        isolated_operation_storage, "SELECT policy, traces_deleted, jobs_deleted FROM retention_runs"
    )
    assert (traces_deleted, jobs_deleted) == (2, 1) and "30 days" in policy
