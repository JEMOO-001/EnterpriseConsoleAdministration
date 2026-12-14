"""Real Logs Center routes, sessions, storage and native host runtime with synthetic HTTP only."""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select

from app.agent import IisW3cParser
from app.agent.models import IisTelemetry
from app.monitoring.hosts.host_models import ConfiguredHostSource, HostConnectionSettings
from app.monitoring.storage import CollectionRepository
from app.operations.records import Actor, TraceOutcome
from app.operations.trace_store import TraceRepository
from app.storage.schema import monitoring_collections
from tests.operations_support import PORTAL, FakePortal, browser, console, route_outbound, sign_in, sign_out
from tests.test_host_metric_api import (
    KEY,
    PRIVATE,
    SECRET,
    TARGET,
    SyntheticAgent,
    SyntheticStream,
    grant,
    host_console,
    payload,
    source,
)
from tests.test_monitoring_api import window

pytestmark = pytest.mark.usefixtures("portal")
NEW_TARGET = "https://remapped-private-agent.example"


@pytest.fixture
def portal(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


def iis_payload():
    body = payload()
    checked_at = datetime.fromisoformat(body["checked_at"])
    values = ((200, 0, 0, 0), (403, 0, 0, 0), (500, 1500, 2, 0), (503, "-", 0, 64), ("-", "-", "-", "-"))
    rows = []
    for index, (status, duration, substatus, win32) in enumerate(values):
        time = checked_at - timedelta(minutes=5 - index)
        rows.append(
            f"{time:%Y-%m-%d %H:%M:%S} {duration} {status} {substatus} {win32} "
            "/private-native-route private-native-user 10.9.8.7"
        )
    raw = (
        "#Fields: date time time-taken sc-status sc-substatus sc-win32-status cs-uri-stem cs-username c-ip\n"
        + "\n".join(rows)
        + "\n"
    )
    file = IisW3cParser().parse(raw.encode(), "resource-00000001")
    body["iis"] = IisTelemetry(checked_at=checked_at, files=(file,)).model_dump(mode="json")
    return body


async def iis_selector(client):
    response = await client.get("/api/monitoring/sources")
    assert response.status_code == 200
    [entry] = [entry for entry in response.json() if entry["kind"] == "iis"]
    assert re.fullmatch(r"IIS:[0-9a-f]{40}", entry["key"])
    return entry["key"]


async def collection_payloads(app):
    async with app.state.operations.database.transaction() as session:
        return list((await session.execute(select(monitoring_collections.c.report))).scalars())


async def collection_count(app):
    async with app.state.operations.database.transaction() as session:
        return (await session.execute(select(func.count()).select_from(monitoring_collections))).scalar_one()


async def seed_console_trace(app, number, actor, status, *, duration=None):
    clock = datetime.now(UTC) - timedelta(minutes=5)
    repository = TraceRepository()
    async with app.state.operations.database.transaction() as session:
        await repository.start(
            session, f"{number:032x}", actor, "content.search", clock - timedelta(seconds=1)
        )
        assert await repository.finish(
            session,
            f"{number:032x}",
            TraceOutcome(
                status, "private-stored-summary", "NETWORK" if status == "failed" else None, duration
            ),
            clock,
        )


def remap(runtime):
    runtime._sources[KEY] = ConfiguredHostSource(
        key=KEY,
        connection=HostConnectionSettings(base_url=NEW_TARGET, read_key=SecretStr(SECRET)),
    )


def test_catalog_has_console_and_only_exact_granted_iis_without_contacts_or_connection_disclosure(portal):
    async def run():
        hidden = ConfiguredHostSource(key="hidden-agent", connection=source().connection)
        async with host_console(sources=[source(), hidden]) as (app, runtime, agent, accesses):
            for username, expected_iis in (("alice", 1), ("Alice", 0), ("bob", 0)):
                async with browser(app) as client:
                    await sign_in(client, username)
                    before = len(portal.calls)
                    response = await client.get("/api/monitoring/sources")
                    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
                    entries = response.json()
                    assert [entry["key"] for entry in entries if entry["kind"] != "iis"] == [
                        "Portal",
                        "Console",
                    ]
                    assert len([entry for entry in entries if entry["kind"] == "iis"]) == expected_iis
                    assert all(
                        not entry["live_tail"] and not entry["usage_reports"]
                        for entry in entries
                        if entry["kind"] in {"console", "iis"}
                    )
                    assert len(portal.calls) == before and agent.contacts == []
                    assert all(
                        private not in response.text for private in (TARGET, SECRET, PRIVATE, "hidden-agent")
                    )
            assert accesses and set(accesses) == {KEY}
        async with (
            host_console(grants=[grant(portal="https://different.example/portal")]) as (
                app,
                runtime,
                agent,
                accesses,
            ),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/sources")
            assert not any(entry["kind"] == "iis" for entry in response.json())
            assert not accesses and not agent.contacts

    asyncio.run(run())


def test_console_route_reads_private_native_traces_without_http_and_retains_only_warnings(portal):
    async def run():
        async with console() as app, browser(app) as alice:
            await sign_in(alice)
            actor = Actor.of(PORTAL, "alice")
            for number, status, duration in ((1, "failed", None), (2, "cancelled", 0), (3, "succeeded", 17)):
                await seed_console_trace(app, number, actor, status, duration=duration)
            await seed_console_trace(app, 4, Actor.of(PORTAL, "Alice"), "failed")
            await seed_console_trace(app, 5, Actor.of("https://other.example/portal", "alice"), "failed")
            before = len(portal.calls)
            response = await alice.get("/api/logs", params=window(source="Console", level="DEBUG"))
            assert response.status_code == 200 and len(portal.calls) == before
            body = response.json()
            assert {event["key"] for event in body["result"]["logs"]} == {
                f"Console:{number:032x}" for number in (1, 2, 3)
            }
            assert {event["elapsed_value"] for event in body["result"]["logs"]} == {None, 0, 17}
            assert all(
                event["elapsed_unit"] == "ms" and event["code"] is None for event in body["result"]["logs"]
            )
            assert "private-stored-summary" not in response.text and PORTAL not in response.text
            trace = await alice.get("/api/traces/" + response.headers["x-console-trace-id"])
            assert trace.status_code == 200 and trace.json()["steps"] == []
            stored = await alice.get("/api/monitoring/latest", params={"source": "Console", "kind": "logs"})
            assert stored.status_code == 200 and stored.json()["id"] == body["retained_id"]
            saved = stored.json()["report"]
            assert {event["level"] for event in saved["result"]["logs"]} == {"WARNING", "SEVERE"}
            assert not saved["result"]["complete"] and any(
                "Retention omitted" in note for note in saved["result"]["limitations"]
            )
            assert "private-stored-summary" not in " ".join(await collection_payloads(app))
            exact = await alice.get(
                "/api/logs", params=window(source="Console", level="DEBUG", request_id=f"{1:032x}")
            )
            assert [event["request_ref"] for event in exact.json()["result"]["logs"]] == [f"trace-{1:032x}"]
            for username in ("Alice", "bob"):
                async with browser(app) as other:
                    await sign_in(other, username)
                    latest = await other.get(
                        "/api/monitoring/latest", params={"source": "Console", "kind": "logs"}
                    )
                    assert latest.status_code == 200 and latest.json() is None
                    exact = await other.get(
                        "/api/logs", params=window(source="Console", request_id=f"{1:032x}")
                    )
                    assert exact.status_code == 200 and exact.json()["result"]["logs"] == []

    asyncio.run(run())


def test_iis_routes_use_real_native_runtime_preserve_partial_zero_null_and_save_private_warnings(portal):
    async def run():
        async with (
            host_console(agent=SyntheticAgent(iis_payload())) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            selector = await iis_selector(client)
            before = len(portal.calls)
            response = await client.get("/api/logs", params=window(source=selector, level="DEBUG"))
            assert response.status_code == 200 and len(agent.contacts) == 1 and len(portal.calls) == before
            body = response.json()
            assert not body["result"]["complete"] and body["result"]["scanned"] == 5
            assert {(event["code"], event["elapsed_value"]) for event in body["result"]["logs"]} == {
                (200, 0),
                (403, 0),
                (500, 1500),
                (503, None),
                (None, None),
            }
            assert all(event["elapsed_unit"] == "ms" for event in body["result"]["logs"])
            assert all(
                observation["health"] == "unknown" and observation["availability"] == "limited"
                for observation in body["result"]["observations"]
            )
            assert any("requested historical window" in note for note in body["result"]["limitations"])
            assert agent.streams[0].closed
            request = agent.contacts[0]
            assert str(request.url) == TARGET + "/v1/telemetry" and not request.url.query
            assert request.headers["x-agent-read-key"] == SECRET
            assert "cookie" not in request.headers and "authorization" not in request.headers
            latest = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": selector})
            assert latest.status_code == 200 and latest.json()["id"] == body["retained_id"]
            saved = latest.json()["report"]
            assert len(saved["result"]["logs"]) == 4 and {
                event["level"] for event in saved["result"]["logs"]
            } == {"SEVERE", "WARNING"}
            assert any("Retention omitted" in note for note in saved["result"]["limitations"])
            private_text = response.text + latest.text + " ".join(await collection_payloads(app))
            assert all(
                value not in private_text
                for value in (
                    TARGET,
                    SECRET,
                    PRIVATE,
                    "private-native-route",
                    "private-native-user",
                    "10.9.8.7",
                )
            )
            runtime._grants = frozenset()
            denied = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": selector})
            assert denied.status_code == 403 and denied.json()["code"] == "HOST_READ_DENIED"

    asyncio.run(run())


def test_hidden_and_unknown_iis_selectors_fail_before_configuration_agent_or_collection_lookup(
    portal, monkeypatch
):
    async def no_collection(*args, **kwargs):
        pytest.fail("A denied IIS selector accessed private collection storage.")

    monkeypatch.setattr(CollectionRepository, "save", no_collection)
    monkeypatch.setattr(CollectionRepository, "latest", no_collection)

    async def run():
        async with (
            host_console() as (app, runtime, agent, accesses),
            browser(app) as owner,
            browser(app) as denied,
        ):
            await sign_in(owner)
            hidden = await iis_selector(owner)
            await sign_in(denied, "bob")
            accesses.clear()
            before = len(portal.calls)
            errors = []
            for selector in (hidden, "IIS:" + "a" * 40):
                response = await denied.get("/api/logs", params=window(source=selector))
                latest = await denied.get(
                    "/api/monitoring/latest", params={"kind": "logs", "source": selector}
                )
                assert response.status_code == latest.status_code == 403
                errors.extend((response.json(), latest.json()))
            assert all(error == errors[0] for error in errors) and errors[0]["code"] == "HOST_READ_DENIED"
            assert not accesses and not agent.contacts and len(portal.calls) == before

    asyncio.run(run())


def test_remapped_connection_changes_alias_and_cannot_reveal_saved_previous_target(portal):
    async def run():
        async with (
            host_console(agent=SyntheticAgent(iis_payload())) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            old = await iis_selector(client)
            observed = await client.get("/api/logs", params=window(source=old))
            assert observed.status_code == 200 and observed.json()["retained_id"]
            remap(runtime)
            new = await iis_selector(client)
            assert old != new
            hidden = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": old})
            assert hidden.status_code == 403 and "retained_id" not in hidden.text
            empty = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": new})
            assert empty.status_code == 200 and empty.json() is None
            observed_new = await client.get("/api/logs", params=window(source=new))
            assert (
                observed_new.status_code == 200
                and observed_new.json()["retained_id"] != observed.json()["retained_id"]
            )
            assert [str(request.url) for request in agent.contacts] == [
                TARGET + "/v1/telemetry",
                NEW_TARGET + "/v1/telemetry",
            ]
            current = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": new})
            assert current.json()["id"] == observed_new.json()["retained_id"]
            assert await collection_count(app) == 2
            assert all(value not in current.text for value in (TARGET, NEW_TARGET, SECRET))

    asyncio.run(run())


@pytest.mark.parametrize("change", ["remap", "grant"])
def test_latest_withholds_saved_iis_when_current_source_changes_during_storage_read(
    portal, monkeypatch, change
):
    original = CollectionRepository.latest

    async def run():
        async with (
            host_console(agent=SyntheticAgent(iis_payload())) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            selector = await iis_selector(client)
            observed = await client.get("/api/logs", params=window(source=selector))
            assert observed.status_code == 200
            read_saved = False

            async def change_after_read(repository, session, *args, **kwargs):
                nonlocal read_saved
                saved = await original(repository, session, *args, **kwargs)
                assert saved is not None and saved.id == observed.json()["retained_id"]
                read_saved = True
                if change == "remap":
                    remap(runtime)
                else:
                    runtime._grants = frozenset()
                return saved

            monkeypatch.setattr(CollectionRepository, "latest", change_after_read)
            response = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": selector})
            assert read_saved and response.status_code == 403
            assert "report" not in response.json() and "result" not in response.json()
            assert len(agent.contacts) == 1 and await collection_count(app) == 1

    asyncio.run(run())


def test_queued_iis_read_rechecks_target_identity_after_gate_wait_before_any_http(portal):
    async def run():
        async with (
            host_console(agent=SyntheticAgent(iis_payload())) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            old = await iis_selector(client)
            admitted = asyncio.Event()
            original = runtime._admission.acquire

            async def mark_admitted():
                result = await original()
                admitted.set()
                return result

            runtime._admission.acquire = mark_admitted
            permits = runtime._gate._value
            for _ in range(permits):
                await runtime._gate.acquire()
            pending = asyncio.create_task(client.get("/api/logs", params=window(source=old)))
            released = False
            try:
                async with asyncio.timeout(3):
                    await admitted.wait()
                    remap(runtime)
                    for _ in range(permits):
                        runtime._gate.release()
                    released = True
                    response = await pending
                assert response.status_code == 403 and response.json()["code"] == "HOST_READ_DENIED"
                assert not agent.contacts and await collection_count(app) == 0
            finally:
                if not released:
                    for _ in range(permits):
                        runtime._gate.release()
                if not pending.done():
                    pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(run())


def test_grant_removed_while_agent_stream_waits_withholds_result_and_saves_nothing(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(iis_payload()).encode()], arrived=arrived, release=release)
        async with (
            host_console(agent=SyntheticAgent(stream=stream)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            selector = await iis_selector(client)
            pending = asyncio.create_task(client.get("/api/logs", params=window(source=selector)))
            try:
                async with asyncio.timeout(3):
                    await arrived.wait()
                    runtime._grants = frozenset()
                    release.set()
                    response = await pending
                assert response.status_code == 403 and "result" not in response.json()
                assert stream.closed and len(agent.contacts) == 1 and await collection_count(app) == 0
            finally:
                release.set()
                if not pending.done():
                    pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("revocation", ["grant", "signout"])
def test_late_revocation_after_collection_insert_rolls_back_and_withholds_payload(
    portal, monkeypatch, revocation
):
    original = CollectionRepository.save

    async def run():
        async with (
            host_console(agent=SyntheticAgent(iis_payload())) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            selector = await iis_selector(client)
            inserted = False

            async def revoke_after_insert(repository, session, *args, **kwargs):
                nonlocal inserted
                saved = await original(repository, session, *args, **kwargs)
                inserted = True
                if revocation == "grant":
                    runtime._grants = frozenset()
                else:
                    await sign_out(client)
                return saved

            monkeypatch.setattr(CollectionRepository, "save", revoke_after_insert)
            async with asyncio.timeout(3):
                response = await client.get("/api/logs", params=window(source=selector))
            assert inserted and response.status_code == (403 if revocation == "grant" else 401)
            assert "result" not in response.json() and "retained_id" not in response.json()
            assert await collection_count(app) == 0 and agent.streams[0].closed

    asyncio.run(run())


@pytest.mark.parametrize(
    "filters",
    [
        {"machine": "private-host"},
        {"service": "private-service"},
        {"user": "private-user"},
        {"request_id": "a" * 32},
        {"component": "REST"},
        {"to_time": "future"},  # resolved when the test runs, not when the file is collected
    ],
)
def test_iis_unsupported_or_future_input_fails_before_configuration_and_agent_contact(portal, filters):
    if filters.get("to_time") == "future":
        filters = {"to_time": (datetime.now(UTC) + timedelta(minutes=10)).isoformat()}

    async def run():
        async with host_console() as (app, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            selector = await iis_selector(client)
            accesses.clear()
            before = len(portal.calls)
            response = await client.get("/api/logs", params=window(source=selector, **filters))
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert not accesses and not agent.contacts and len(portal.calls) == before
            assert await collection_count(app) == 0

    asyncio.run(run())
