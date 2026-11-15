"""Real ASGI/session/migrated SQLite; synthetic saved collector results, never live I/O."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import delete, select, update

from app.health.collector import HealthCollector
from app.health.models import ProbeResult
from app.operations.job_store import JobRepository
from app.operations.records import Actor, JobRecord, new_id
from app.storage.schema import alert_events, alert_heads, alert_previews, jobs
from tests.operations_support import (
    COOKIE,
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    post,
    route_outbound,
    settings,
    sign_in,
)


def test_upgrade_from_previous_schema_preserves_saved_reverse_index(tmp_path):
    from sqlalchemy import insert

    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator
    from app.storage.schema import reference_edges, reference_runs, reference_sources

    class PreviousSchema(SchemaMigrator):
        @property
        def head(self):
            return "0013_reverse_reference_index"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        now = ManualClock().now()
        location = DatabaseLocation.sqlite_file(tmp_path / "previous-index.sqlite3")
        previous = Database(location, migrator=PreviousSchema())
        assert await previous.open()
        async with previous.transaction() as session:
            await session.execute(
                insert(reference_runs).values(
                    id="a" * 32,
                    portal=PORTAL,
                    actor="alice",
                    actor_key="alice",
                    revision=7,
                    status="complete",
                    cursor_created_ms=17,
                    cursor_offset=1,
                    tie_uncertain=False,
                    pages_completed=2,
                    parsed_sources=1,
                    limited_sources=0,
                    unsupported_sources=0,
                    unreadable_sources=0,
                    edge_count=1,
                    started_at=now,
                    updated_at=now,
                )
            )
            await session.execute(
                insert(reference_sources).values(
                    run_id="a" * 32,
                    source_id="b" * 32,
                    type_code="web_map",
                    state="parsed",
                    created_ms=17,
                    modified_ms=18,
                    observed_at=now,
                )
            )
            await session.execute(
                insert(reference_edges).values(
                    run_id="a" * 32,
                    source_id="b" * 32,
                    target_id="c" * 32,
                )
            )
            before = [
                (await session.execute(select(table))).all()
                for table in (reference_runs, reference_sources, reference_edges)
            ]
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        assert (await upgraded.status()).schema_version == "0030_alert_quiet_hours_notifications"
        async with upgraded.transaction() as session:
            after = [
                (await session.execute(select(table))).all()
                for table in (reference_runs, reference_sources, reference_edges)
            ]
            assert after == before
            for table in (alert_heads, alert_events, alert_previews):
                assert (await session.execute(select(table))).all() == []
        await upgraded.close()

    asyncio.run(run())


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


async def seed(app, states, *, owner="alice", other="healthy", job_status=None, edit=None, start=300):
    clock = app.state.operations.alerts.clock
    actor = Actor.of(PORTAL, owner)
    identifiers = []
    for number, state in enumerate(states):
        at = clock.now() - timedelta(seconds=start - number * 30)
        trace = new_id()
        checks = [
            ProbeResult(
                id=probe,
                name="Synthetic",
                layer="Platform",
                endpoint=f"{PORTAL}/{path}",
                checked_at=at,
                status=value,
                duration_ms=1,
                message="private-native-message-do-not-copy",
            )
            for probe, path, value in (
                ("portal", "portaladmin/healthCheck", state),
                ("sharing", "sharing/rest/info", other),
            )
        ]
        # Production collector serialization/coherence, including succeeded-with-DOWN
        # and failed-with-a-valid-DOWN when the other probe is Unknown.
        outcome = HealthCollector(None, settings(), asyncio.Semaphore(4))._outcome(trace, checks)
        import json

        body = json.loads(outcome.result)
        # _outcome uses wall time; align the synthetic saved job with its explicit clock.
        body["checked_at"] = (at + timedelta(seconds=1)).isoformat()
        body["refresh_available_at"] = body["checked_at"]
        if edit:
            edit(body)
        result = json.dumps(body)
        identifier = new_id()
        record = JobRecord(
            id=identifier,
            kind="portal_health",
            actor=actor,
            status=job_status or outcome.status,
            created_at=at - timedelta(seconds=2),
            started_at=at - timedelta(seconds=1),
            updated_at=at + timedelta(seconds=2),
            finished_at=at + timedelta(seconds=2),
            trace_id=trace,
            result=result,
        )
        async with app.state.operations.database.transaction() as session:
            await JobRepository().insert(session, record)
            # insert() creates queued fields only; seed the synthetic terminal witness explicitly.
            await session.execute(
                update(jobs)
                .where(jobs.c.id == identifier)
                .values(
                    started_at=record.started_at,
                    finished_at=record.finished_at,
                    trace_id=trace,
                    result=result,
                )
            )
        identifiers.append(identifier)
    return identifiers


async def preview(client, anchor, revision=0, probe="portal"):
    response = await post(
        client,
        "/api/alerts/preview",
        {
            "probe": probe,
            "anchor_id": anchor,
            "revision": revision,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def apply(client, ticket):
    return await post(client, "/api/alerts/evaluate", {"preview_id": ticket["id"], "confirm": True})


async def opened(app, client):
    anchor = (await seed(app, ["down"] * 3))[-1]
    ticket = await preview(client, anchor)
    response = await apply(client, ticket)
    assert response.status_code == 200, response.text
    assert response.json()["outcome"] == "opened"
    return ticket, response.json()


def test_down_success_jobs_open_once_with_durable_private_inbox_receipt_and_no_native_calls(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native_before = len(peer.calls)
            ticket, event = await opened(app, client)
            assert ticket["proposed"] == "opened"
            assert ticket["evidence"]["decision"] == "down"
            assert event["inbox"] is True and event["active_alert"] == event["id"]
            assert (await apply(client, ticket)).status_code == 409
            receipt = (await client.get(f"/api/alerts/previews/{ticket['id']}")).json()
            assert receipt["state"] == "applied" and receipt["result"] == event
            history = (await client.get("/api/alerts/history")).json()
            assert history["events"] == [event] and history["next_start"] == -1
            status = (await client.get("/api/alerts")).json()
            assert status["rules"][0]["active_alert"] == event["id"]
            assert status["latest_job_id"] == ticket["evidence"]["anchor_id"]
            assert len(peer.calls) == native_before
            async with app.state.operations.database.transaction() as session:
                payloads = (await session.execute(select(alert_events.c.payload))).scalars().all()
            assert "private-native-message" not in str(payloads) and PORTAL not in str(payloads)

    asyncio.run(run())


async def fill_policy(app, client, state):
    clock = app.state.operations.alerts.clock
    anchor = (await seed(app, [state] * 3))[-1]
    first = None
    for revision in range(100):
        if revision:
            clock.advance(30)
            anchor = (await seed(app, [state], start=10))[-1]
        response = await apply(client, await preview(client, anchor, revision))
        assert response.status_code == 200, response.text
        assert response.json()["revision"] == revision + 1
        first = first or response.json()
    return first


def test_full_active_policy_reserves_one_recovery_without_forgetting_history_or_duplicate_inbox(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native_before = len(peer.calls)
            opening = await fill_policy(app, client, "down")
            async with app.state.operations.database.transaction() as session:
                original = (await session.execute(select(alert_events))).all()
                assert len(original) == 100
            for sample in ("unknown", "down"):
                clock.advance(120)
                anchor = (await seed(app, [sample] * 3, start=90))[-1]
                refusal = await post(
                    client,
                    "/api/alerts/preview",
                    {
                        "probe": "portal",
                        "anchor_id": anchor,
                        "revision": 100,
                    },
                )
                assert refusal.status_code == 409 and refusal.json()["code"] == "ALERT_CAPACITY"
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
            first = await preview(client, anchor, 100)
            second = await preview(client, anchor, 100)
            assert first["proposed"] == second["proposed"] == "recovered"
            responses = await asyncio.gather(apply(client, first), apply(client, second))
            assert sorted(response.status_code for response in responses) == [200, 409]
            saved = next(response.json() for response in responses if response.status_code == 200)
            assert saved["revision"] == 101 and saved["outcome"] == "recovered"
            assert saved["inbox"] is True and saved["alert_id"] == opening["id"]
            assert saved["active_alert"] is None and saved["active_since"] is None
            current = (await client.get("/api/alerts")).json()["rules"][0]
            assert current["revision"] == 101 and current["active_alert"] is None
            assert current["last_evaluation"] == saved
            winning_ticket = first if responses[0].status_code == 200 else second
            receipt = (await client.get(f"/api/alerts/previews/{winning_ticket['id']}")).json()
            assert receipt["state"] == "applied" and receipt["result"] == saved
            assert (await apply(client, winning_ticket)).status_code == 409
            assert (await client.get("/api/alerts/history?start=100")).json()["events"] == [opening]
            async with app.state.operations.database.transaction() as session:
                after = (await session.execute(select(alert_events))).all()
                assert len(after) == 101
                assert {row.id: row for row in after if row.id != saved["id"]} == {
                    row.id: row for row in original
                }
            clock.advance(120)
            newer = (await seed(app, ["down"] * 3, start=90))[-1]
            refusal = await post(
                client,
                "/api/alerts/preview",
                {
                    "probe": "portal",
                    "anchor_id": newer,
                    "revision": 101,
                },
            )
            assert refusal.status_code == 409 and refusal.json()["code"] == "ALERT_CAPACITY"
            assert len(peer.calls) == native_before

    asyncio.run(run())


def test_full_active_policy_reserved_recovery_still_rolls_back_on_final_session_loss(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            opening = await fill_policy(app, client, "down")
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
            ticket = await preview(client, anchor, 100)
            service = app.state.operations.alerts
            original_save = service.repository.save
            store = app.state.auth_service._store
            record = store.find(client.cookies.get(COOKIE))
            async with app.state.operations.database.transaction() as session:
                before = [
                    (await session.execute(select(table))).all() for table in (alert_heads, alert_events)
                ]

            async def lose_authority(*args):
                await original_save(*args)
                store.expire(record.key)

            monkeypatch.setattr(service.repository, "save", lose_authority)
            assert (await apply(client, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                assert [
                    (await session.execute(select(table))).all() for table in (alert_heads, alert_events)
                ] == before
                assert (
                    await session.execute(
                        select(alert_previews.c.result).where(alert_previews.c.id == ticket["id"])
                    )
                ).scalar_one() is None
            monkeypatch.setattr(service.repository, "save", original_save)
            await sign_in(client)
            assert (await client.get(f"/api/alerts/previews/{ticket['id']}")).status_code == 404
            recovered = await apply(client, await preview(client, anchor, 100))
            assert recovered.status_code == 200
            assert recovered.json()["revision"] == 101 and recovered.json()["alert_id"] == opening["id"]

    asyncio.run(run())


def test_full_closed_policy_cannot_use_the_recovery_reserve_to_open_an_alert(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await fill_policy(app, client, "healthy")
            clock.advance(120)
            anchor = (await seed(app, ["down"] * 3, start=90))[-1]
            refusal = await post(
                client,
                "/api/alerts/preview",
                {
                    "probe": "portal",
                    "anchor_id": anchor,
                    "revision": 100,
                },
            )
            assert refusal.status_code == 409 and refusal.json()["code"] == "ALERT_CAPACITY"
            current = (await client.get("/api/alerts")).json()["rules"][0]
            assert current["revision"] == 100 and current["active_alert"] is None
            async with app.state.operations.database.transaction() as session:
                assert len((await session.execute(select(alert_events.c.id))).all()) == 100

    asyncio.run(run())


@pytest.mark.parametrize("other,status", [("healthy", "succeeded"), ("unknown", "failed")])
def test_job_status_is_not_probe_health(peer, other, status):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3, other=other, job_status=status))[-1]
            assert (await preview(client, anchor))["proposed"] == "opened"

    asyncio.run(run())


@pytest.mark.parametrize(
    "states",
    [
        ["down"],
        ["down", "down"],
        ["down", "healthy", "down"],
        ["down", "unknown", "down"],
        ["down", "degraded", "down"],
    ],
)
def test_gaps_and_insufficient_distinct_jobs_remain_unknown(peer, states):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, states))[-1])
            result = (await apply(client, ticket)).json()
            assert result["outcome"] == "unknown"
            assert result["active_alert"] is None and result["inbox"] is False

    asyncio.run(run())


@pytest.mark.parametrize(
    "damage",
    [
        "naive",
        "future",
        "duplicate",
        "endpoint",
        "portal",
        "trace",
        "scope",
        "readonly",
        "overall",
        "missing",
    ],
)
def test_malformed_saved_evidence_never_becomes_down(peer, damage):
    def edit(body):
        if damage == "naive":
            body["checks"][0]["checked_at"] = "2026-10-24T00:00:00"
        elif damage == "future":
            body["checks"][0]["checked_at"] = "2100-01-01T00:00:00Z"
        elif damage == "duplicate":
            body["checks"][1] = body["checks"][0]
        elif damage == "endpoint":
            body["checks"][0]["endpoint"] = "https://other.test/private"
        elif damage == "portal":
            body["portal_url"] = "https://other.test/portal"
        elif damage == "trace":
            body["trace_id"] = "a" * 32
        elif damage == "scope":
            body["scope"] = "An unrelated collection"
        elif damage == "readonly":
            body["read_only"] = False
        elif damage == "overall":
            body["status"] = "healthy"
        else:
            del body["checks"][0]["status"]

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3, edit=edit))[-1])
            assert ticket["evidence"]["decision"] == "unknown"
            assert {row["state"] for row in ticket["evidence"]["observations"]} == {"unknown"}

    asyncio.run(run())


@pytest.mark.parametrize("status", ["cancelled", "interrupted"])
def test_interrupted_or_cancelled_result_is_not_complete_collection(peer, status):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3, job_status=status))[-1])
            assert ticket["proposed"] == "unknown"

    asyncio.run(run())


def test_unknown_never_settles_active_alert_two_newer_healthy_jobs_do(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, first = await opened(app, client)
            clock.advance(60)
            anchor = (await seed(app, ["unknown"], start=30))[-1]
            second = (await apply(client, await preview(client, anchor, 1))).json()
            assert second["outcome"] == "unknown" and second["active_alert"] == first["id"]
            assert second["inbox"] is False
            clock.advance(120)
            anchor = (await seed(app, ["healthy", "healthy"], start=60))[-1]
            third = (await apply(client, await preview(client, anchor, 2))).json()
            assert third["outcome"] == "recovered" and third["active_alert"] is None
            assert third["alert_id"] == first["id"]
            assert third["inbox"] is True

    asyncio.run(run())


@pytest.mark.parametrize("drift", ["new_job", "prune", "result", "expiry", "rollback"])
def test_changed_snapshot_or_clock_refuses_without_event(peer, drift):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3))[-1]
            ticket = await preview(client, anchor)
            if drift == "new_job":
                await seed(app, ["down"], start=30)
            elif drift == "prune":
                async with app.state.operations.database.transaction() as session:
                    await session.execute(delete(jobs).where(jobs.c.id == anchor))
            elif drift == "result":
                async with app.state.operations.database.transaction() as session:
                    await session.execute(update(jobs).where(jobs.c.id == anchor).values(result=None))
            else:
                clock.advance(120 if drift == "expiry" else -1)
            assert (await apply(client, ticket)).status_code == 409
            assert (await client.get("/api/alerts/history")).json()["events"] == []

    asyncio.run(run())


def test_concurrent_confirmations_have_one_commit_and_second_preview_becomes_stale(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3))[-1]
            first = await preview(client, anchor)
            second = await preview(client, anchor)
            responses = await asyncio.gather(apply(client, first), apply(client, second))
            assert sorted(response.status_code for response in responses) == [200, 409]
            assert len((await client.get("/api/alerts/history")).json()["events"]) == 1

    asyncio.run(run())


@pytest.mark.parametrize("winner", ["old", "new", "revoked_old"])
def test_delayed_unknown_apply_and_fresh_preview_share_one_revision_fence(peer, monkeypatch, winner):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as old, browser(app) as fresh:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(old)
            await sign_in(fresh)
            native_before = len(peer.calls)
            anchor = (await seed(app, ["down"] * 3))[-1]
            first = await preview(old, anchor)
            service = app.state.operations.alerts
            original = service._apply
            entered, release = asyncio.Event(), asyncio.Event()

            async def delayed(actor, session_ref, identifier, confirm):
                if identifier == first["id"]:
                    entered.set()
                    await release.wait()
                return await original(actor, session_ref, identifier, confirm)

            monkeypatch.setattr(service, "_apply", delayed)
            pending = asyncio.create_task(apply(old, first))
            try:
                await asyncio.wait_for(entered.wait(), 2)
                # These real reads precede the delayed write; neither is a serial barrier.
                status = (await fresh.get("/api/alerts")).json()
                assert status["rules"][0]["revision"] == 0
                assert (await fresh.get("/api/alerts/history")).json()["events"] == []
                second = await preview(fresh, anchor, status["rules"][0]["revision"])
                assert second["id"] != first["id"]
                if winner == "old":
                    release.set()
                    first_reply = await pending
                    second_reply = await apply(fresh, second)
                    assert [first_reply.status_code, second_reply.status_code] == [200, 409]
                    saved = first_reply.json()
                else:
                    if winner == "revoked_old":
                        store = app.state.auth_service._store
                        store.expire(store.find(old.cookies.get(COOKIE)).key)
                        release.set()
                        first_reply = await pending
                        second_reply = await apply(fresh, second)
                    else:
                        second_reply = await apply(fresh, second)
                        release.set()
                        first_reply = await pending
                    assert [first_reply.status_code, second_reply.status_code] == [
                        401 if winner == "revoked_old" else 409,
                        200,
                    ]
                    saved = second_reply.json()
                assert saved["revision"] == 1 and saved["outcome"] == "opened"
                assert saved["inbox"] is True
                assert (await fresh.get("/api/alerts/history")).json()["events"] == [saved]
                async with app.state.operations.database.transaction() as session:
                    assert (await session.execute(select(alert_events.c.id))).scalars().all() == [saved["id"]]
                    assert (await session.execute(select(alert_heads.c.revision))).scalars().all() == [1]
                    results = (await session.execute(select(alert_previews.c.result))).scalars().all()
                    assert sum(value is not None for value in results) == 1
                assert len(peer.calls) == native_before
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_receipts_are_session_bound_history_is_exact_owner_and_portal_private(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as bob:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, event = await opened(app, client)
            await sign_in(bob, "Alice")
            assert (await bob.get("/api/alerts/history")).json()["events"] == []
            assert (await bob.get(f"/api/alerts/previews/{ticket['id']}")).status_code == 404
            assert (await apply(bob, ticket)).status_code == 404
            await sign_in(bob, "alice")
            assert (await bob.get("/api/alerts/history")).json()["events"] == [event]
            assert (await bob.get(f"/api/alerts/previews/{ticket['id']}")).status_code == 404
            service = app.state.operations.alerts
            other = await service.status(Actor.of("https://other.test/portal", "alice"), lambda: None)
            assert all(row.revision == 0 for row in other.rules)

    asyncio.run(run())


def test_active_obligation_survives_job_pruning_and_service_restart(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, event = await opened(app, client)
            async with app.state.operations.database.transaction() as session:
                await session.execute(delete(jobs))
            await app.state.operations.database.close()
            assert await app.state.operations.database.open()
            status = (await client.get("/api/alerts")).json()
            assert status["latest_job_id"] is None
            assert status["rules"][0]["active_alert"] == event["id"]
            assert status["rules"][0]["active_evidence"] == event["evidence"]
            assert (await client.get("/api/alerts/history")).json()["events"] == [event]

    asyncio.run(run())


def test_atomic_final_authority_failure_rolls_back_all_local_changes(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3))[-1])
            service = app.state.operations.alerts

            original = service.repository.save
            store = app.state.auth_service._store
            record = store.find(client.cookies.get(COOKIE))

            async def expire_after_save(*args):
                await original(*args)
                store.expire(record.key)

            monkeypatch.setattr(service.repository, "save", expire_after_save)
            assert (await apply(client, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(alert_heads))).all() == []
                assert (await session.execute(select(alert_events))).all() == []
                assert (await session.execute(select(alert_previews.c.result))).scalar_one() is None

    asyncio.run(run())


@pytest.mark.parametrize("confirm", [False, 1, "true", None])
def test_confirmation_is_literal_boolean_true_and_no_query_or_extra_fields(peer, confirm):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            response = await post(
                client, "/api/alerts/evaluate", {"preview_id": "a" * 32, "confirm": confirm}
            )
            assert response.status_code == 422
            assert (await client.get("/api/alerts?actor=bob")).status_code == 422
            assert (await client.get("/api/alerts/history?start=1")).status_code == 422
            assert (await client.post("/api/alerts/preview", json={})).status_code == 403

    asyncio.run(run())


@pytest.mark.parametrize("condition", ["old", "tied", "reversed", "duplicate_trace"])
def test_recent_strictly_ordered_independent_observations_are_required(peer, condition):
    async def run():
        import json

        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            identifiers = await seed(app, ["down"] * 3, start=3600 if condition == "old" else 300)
            if condition != "old":
                async with app.state.operations.database.transaction() as session:
                    rows = (await session.execute(select(jobs).order_by(jobs.c.finished_at))).all()
                    for number, row in enumerate(rows):
                        body = json.loads(row.result)
                        if condition == "duplicate_trace":
                            body["trace_id"] = identifiers[0]
                        else:
                            at = clock.now() - timedelta(
                                seconds=290 if condition == "tied" else 245 + number * 10
                            )
                            for check in body["checks"]:
                                check["checked_at"] = at.isoformat()
                            body["checked_at"] = (at + timedelta(seconds=1)).isoformat()
                        await session.execute(
                            update(jobs)
                            .where(jobs.c.id == row.id)
                            .values(
                                started_at=clock.now() - timedelta(seconds=301),
                                created_at=clock.now() - timedelta(seconds=302),
                                # Finish after every synthetic observation, still retaining completion order.
                                finished_at=clock.now() - timedelta(seconds=200 - number * 10),
                                trace_id=body["trace_id"],
                                result=json.dumps(body),
                            )
                        )
            ticket = await preview(client, identifiers[-1])
            assert ticket["evidence"]["decision"] == "unknown"
            if condition != "old":
                assert {item["state"] for item in ticket["evidence"]["observations"]} == {"down"}

    asyncio.run(run())


def test_newer_down_observations_do_not_duplicate_an_active_notification(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, first = await opened(app, client)
            clock.advance(120)
            anchor = (await seed(app, ["down"] * 3, start=90))[-1]
            event = (await apply(client, await preview(client, anchor, 1))).json()
            assert event["outcome"] == "unchanged"
            assert event["inbox"] is False and event["alert_id"] == first["id"]
            assert event["active_alert"] == first["id"]

    asyncio.run(run())


def test_preview_expiry_and_apply_cancellation_have_honest_receipt_recovery(peer, monkeypatch):
    async def run():
        from app.alerts.service import AlertService

        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3))[-1]
            ticket = await preview(client, anchor)
            clock.advance(120)
            assert (await client.get(f"/api/alerts/previews/{ticket['id']}")).json()["state"] == "expired"
            ticket = await preview(client, anchor)
            service = app.state.operations.alerts
            original = service.repository.save
            entered, release = asyncio.Event(), asyncio.Event()

            async def held_save(*args):
                await original(*args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(service.repository, "save", held_save)
            store = app.state.auth_service._store
            record = store.find(client.cookies.get(COOKIE))
            lease = store.lease(record)
            pending = asyncio.create_task(
                service.apply(
                    Actor.of(PORTAL, "alice"), lease.session_reference(), ticket["id"], lease.confirm
                )
            )
            await asyncio.wait_for(entered.wait(), 2)
            pending.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await pending
            # The framework drained the atomic owned write; the caller lost its response.
            restarted = AlertService(app.state.operations.database, clock)
            receipt = await restarted.receipt(
                Actor.of(PORTAL, "alice"), lease.session_reference(), ticket["id"], lease.confirm
            )
            assert receipt.state == "applied" and receipt.result.outcome == "opened"
            assert len((await client.get("/api/alerts/history")).json()["events"]) == 1

    asyncio.run(run())


def test_active_alert_downgrade_is_refused_and_preview_capacity_does_not_forget_history(peer):
    async def run():
        from app.storage.migrations import SchemaMigrator

        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, event = await opened(app, client)
            async with app.state.operations.database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="active private alerts"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0013_reverse_reference_index")
                    )
            clock.advance(60)
            anchor = (await seed(app, ["down"], start=30))[-1]
            for _ in range(8):
                await preview(client, anchor, 1)
            refusal = await post(
                client, "/api/alerts/preview", {"probe": "portal", "anchor_id": anchor, "revision": 1}
            )
            assert refusal.status_code == 409 and refusal.json()["code"] == "PREVIEW_CAPACITY"
            assert (await client.get("/api/alerts/history")).json()["events"] == [event]
            clock.advance(120)
            assert (await preview(client, anchor, 1))["state"] == "preview"

    asyncio.run(run())
