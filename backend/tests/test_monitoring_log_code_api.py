"""Manual code reads on real migrated ASGI/session/storage composition, synthetic peers only."""

import asyncio
import json

import pytest
from sqlalchemy import select, update

from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.logs.console_logs import ConsoleLogReader
from app.monitoring.logs.log_center import LogCenterRuntime
from app.monitoring.logs.log_source_identity import iis_source_selector
from app.monitoring.models import LogRequest
from app.monitoring.storage import CollectionRepository
from app.operations.records import Actor
from app.operations.trace_store import TraceRepository
from app.storage.database import StorageUnavailable
from app.storage.schema import monitoring_collections
from tests.operations_support import PORTAL, browser, console, ok, persisted_text, sign_in, sign_out
from tests.test_host_metric_api import KEY, TARGET, host_console
from tests.test_monitoring_api import SERVER, log_page, window
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_log_context_api import arrived, pool_clear
from tests.test_monitoring_tail import signed_socket

ENDPOINT = "/api/logs"
PRIVATE = "PRIVATE_CODE_FILTER_SENTINEL"


async def payloads(app):
    async with app.state.operations.database.transaction() as session:
        return list((await session.execute(select(monitoring_collections.c.report))).scalars())


def test_manual_portal_range_retains_canonical_selection_and_safe_matching_groups_across_restart(
    portal, isolated_operation_storage
):
    async def run():
        body = log_page()
        event = body["logMessages"][0]
        body["logMessages"] = [
            event,
            event,
            {**event, "code": 124},
            {**event, "code": 125},
            {**event, "code": "123", "message": PRIVATE},
        ]
        portal.overrides["portaladmin/logs/query"] = lambda _: ok(body)
        async with console() as app, browser(app) as client, browser(app) as other:
            await sign_in(client)
            response = await client.get(ENDPOINT, params=window(codes=" 00123 - 00124 "))
            assert response.status_code == 200, response.text
            inspection = response.json()
            assert inspection["applied_codes"] == "123-124" and not inspection["result"]["complete"]
            assert inspection["result"]["scanned"] == 5
            assert [event["code"] for event in inspection["result"]["logs"]] == [123, 123, 124]
            assert sorted(group["count"] for group in inspection["patterns"]) == [1, 2]
            request = portal.sent("portaladmin/logs/query")[-1]
            assert json.loads(request.url.params["filter"])["codes"] == ["123-124"]
            assert request.url.params["federatedServers"] == ""
            trace_id = response.headers["x-console-trace-id"]
            for name in ("bob", "Alice"):
                await sign_in(other, name)
                assert (await other.get("/api/traces/" + trace_id)).status_code == 404
                assert (
                    await other.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
                ).json() is None
            before = len(portal.calls)
            saved = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            assert saved.status_code == 200 and saved.json()["report"]["applied_codes"] == "123-124"
            assert len(portal.calls) == before
            assert PRIVATE not in response.text + persisted_text(isolated_operation_storage)
            pool_clear(app)
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            saved = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            assert saved.status_code == 200 and saved.json()["report"]["applied_codes"] == "123-124"
            assert len(portal.calls) == before
            pool_clear(app)

    asyncio.run(run())


def test_configured_server_exact_codes_use_distinct_scoped_credential_and_no_native_range(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params=window(source="gis", codes="00123,9003"))
            assert response.status_code == 200 and response.json()["applied_codes"] == "123,9003"
            assert response.json()["result"]["complete"]
            [request] = portal.sent("/server/admin/logs/query")
            assert json.loads(request.url.params["filter"])["codes"] == [123, 9003]
            assert request.headers["X-Esri-Authorization"].endswith("separate-server-credential")
            assert not request.headers.get("cookie") and "token" not in request.url.params
            assert "separate-server-credential" not in response.text
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("field", list(LogRequest.model_fields))
def test_manual_singleton_duplicates_are_refused_before_source_or_history_read(portal, field):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            values = window(source="Portal", codes="123")
            values.setdefault(field, "WARNING" if field == "level" else "")
            params = [*values.items(), (field, values[field])]
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT", response.text
            assert len(portal.calls) == before and await payloads(app) == []
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("codes", ["-123", "2-1", "123,", "١٢٣", "0" * 256 + "1", ",".join(["123"] * 17)])
def test_invalid_manual_code_selection_is_safe_and_precontact(portal, codes):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=window(codes=codes))
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert "result" not in response.json() and len(portal.calls) == before
            assert await payloads(app) == []
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize(
    "source,codes", [("gis", "123-123"), ("gis", "1-999999"), ("Console", "123"), ("IIS", "123")]
)
def test_unsupported_sources_refuse_before_grants_configuration_history_or_remote_contact(
    portal, monkeypatch, source, codes
):
    def forbidden(*args, **kwargs):
        raise AssertionError("Unsupported code selection must precede native grants and configuration.")

    async def forbidden_window(*args, **kwargs):
        raise AssertionError("Unsupported code selection must precede private history.")

    monkeypatch.setattr(LogCenterRuntime, "_iis_sources", forbidden)
    monkeypatch.setattr(HostMetricRuntime, "catalog", forbidden)
    monkeypatch.setattr(HostMetricRuntime, "configuration", forbidden)
    monkeypatch.setattr(TraceRepository, "window", forbidden_window)

    async def run():
        async with host_console() as (app, _, agent, accesses), browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            selector = iis_source_selector(KEY, TARGET) if source == "IIS" else source
            response = await client.get(ENDPOINT, params=window(source=selector, codes=codes))
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT", response.text
            assert len(portal.calls) == before and not accesses and not agent.contacts
            assert await payloads(app) == []
            pool_clear(app)

    asyncio.run(run())


def test_direct_console_reader_revalidates_bypassed_nonempty_codes_before_history(portal, monkeypatch):
    async def forbidden(*args, **kwargs):
        raise AssertionError("Direct Console reads must reject codes before storage access.")

    monkeypatch.setattr(TraceRepository, "window", forbidden)

    async def run():
        async with console() as app:
            reader = ConsoleLogReader(
                app.state.operations.database, TraceRepository(), Actor.of(PORTAL, "alice"), lambda: None
            )
            query = LogRequest.model_validate(window(source="Console")).model_copy(update={"codes": "00123"})
            with pytest.raises(ValueError, match="native codes"):
                await reader.read(query)
            pool_clear(app)

    asyncio.run(run())


def test_legacy_saved_payload_does_not_infer_missing_selector_from_kept_codes(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params=window(codes="123"))
            assert response.status_code == 200
            [raw] = await payloads(app)
            legacy = json.loads(raw)
            del legacy["report"]["applied_codes"]
            async with app.state.operations.database.transaction() as session:
                await session.execute(update(monitoring_collections).values(report=json.dumps(legacy)))
            before = len(portal.calls)
            response = await client.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            assert response.status_code == 200 and response.json()["report"]["applied_codes"] == ""
            assert response.json()["report"]["result"]["logs"][0]["code"] == 123
            assert len(portal.calls) == before
            pool_clear(app)

    asyncio.run(run())


def test_actual_websocket_rejects_manual_only_codes_before_native_contact(portal):
    async def run():
        async with console() as app, signed_socket(app) as (_, socket):
            assert (await socket.receive())["type"] == "websocket.accept"
            before = len(portal.calls)
            await socket.send({"source": "Portal", "codes": "123"})
            assert (await socket.receive())["code"] == 4400
            assert len(portal.calls) == before and await payloads(app) == []
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["read", "save"])
@pytest.mark.parametrize("ending", ["sign_out", "expiry", "cancel"])
def test_filtered_late_results_and_insert_are_withheld_on_actual_session_end_or_cancel(
    portal, monkeypatch, phase, ending
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            previous = await client.get(ENDPOINT, params=window(codes="123"))
            assert previous.status_code == 200
            [prior_payload] = await payloads(app)
            reached, release = asyncio.Event(), asyncio.Event()
            if phase == "read":
                original = portal.overrides["portaladmin/logs/query"]

                async def hold(request):
                    reached.set()
                    await release.wait()
                    return original(request)

                portal.overrides["portaladmin/logs/query"] = hold
            else:
                original = CollectionRepository.save

                async def hold(repository, *args, **kwargs):
                    result = await original(repository, *args, **kwargs)
                    reached.set()
                    await release.wait()
                    return result

                monkeypatch.setattr(CollectionRepository, "save", hold)
            task = asyncio.create_task(client.get(ENDPOINT, params=window(codes="123,124")))
            try:
                await arrived(reached)
                if ending == "sign_out":
                    await sign_out(client)
                elif ending == "expiry":
                    store = app.state.auth_service._store
                    now = store._clock()
                    store._clock = lambda: now + store.IDLE_SECONDS + 1
                else:
                    task.cancel()
                if ending != "cancel":
                    release.set()
                async with asyncio.timeout(5):
                    [result] = await asyncio.gather(task, return_exceptions=True)
                if ending == "cancel":
                    assert isinstance(result, asyncio.CancelledError)
                else:
                    assert result.status_code == 401 and "result" not in result.json()
                assert await payloads(app) == [prior_payload]
                pool_clear(app)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_filtered_post_insert_storage_failure_rolls_back_without_returning_payload(portal, monkeypatch):
    original = CollectionRepository.save

    async def fail_after_insert(repository, *args, **kwargs):
        await original(repository, *args, **kwargs)
        raise StorageUnavailable()

    monkeypatch.setattr(CollectionRepository, "save", fail_after_insert)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params=window(codes="123"))
            assert response.status_code == 503 and "result" not in response.json()
            assert await payloads(app) == []
            pool_clear(app)

    asyncio.run(run())
