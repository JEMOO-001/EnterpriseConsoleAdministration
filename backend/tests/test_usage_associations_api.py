"""Actual association routes and grants; every external peer remains synthetic."""

import asyncio
from datetime import datetime

import pytest

from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.storage import CollectionStorage
from tests.fixture_database_metrics import COMPLETE
from tests.fixture_host_metrics import COMPLETE_SOURCE
from tests.operations_support import COOKIE, browser, ok, persisted_text, sign_in, sign_out, table
from tests.test_monitoring_api import SERVER
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_metric_collector import OWNER, configuration, metric_console

ENDPOINT = "/api/monitoring/history/associations"
RESOURCE = "services/private.MapServer"
REPORT = "private-report-name"
CATALOG = "/server/admin/usagereports"
DATA = CATALOG + "/" + REPORT + "/data"
REGISTRATIONS = "sharing/rest/portals/org1/servers"


def parameters():
    return {
        "source": "gis",
        "report_ref": opaque_reference(REPORT, "gis", "report"),
        "resource_ref": opaque_reference(RESOURCE, "gis", "resource"),
    }


def configured(**changes):
    return configuration(
        inventory_targets=[SERVER],
        usage_resource_associations=[
            {
                "server_source": "gis",
                "resource_uri": RESOURCE,
                "metrics": [
                    {"kind": "database", "source": COMPLETE},
                    {"kind": "host", "source": COMPLETE_SOURCE},
                ],
            }
        ],
        **changes,
    )


@pytest.fixture(autouse=True)
def no_metric_sampling_or_collection_save(monkeypatch):
    async def forbidden(*args, **kwargs):
        raise AssertionError("A configured relation must not sample metrics or retain native history.")

    monkeypatch.setattr(DatabaseMetricRuntime, "read", forbidden)
    monkeypatch.setattr(HostMetricRuntime, "read", forbidden)
    monkeypatch.setattr(CollectionStorage, "save", forbidden)


def assert_safe(response):
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    for private in (
        RESOURCE,
        REPORT,
        SERVER.public_url,
        SERVER.admin_url,
        "complete-agent.fixture.test",
        "synthetic.invalid",
        "synthetic-database-reader",
        "source_fingerprint",
        "history_source_ref",
        "organization_id",
        "registration_id",
        "separate-server-credential",
    ):
        assert private not in response.text


def test_visible_configured_relations_are_private_traced_and_never_sample_or_save_history(
    portal, isolated_operation_storage
):
    async def run():
        async with metric_console(configured(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters())
            assert response.status_code == 200, response.text
            body = response.json()
            assert set(body) == {
                "source",
                "report_ref",
                "resource_ref",
                "source_checked_at",
                "checked_at",
                "destinations",
                "basis",
                "dependency_status",
                "historical_association",
                "interpretation",
            }
            assert {key: body[key] for key in parameters()} == parameters()
            assert body["destinations"] == [
                {"kind": "database", "source": COMPLETE},
                {"kind": "host", "source": COMPLETE_SOURCE},
            ]
            assert body["basis"] == "current_backend_configuration"
            assert body["dependency_status"] == body["historical_association"] == "not_established"
            assert len(body["interpretation"]) == 4
            captured = datetime.fromisoformat(body["source_checked_at"])
            checked = datetime.fromisoformat(body["checked_at"])
            assert captured.utcoffset() is not None and captured <= checked
            assert_safe(response)
            recent = portal.calls[before:]
            assert sum(portal.path(request) == DATA for request in recent) == 2
            assert sum(portal.path(request) == REGISTRATIONS for request in recent) == 3
            assert all(request.url.host in {"example.test", "gis.example"} for request in recent)
            assert all(
                request.method == "GET" or request.url.path.endswith("generateToken") for request in recent
            )
            trace_id = response.headers["x-console-trace-id"]
            detail = await client.get("/api/traces/" + trace_id)
            assert detail.status_code == 200
            assert detail.json()["trace"]["operation"] == "monitoring.report"
            assert detail.json()["steps"]
            async with browser(app) as other:
                await sign_in(other, "Fixture-owner")
                assert (await other.get("/api/traces/" + trace_id)).status_code == 404
            for name in ("monitoring_collections", "usage_history_series", "metric_collections"):
                assert table(isolated_operation_storage, "SELECT COUNT(*) FROM " + name) == [(0,)]
            stored = persisted_text(isolated_operation_storage)
            assert RESOURCE not in stored and REPORT not in stored
            assert "separate-server-credential" not in stored
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


def test_narrower_runtime_catalog_omits_only_the_unauthorized_destination(portal):
    async def run():
        async with metric_console(configured(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            # Settings still grant the alias; the active runtime no longer does.
            app.state.host_metrics._grants = frozenset()
            response = await client.get(ENDPOINT, params=parameters())
            assert response.status_code == 200, response.text
            assert response.json()["destinations"] == [{"kind": "database", "source": COMPLETE}]
            assert COMPLETE_SOURCE not in response.text
            assert_safe(response)
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


def test_configuration_does_not_grant_access_and_empty_results_do_not_disclose_hidden_mappings(portal):
    async def run():
        config = configured()
        async with metric_console(config, portal) as (app, connector, agent), browser(app) as client:
            results = []
            for username in ("Fixture-owner", "fixture-reader", OWNER):
                if username == OWNER:
                    config.database_metric_read_grants = [
                        grant.model_copy(update={"portal_url": "https://foreign.test/portal"})
                        for grant in config.database_metric_read_grants
                    ]
                    config.host_metric_read_grants = [
                        grant.model_copy(update={"portal_url": "https://foreign.test/portal"})
                        for grant in config.host_metric_read_grants
                    ]
                await sign_in(client, username)
                response = await client.get(ENDPOINT, params=parameters())
                assert response.status_code == 200, response.text
                assert response.json()["destinations"] == []
                assert_safe(response)
                results.append(response.json()["interpretation"])
                await sign_out(client)
            config.usage_resource_associations = []
            await sign_in(client, OWNER)
            empty = await client.get(ENDPOINT, params=parameters())
            assert empty.status_code == 200 and empty.json()["destinations"] == []
            assert all(notes == empty.json()["interpretation"] for notes in results)
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("state", ["anonymous", "expired"])
def test_unauthenticated_requests_do_not_contact_native_sources(portal, monkeypatch, state):
    async def run():
        async with metric_console(configured(), portal) as (app, connector, agent), browser(app) as client:
            if state == "expired":
                await sign_in(client, OWNER)
                store = app.state.auth_service._store
                record = store.find(client.cookies[COOKIE])
                monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS + 1)
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters())
            assert response.status_code == (403 if state == "anonymous" else 401)
            assert "destinations" not in response.json()
            assert_safe(response)
            assert len(portal.calls) == before and not connector.connections and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize(
    "invalid", ["missing", "source", "report_ref", "resource_ref", "extra", "url", "raw_resource"]
)
def test_input_is_exact_bounded_and_generic_before_native_contact(portal, invalid):
    async def run():
        async with metric_console(configured(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            params = parameters()
            if invalid == "missing":
                params.pop("resource_ref")
            elif invalid in ("source", "report_ref", "resource_ref"):
                params = [*params.items(), (invalid, params[invalid])]
            elif invalid == "extra":
                params["url"] = "https://private.invalid/private-sensitive"
            elif invalid == "url":
                params["source"] = "https://private.invalid/private-sensitive"
            else:
                params["resource_ref"] = RESOURCE
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert "destinations" not in response.json() and "private.invalid" not in response.text
            assert_safe(response)
            assert len(portal.calls) == before and not connector.connections and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("missing", ["report", "resource", "final_report"])
def test_current_native_visibility_is_required_even_when_a_mapping_exists(portal, missing):
    original = portal.overrides[CATALOG]
    catalog_reads = 0

    def catalog(request):
        nonlocal catalog_reads
        catalog_reads += 1
        return ok({"metrics": []}) if missing == "report" or catalog_reads == 2 else original(request)

    if missing in ("report", "final_report"):
        portal.overrides[CATALOG] = catalog

    async def run():
        async with metric_console(configured(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            params = parameters()
            if missing == "resource":
                params["resource_ref"] = opaque_reference("services/other.MapServer", "gis", "resource")
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == (404 if missing == "resource" else 503)
            assert response.json()["code"] == (
                "USAGE_ASSOCIATION_RESOURCE_NOT_VISIBLE"
                if missing == "resource"
                else "USAGE_ASSOCIATION_SOURCE_NOT_VISIBLE"
            )
            assert "destinations" not in response.json()
            assert_safe(response)
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["mapping", "grant", "source", "registration", "sign_out", "expiry"])
def test_changes_during_final_native_read_withhold_every_selected_destination(portal, monkeypatch, ending):
    async def run():
        config = configured()
        reached, release = asyncio.Event(), asyncio.Event()
        original = portal.overrides[DATA]
        reads = 0

        async def held(request):
            nonlocal reads
            reads += 1
            if reads == 2:
                reached.set()
                await release.wait()
            return original(request)

        portal.overrides[DATA] = held
        async with metric_console(config, portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            pending = asyncio.create_task(client.get(ENDPOINT, params=parameters()))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                if ending == "mapping":
                    config.usage_resource_associations = []
                    expected = (409, "USAGE_ASSOCIATION_CONFIGURATION_CHANGED")
                elif ending == "grant":
                    config.database_metric_read_grants = []
                    expected = (403, "METRIC_COLLECTION_GRANT")
                elif ending == "source":
                    runtime = app.state.database_metrics
                    source = runtime._sources[COMPLETE]
                    runtime._sources[COMPLETE] = source.model_copy(
                        update={
                            "connection": source.connection.model_copy(update={"database": "replacement"})
                        }
                    )
                    expected = (403, "METRIC_SOURCE_CHANGED")
                elif ending == "registration":
                    portal.overrides[REGISTRATIONS] = lambda _: ok(
                        {
                            "servers": [
                                {
                                    "id": "replacement-registration",
                                    "url": SERVER.public_url,
                                    "adminUrl": SERVER.admin_url,
                                }
                            ]
                        }
                    )
                    expected = (503, "LOG_CONTEXT_SOURCE_NOT_VERIFIED")
                elif ending == "sign_out":
                    await sign_out(client)
                    expected = (401, "SESSION_EXPIRED")
                else:
                    store = app.state.auth_service._store
                    record = store.find(client.cookies[COOKIE])
                    monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS + 1)
                    expected = (401, "SESSION_EXPIRED")
                release.set()
                response = await asyncio.wait_for(pending, 5)
                assert (response.status_code, response.json()["code"]) == expected
                assert "destinations" not in response.json()
                assert COMPLETE not in response.text and COMPLETE_SOURCE not in response.text
                assert_safe(response)
                assert not connector.connections and not agent.contacts
            finally:
                release.set()
                if not pending.done():
                    pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(run())
