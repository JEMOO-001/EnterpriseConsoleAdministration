"""Portal indexer and license observations through the real route, run, client, traces and snapshots."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import insert

from app.inventory import platform
from app.inventory.client import InventoryClient
from app.inventory.run import CollectionRun
from app.inventory.service import InventoryService
from app.operations.records import Actor, new_id
from app.storage.schema import inventory_snapshots
from tests.operations_support import (
    PORTAL,
    browser,
    console,
    ok,
    persisted_text,
    post,
    route_outbound,
    settle,
    sign_in,
    sign_out,
)
from tests.test_inventory import SENTINEL, SERVER, EnterprisePortal
from tests.test_inventory_collector import collector_settings

INDEXER = "portaladmin/system/indexer/status"
LICENSE = "portaladmin/license"


@pytest.fixture
def enterprise(monkeypatch):
    portal = EnterprisePortal()
    route_outbound(monkeypatch, portal)
    return portal


async def inspect(**options):
    async with console(**options) as app, browser(app) as client:
        await sign_in(client)
        response = await client.get("/api/inventory")
        assert response.status_code == 200, response.text
        return response


def catalog(report, category):
    [result] = [c for c in report["catalogs"] if c["category"] == category]
    return result


def rows(report, category):
    return {r["name"]: r for r in report["resources"] if r["category"] == category}


def test_two_fixed_reads_project_only_allowlisted_facts_with_unknown_health(
    enterprise, isolated_operation_storage, caplog
):
    caplog.set_level(logging.DEBUG)
    response = asyncio.run(inspect(inventory_targets=[SERVER]))
    report = response.json()
    portal_reads = [enterprise.path(r) for r in enterprise.calls if r.url.host == "example.test"]
    # Platform reads run first, before the unchanged machine/federation sequence.
    assert portal_reads[portal_reads.index(INDEXER) :][:3] == [INDEXER, LICENSE, "portaladmin/machines"]
    for path in (INDEXER, LICENSE):
        [request] = enterprise.sent(path)
        assert request.method == "GET" and request.url.host == "example.test"
        assert dict(request.url.params) == {"f": "json"}
        assert request.headers["X-Esri-Authorization"] == "Bearer synthetic-token-alice"
    assert not any("indexer" in p or "license" in p for p in portal_reads if p not in (INDEXER, LICENSE))

    indexes = rows(report, "indexes")
    assert set(indexes) == {"users", "groups", "search", "Index synchronization status"}
    assert indexes["users"]["facts"]["Database minus index"] == "0"
    assert indexes["users"]["facts"]["Counts at observation"] == "Equal"
    assert indexes["search"]["facts"]["Database minus index"] == "1"
    assert indexes["search"]["facts"]["Counts at observation"] == "Different"
    assert indexes["Index synchronization status"]["facts"]["Reported syncStatus"] == "true"
    assert (catalog(report, "indexes")["count"], catalog(report, "indexes")["complete"]) == (3, True)

    licenses = rows(report, "licenses")
    assert set(licenses) == {
        "License summary",
        "creatorUT",
        "fieldApps",
        "arcgisNavigator",
        "workflowManager",
        "notebooks",
    }
    summary = licenses["License summary"]["facts"]
    assert summary["Current registered members"] == "12" and summary["License version"] == "11.4"
    creator = licenses["creatorUT"]["facts"]
    assert creator["Entitlement group"] == "User types"
    assert creator["Current registered members"] == "5" and creator["Maximum registered members"] == "50"
    assert creator["Expiration relative to read start"] == "More than 30 days after the Console read start"
    assert set(licenses["notebooks"]["facts"]) == {
        "Entitlement group",
        "Entitlement ID",
        "Reported expiration",
        "Reported expiration (epoch milliseconds)",
        "Expiration relative to read start",
    }
    assert (catalog(report, "licenses")["count"], catalog(report, "licenses")["complete"]) == (5, True)

    platform_rows = [r for r in report["resources"] if r["category"] in ("indexes", "licenses")]
    assert all(o["health"] == "unknown" for r in platform_rows for o in r["observations"])
    assert all(r["target"] == "Portal" for r in platform_rows)
    for private in (SENTINEL, "itemId", "licenseString", "licenseManagerInfo", "purchase"):
        assert private not in response.text
    assert SENTINEL not in persisted_text(isolated_operation_storage) and SENTINEL not in caplog.text


@pytest.mark.parametrize("value", [True, 1.0, -1, 10**12 + 1, "5", None])
def test_invalid_index_count_is_unknown_and_keeps_its_valid_sibling(enterprise, value):
    enterprise.indexer["indexes"][0] = {"name": "users", "databaseCount": value, "indexCount": 0}
    report = asyncio.run(inspect()).json()
    users = rows(report, "indexes")["users"]["facts"]
    assert users["Database count"].startswith("Unknown") and users["Index count"] == "0"
    assert users["Counts at observation"] == "Not compared" and "Database minus index" not in users
    assert (catalog(report, "indexes")["count"], catalog(report, "indexes")["complete"]) == (3, False)


def test_index_projection_cases():
    zero = platform.project_indexes(
        {"indexes": [{"name": n, "databaseCount": 0, "indexCount": 0} for n in platform.INDEXES]}
    )
    assert [r[2]["Database minus index"] for r in zero.resources[:3]] == ["0", "0", "0"]
    assert zero.resources[3][2]["Reported syncStatus"].startswith("Unknown") and not zero.complete

    mixed = platform.project_indexes(
        {
            "indexes": [
                {"name": "users", "databaseCount": 4, "indexCount": 9},
                {"name": "search", "databaseCount": 1, "indexCount": 1},
                {"name": "search", "databaseCount": 2, "indexCount": 2},
                {"name": SENTINEL, "databaseCount": 1, "indexCount": 1},
                "malformed",
            ],
            "syncStatus": False,
        }
    )
    by_name = {r[1]: r for r in mixed.resources}
    assert by_name["users"][2]["Database minus index"] == "-5"
    assert by_name["groups"][2]["Reported counts"] == "Not reported in this response"
    assert by_name["search"][2]["Reported counts"].startswith("Withheld")
    assert "Database count" not in by_name["search"][2]
    assert [r[3] for r in mixed.resources] == ["observed", "limited", "limited", "observed"]
    assert by_name["Index synchronization status"][2]["Reported syncStatus"] == "false"
    assert SENTINEL not in json.dumps(mixed.resources) and not mixed.complete


@pytest.mark.parametrize(
    "indexes",
    [
        # A duplicate beyond the cap can contradict any prefix, so no row is trusted.
        [{"name": name, "databaseCount": 1, "indexCount": 1} for name in platform.INDEXES]
        + [{"name": "other", "databaseCount": 1, "indexCount": 1}] * 13
        + [{"name": "users", "databaseCount": 9, "indexCount": 0}],
        {"users": {"databaseCount": 1}},
    ],
)
def test_oversized_or_invalid_index_list_withholds_rows_but_keeps_sync_status(enterprise, indexes):
    enterprise.indexer["indexes"] = indexes
    report = asyncio.run(inspect()).json()
    found = rows(report, "indexes")
    assert all(found[n]["facts"]["Reported counts"].startswith("Not established") for n in platform.INDEXES)
    assert found["Index synchronization status"]["facts"]["Reported syncStatus"] == "true"
    assert (catalog(report, "indexes")["count"], catalog(report, "indexes")["complete"]) == (0, False)
    assert report["limited"] is isinstance(indexes, list)


def test_license_groups_are_validated_independently(enterprise):
    entry = {"expiration": 1761091200000, "maximumRegisteredMembers": 1}
    enterprise.license.update(
        {
            "currentRegisteredMembers": True,
            "version": 11.4,
            "userTypes": [
                {"id": "creatorUT", "expiration": 1761091200000, "currentRegisteredMembers": 2},
                {"id": "viewerUT", **entry},
                {"id": "viewerUT", **entry},
                {"id": f"bad id {SENTINEL}", **entry},
            ],
            "appBundles": "not-a-list",
            "apps": [{"id": f"app{i}", **entry} for i in range(25)],
            "portalCapabilities": [],
        }
    )
    del enterprise.license["extensions"]
    report = asyncio.run(inspect()).json()
    found = rows(report, "licenses")
    assert set(found) == {"License summary", "creatorUT"}
    summary = found["License summary"]["facts"]
    assert summary["Current registered members"].startswith("Unknown")
    assert summary["Maximum registered members"] == "100"
    assert summary["License version"].startswith("Unknown")
    assert summary["User types"] == "1 shown; 1 invalid withheld; 2 duplicate withheld"
    assert summary["App bundles"] == "Withheld: not a list"
    assert summary["Apps"] == "Withheld: more than 24 entries"
    assert summary["Extensions"] == "Not reported in this response"
    assert summary["Portal capabilities"] == "Reported empty"
    creator = found["creatorUT"]["facts"]
    assert creator["Reported expiration"] == "2025-10-22T00:00:00+00:00"
    assert creator["Reported expiration (epoch milliseconds)"] == "1761091200000"
    assert creator["Current registered members"] == "2"
    assert creator["Maximum registered members"].startswith("Unknown")
    assert (catalog(report, "licenses")["count"], catalog(report, "licenses")["complete"]) == (1, False)
    assert report["limited"] and SENTINEL not in json.dumps(report)


def test_entitlement_display_bound_withholds_a_whole_later_group():
    read_start = datetime(2026, 1, 1, tzinfo=UTC)
    group = [{"id": f"e{i}", "expiration": 1761091200000, "maximumRegisteredMembers": 1} for i in range(24)]
    body = {
        "userTypes": [],
        "appBundles": group,
        "apps": group,
        "extensions": group,
        "portalCapabilities": [],
    }
    result = platform.project_license(body, read_start)
    summary = result.resources[0][2]
    assert summary["App bundles"] == summary["Apps"] == "24 shown"
    assert summary["Extensions"] == "Withheld: the 64-entitlement display bound was reached"
    assert len(result.resources) == 49 and result.limit and not result.complete


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (1761091200000, "2025-10-22T00:00:00+00:00"),
        (1761091200123, "2025-10-22T00:00:00.123000+00:00"),
        (platform.EARLIEST_EXPIRATION_MS, "2000-01-01T00:00:00+00:00"),
        (platform.LATEST_EXPIRATION_MS, "2200-01-01T00:00:00+00:00"),
        (platform.EARLIEST_EXPIRATION_MS - 1, None),
        (platform.LATEST_EXPIRATION_MS + 1, None),
        (0, None),
        (-1, None),
        (True, None),
        (1.7e12, None),
        (1761091200, None),
        (9 * 10**15, None),
        ("1761091200000", None),
        (None, None),
    ],
)
def test_expiration_policy_uses_exact_milliseconds_and_never_invents_semantics(value, shown):
    result = platform.project_license(
        {"portalCapabilities": [{"id": "cap", "expiration": value}]}, datetime(2026, 1, 1, tzinfo=UTC)
    )
    facts = result.resources[1][2]
    assert facts["Reported expiration"] == (shown or "Unknown (unsupported value)")
    assert facts.get("Reported expiration (epoch milliseconds)") == (str(value) if shown else None)
    assert "perpetual" not in json.dumps(facts).lower() and "never" not in json.dumps(facts).lower()
    missing = platform.project_license({"apps": [{"id": "a"}]}, datetime(2026, 1, 1, tzinfo=UTC))
    assert missing.resources[1][2]["Reported expiration"] == "Unknown (not reported)"


@pytest.mark.parametrize(
    ("offset", "window"),
    [
        (timedelta(milliseconds=-1), "Before the Console read start"),
        (timedelta(0), "At or within 30 days after the Console read start"),
        (timedelta(days=30), "At or within 30 days after the Console read start"),
        (timedelta(days=30, milliseconds=1), "More than 30 days after the Console read start"),
    ],
)
def test_relative_window_boundaries_use_the_read_start(offset, window):
    read_start = datetime(2026, 1, 1, tzinfo=UTC)
    expires = (read_start + offset - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
    result = platform.project_license({"apps": [{"id": "a", "expiration": expires}]}, read_start)
    assert result.resources[1][2]["Expiration relative to read start"] == window
    assert result.resources[0][2]["Read start (expiration reference)"] == read_start.isoformat()


@pytest.mark.parametrize(
    ("respond", "failure"),
    [
        (lambda request: httpx.Response(403, text=SENTINEL), "NOT_VISIBLE"),
        (lambda request: ok({"error": {"code": 403, "message": SENTINEL}}), "NOT_VISIBLE"),
        (lambda request: httpx.Response(404), "NOT_VISIBLE"),
        (
            lambda request: httpx.Response(
                302, headers={"Location": "https://elsewhere.test/portal/license"}
            ),
            "HTTP_RESPONSE",
        ),
        (lambda request: httpx.Response(200, text=f"<html>{SENTINEL}</html>"), "INVALID_RESPONSE"),
        ("slow", "TIMEOUT"),
    ],
)
def test_scoped_license_refusal_stays_unknown_and_preserves_other_evidence(
    enterprise, monkeypatch, caplog, respond, failure
):
    caplog.set_level(logging.DEBUG)
    if respond == "slow":
        monkeypatch.setattr(InventoryClient, "DEADLINE_SECONDS", 0.5)

        async def respond(request):
            await asyncio.sleep(2)
            return ok({})

    enterprise.overrides[LICENSE] = respond
    response = asyncio.run(inspect())
    report = response.json()
    licenses = catalog(report, "licenses")
    assert licenses["observation"]["availability"] == "unavailable"
    assert licenses["observation"]["failure"] == failure and licenses["observation"]["health"] == "unknown"
    assert (licenses["count"], licenses["complete"]) == (0, False)
    assert not rows(report, "licenses")
    assert catalog(report, "indexes")["complete"]
    machine = next(r for r in report["resources"] if r["category"] == "machines")
    assert machine["observations"][0]["health"] == "healthy"
    platform_rows = [r for r in report["resources"] if r["category"] in ("indexes", "licenses")]
    assert all(o["health"] == "unknown" for r in platform_rows for o in r["observations"])
    assert not any(r.url.host == "elsewhere.test" for r in enterprise.calls)
    assert SENTINEL not in response.text and SENTINEL not in caplog.text


@pytest.mark.parametrize(
    "respond",
    [lambda request: httpx.Response(498), lambda request: ok({"error": {"code": 499, "message": SENTINEL}})],
)
def test_rejected_session_token_on_license_ends_session_without_snapshot(enterprise, respond):
    enterprise.overrides[LICENSE] = respond

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            rejected = await client.get("/api/inventory")
            assert (rejected.status_code, rejected.json()["code"]) == (401, "SESSION_EXPIRED")
            assert SENTINEL not in rejected.text
            assert not enterprise.sent("portaladmin/machines")
            await sign_in(client)
            assert (await client.get("/api/inventory/latest")).json() is None

    asyncio.run(run())


def test_sign_out_during_held_platform_read_withholds_report_and_snapshot(enterprise):
    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(request):
            entered.set()
            await release.wait()
            return ok(enterprise.license)

        enterprise.overrides[LICENSE] = held
        async with console() as app, browser(app) as client:
            await sign_in(client)
            pending = asyncio.create_task(client.get("/api/inventory"))
            try:
                async with asyncio.timeout(5):
                    await entered.wait()
                await sign_out(client)
                release.set()
                async with asyncio.timeout(5):
                    late = await pending
                assert (late.status_code, late.json()["code"]) == (401, "SESSION_EXPIRED")
                assert "creatorUT" not in late.text
                assert not enterprise.sent("portaladmin/machines")
                await sign_in(client)
                assert (await client.get("/api/inventory/latest")).json() is None
            finally:
                settled = await settle_request(pending, release)
            # Checked only after a passing body, so an earlier failure is never masked.
            assert settled

    asyncio.run(run())


async def settle_request(task: asyncio.Task, release: asyncio.Event) -> bool:
    """Release the held peer and wait a bounded time for the request task to finish.

    A still-running task is cancelled and given another bounded wait. A finished task's
    exception is retrieved without being raised; the caller's own cancellation still
    propagates through asyncio.wait. A task that ignores cancellation is reported as
    unsettled, not killed, and asyncio.run shutdown can still wait on it.
    """
    release.set()
    await asyncio.wait({task}, timeout=3)
    if not task.done():
        task.cancel()
        await asyncio.wait({task}, timeout=3)
    if task.done() and not task.cancelled():
        task.exception()
    return task.done()


@pytest.mark.parametrize("bound", ["requests", "resources", "deadline"])
def test_bounds_keep_completed_platform_evidence_and_explicit_uninspected_coverage(
    enterprise, monkeypatch, bound
):
    if bound == "requests":
        monkeypatch.setattr(CollectionRun, "MAX_REQUESTS", 1)
    elif bound == "resources":
        monkeypatch.setattr(CollectionRun, "MAX_RESOURCES", 2)
    else:
        monkeypatch.setattr(InventoryService, "COLLECTION_SECONDS", 1)

        async def slow(request):
            await asyncio.sleep(3)
            return ok(enterprise.indexer)

        enterprise.overrides[INDEXER] = slow
    report = asyncio.run(inspect()).json()
    assert report["limited"]
    indexes, licenses = catalog(report, "indexes"), catalog(report, "licenses")
    assert licenses["observation"]["availability"] == "limited"
    assert licenses["observation"]["message"] == platform.PENDING and not licenses["complete"]
    assert not rows(report, "licenses") and not enterprise.sent("portaladmin/machines")
    if bound == "deadline":
        assert indexes["observation"]["message"] == platform.PENDING and not rows(report, "indexes")
        return
    # The completed read is recorded even when retaining its rows was interrupted.
    assert indexes["observation"]["availability"] == "observed"
    assert indexes["observation"]["http_status"] == 200 and report["request_count"] == 1
    retained = set(rows(report, "indexes")) - {"Index synchronization status"}
    if bound == "requests":
        assert (indexes["count"], indexes["complete"], len(retained)) == (3, True, 3)
    else:
        assert (indexes["count"], indexes["complete"], retained) == (2, False, {"users", "groups"})


def test_older_saved_report_without_platform_categories_still_opens(enterprise):
    legacy = {
        "id": new_id(),
        "actor": "alice",
        "portal_url": PORTAL,
        "checked_at": datetime.now(UTC).isoformat(),
        "duration_ms": 1,
        "resources": [
            {
                "key": "Portal:certificate:old",
                "category": "certificates",
                "name": "old",
                "target": "Portal",
                "facts": {"Alias": "old"},
                "observations": [],
            }
        ],
        "catalogs": [],
        "limited": False,
        "request_count": 1,
        "scope": "Saved before platform observations",
        "limitations": [],
    }

    async def run():
        async with console() as app, browser(app) as client:
            actor = Actor.of(PORTAL, "alice")
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(inventory_snapshots).values(
                        id=legacy["id"],
                        portal=actor.portal,
                        actor_key=actor.key,
                        actor=actor.username,
                        checked_at=datetime.now(UTC),
                        report=json.dumps(legacy),
                    )
                )
            await sign_in(client)
            saved = (await client.get("/api/inventory/latest")).json()
            assert saved["id"] == legacy["id"]
            assert not any(c["category"] in ("indexes", "licenses") for c in saved["catalogs"])
            fresh = (await client.get("/api/inventory")).json()
            latest = (await client.get("/api/inventory/latest")).json()
            assert latest["id"] == fresh["id"] != legacy["id"]
            assert catalog(latest, "indexes")["complete"] and catalog(latest, "licenses")["complete"]

    asyncio.run(run())


def test_backend_collector_reads_platform_with_its_own_identity(enterprise, isolated_operation_storage):
    async def run():
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            assert (await post(client, "/api/jobs", {"kind": "enterprise_inventory"})).status_code == 201
            await sign_out(client)
            browser_reads = len(enterprise.sent(LICENSE))
            await app.state.operations.worker.pump()
            await settle(app)
            await sign_in(client)
            [job] = (await client.get("/api/jobs")).json()["jobs"]
            assert job["status"] == "succeeded", job
            report = (await client.get("/api/inventory/latest")).json()
            assert catalog(report, "indexes")["complete"] and catalog(report, "licenses")["complete"]
            for path in (INDEXER, LICENSE):
                [request] = enterprise.sent(path)[browser_reads:]
                assert request.headers["X-Esri-Authorization"] == "Bearer backend-inventory-token"
        assert SENTINEL not in persisted_text(isolated_operation_storage)

    asyncio.run(run())
