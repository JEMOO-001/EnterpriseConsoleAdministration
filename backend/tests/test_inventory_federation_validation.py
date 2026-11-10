"""Portal-reported federation validation through the real route, run, client, traces and snapshots."""

import asyncio
import json
import logging
import time
from urllib.parse import parse_qs

import httpx
import pytest

from app.inventory import federation_validation as validation
from app.inventory.client import InventoryClient
from app.inventory.run import CollectionRun
from app.inventory.service import InventoryService
from tests.operations_support import (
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
from tests.test_inventory_platform import settle_request

VALIDATE = "portaladmin/federation/servers/federation-1/validate"
SECOND = "portaladmin/federation/servers/federation-2/validate"
LISTING = "sharing/rest/portals/org-123/servers"
MISSING = object()


@pytest.fixture
def enterprise(monkeypatch):
    portal = EnterprisePortal()
    route_outbound(monkeypatch, portal)
    return portal


async def collect(**options) -> httpx.Response:
    async with console(**options) as app, browser(app) as client:
        await sign_in(client)
        response = await client.get("/api/inventory")
        assert response.status_code == 200, response.text
        return response


def rows(report) -> dict:
    return {
        r["facts"]["Federation ID"]: r
        for r in report["resources"]
        if r["category"] == "federation_validation"
    }


def coverage(report) -> dict:
    [result] = [c for c in report["catalogs"] if c["category"] == "federation_validation"]
    return result


def server_row(report) -> dict:
    return next(r for r in report["resources"] if r["category"] == "servers")


def services(report) -> set[str]:
    return {r["name"] for r in report["resources"] if r["category"] == "services"}


def unconfigured(count: int) -> list[dict]:
    return [
        {
            "id": f"other-{n}",
            "name": "Reported site without trust configuration",
            "url": f"https://other{n}.test/arcgis",
            "adminUrl": f"https://other{n}.test:6443/arcgis",
        }
        for n in range(count)
    ]


def two_registrations(enterprise: EnterprisePortal) -> None:
    """Two registrations of the configured site, so two validations are eligible."""
    second = {**enterprise.registration, "id": "federation-2", "name": "Second registration"}
    enterprise.overrides[LISTING] = lambda request: ok({"servers": [enterprise.registration, second]})
    enterprise.validations["federation-2"] = enterprise.validation("federation-2")


@pytest.mark.parametrize("shape", ["documented", "legacy"])
def test_one_fixed_portal_read_per_configured_registration_keeps_configured_server_endpoints(
    enterprise, isolated_operation_storage, caplog, shape
):
    caplog.set_level(logging.DEBUG)
    if shape == "documented":
        enterprise.registration["adminUrl"] = "https://admin.test:6443/arcgis"

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200, response.text
            trace = await client.get(f"/api/traces/{response.headers['X-Console-Trace-ID']}")
            return response, trace.json()

    response, trace = asyncio.run(run())
    report = response.json()
    [request] = enterprise.sent(VALIDATE)
    assert request.method == "GET" and request.url.host == "example.test"
    assert dict(request.url.params) == {"f": "json"}
    assert request.headers["X-Esri-Authorization"] == "Bearer synthetic-token-alice"
    assert not any("validate" in r.url.path for r in enterprise.calls if r is not request)
    # After the listing and before any request that concerns a Server.
    order = enterprise.calls.index(request)
    assert enterprise.path(enterprise.calls[order - 1]) == LISTING
    assert all(r.url.host == "example.test" for r in enterprise.calls[:order])
    # Server reads use the configured public URL and configured API root, whatever the shape.
    server_calls = [r for r in enterprise.calls if r.url.host != "example.test"]
    assert [r.url.path for r in server_calls if r.url.host == "server.test"] == [
        "/arcgis/rest/info/healthcheck"
    ]
    assert all(r.url.path.startswith("/arcgis/admin/") for r in server_calls if r.url.host == "admin.test")
    assert {r.url.host for r in server_calls} == {"server.test", "admin.test"}

    server = server_row(report)
    assert server["facts"]["Trust"] == "Configured public and admin bases match"
    assert server["facts"]["Admin address match"] == (
        "Configured admin root without its terminal /admin (documented site base)"
        if shape == "documented"
        else "Configured admin root"
    )
    assert server["observations"][-1]["health"] == "healthy"
    assert services(report) == {"Roads", "Parcels"}

    [row] = rows(report).values()
    assert (row["target"], row["name"]) == ("hosting", "Hosting site")
    assert row["facts"]["Validation read"] == validation.RESPONDED
    assert row["facts"]["Response association"] == validation.MATCHED
    assert row["facts"]["Reported validation status"] == "success"
    [observation] = row["observations"]
    assert observation["source"] == validation.TEMPLATE and observation["http_status"] == 200
    assert (observation["health"], observation["availability"], observation["failure"]) == (
        "unknown",
        "observed",
        None,
    )
    result = coverage(report)
    assert (result["count"], result["complete"], result["observation"]["availability"]) == (
        1,
        True,
        "observed",
    )
    assert not report["limited"]

    steps = [step["endpoint"] or "" for step in trace["steps"]]
    assert validation.TEMPLATE in steps and not any("federation-1" in step for step in steps)
    stored = persisted_text(isolated_operation_storage)
    for text in (response.text, stored, caplog.text, json.dumps(trace)):
        assert SENTINEL not in text


@pytest.mark.parametrize(
    ("change", "association", "status", "failure"),
    [
        ({"serverId": MISSING}, validation.ID_WITHHELD, validation.STATUS_WITHHELD, "VALIDATION_IDENTITY"),
        (
            {"serverId": "FEDERATION-1"},
            validation.ID_WITHHELD,
            validation.STATUS_WITHHELD,
            "VALIDATION_IDENTITY",
        ),
        ({"serverId": 1}, validation.ID_WITHHELD, validation.STATUS_WITHHELD, "VALIDATION_IDENTITY"),
        (
            {"serverId": "federation-2", "status": "failure"},
            validation.ID_WITHHELD,
            validation.STATUS_WITHHELD,
            "VALIDATION_IDENTITY",
        ),
        (
            {"adminUrl": MISSING},
            validation.ADDRESS_WITHHELD,
            validation.STATUS_WITHHELD,
            "VALIDATION_ADDRESS",
        ),
        (
            {"adminUrl": "https://admin.test:7443/arcgis"},
            validation.ADDRESS_WITHHELD,
            validation.STATUS_WITHHELD,
            "VALIDATION_ADDRESS",
        ),
        (
            {"adminUrl": f"https://{SENTINEL}.test:6443/arcgis", "status": "failure"},
            validation.ADDRESS_WITHHELD,
            validation.STATUS_WITHHELD,
            "VALIDATION_ADDRESS",
        ),
        (
            {"adminUrl": f"https://user:{SENTINEL}@admin.test:6443/arcgis"},
            validation.ADDRESS_WITHHELD,
            validation.STATUS_WITHHELD,
            "VALIDATION_ADDRESS",
        ),
        ({"adminUrl": "https://admin.test:6443/arcgis/admin"}, validation.MATCHED, "success", None),
        ({"status": "Success"}, validation.MATCHED, validation.STATUS_UNKNOWN, "VALIDATION_STATUS"),
        ({"status": True}, validation.MATCHED, validation.STATUS_UNKNOWN, "VALIDATION_STATUS"),
        ({"status": MISSING}, validation.MATCHED, validation.STATUS_UNKNOWN, "VALIDATION_STATUS"),
        ({"status": "success with warnings"}, validation.MATCHED, "success with warnings", None),
        ({"status": "failure"}, validation.MATCHED, "failure", None),
        ({"status": "undetermined"}, validation.MATCHED, "undetermined", None),
    ],
)
def test_status_needs_the_requested_id_and_configured_site_and_stays_separate_from_readiness(
    enterprise, change, association, status, failure
):
    body = enterprise.validations["federation-1"]
    for key, value in change.items():
        if value is MISSING:
            del body[key]
        else:
            body[key] = value
    response = asyncio.run(collect(inventory_targets=[SERVER]))
    report = response.json()
    row = rows(report)["federation-1"]
    assert row["facts"]["Response association"] == association
    assert row["facts"]["Reported validation status"] == status
    [observation] = row["observations"]
    assert observation["failure"] == failure and observation["health"] == "unknown"
    assert observation["availability"] == ("observed" if failure is None else "limited")
    result = coverage(report)
    # A reported failure or undetermined status is retained evidence, not success.
    assert (result["count"], result["complete"]) == ((1, True) if failure is None else (0, False))
    # The separate readiness observation keeps its own health and hides nothing.
    assert server_row(report)["observations"][-1]["health"] == "healthy"
    assert services(report) == {"Roads", "Parcels"}
    assert SENTINEL not in response.text


@pytest.mark.parametrize(
    ("respond", "failure"),
    [
        (lambda request: httpx.Response(403, text=SENTINEL), "NOT_VISIBLE"),
        (lambda request: ok({"error": {"code": 403, "message": SENTINEL}}), "NOT_VISIBLE"),
        (lambda request: httpx.Response(404), "NOT_VISIBLE"),
        (
            lambda request: httpx.Response(
                302,
                headers={"Location": "https://elsewhere.test/portal/portaladmin/federation/servers/validate"},
            ),
            "HTTP_RESPONSE",
        ),
        (lambda request: httpx.Response(200, text=f"<html>{SENTINEL}</html>"), "INVALID_RESPONSE"),
        (lambda request: httpx.Response(200, json=[SENTINEL]), "INVALID_RESPONSE"),
        ("slow", "TIMEOUT"),
    ],
)
def test_read_without_usable_evidence_is_not_a_validation_result_and_preserves_other_evidence(
    enterprise, monkeypatch, caplog, respond, failure
):
    caplog.set_level(logging.DEBUG)
    if respond == "slow":
        monkeypatch.setattr(InventoryClient, "DEADLINE_SECONDS", 0.5)

        async def respond(request):
            await asyncio.sleep(2)
            return ok(enterprise.validations["federation-1"])

    enterprise.overrides[VALIDATE] = respond
    response = asyncio.run(collect(inventory_targets=[SERVER]))
    report = response.json()
    row = rows(report)["federation-1"]
    assert row["facts"]["Validation read"] == validation.ENDED
    assert row["facts"]["Response association"] == validation.NOT_ESTABLISHED
    assert row["facts"]["Reported validation status"] == validation.STATUS_NO_RESPONSE
    [observation] = row["observations"]
    assert (observation["availability"], observation["failure"], observation["health"]) == (
        "unavailable",
        failure,
        "unknown",
    )
    result = coverage(report)
    assert (result["count"], result["complete"], result["observation"]["availability"]) == (
        0,
        False,
        "limited",
    )
    assert "Retained rows read without an admitted status: 1." in result["observation"]["message"]
    assert len(enterprise.sent(VALIDATE)) == 1  # no retry and no alternative native call
    assert not enterprise.sent("portaladmin/federation/servers/validate")
    assert server_row(report)["observations"][-1]["health"] == "healthy"
    assert services(report) == {"Roads", "Parcels"}
    assert not any(r.url.host == "elsewhere.test" for r in enterprise.calls)
    assert SENTINEL not in response.text and SENTINEL not in caplog.text


@pytest.mark.parametrize(
    "respond",
    [lambda request: httpx.Response(498), lambda request: ok({"error": {"code": 499, "message": SENTINEL}})],
)
def test_rejected_session_token_on_validation_ends_session_without_snapshot(enterprise, respond):
    enterprise.overrides[VALIDATE] = respond

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            rejected = await client.get("/api/inventory")
            assert (rejected.status_code, rejected.json()["code"]) == (401, "SESSION_EXPIRED")
            assert SENTINEL not in rejected.text
            assert all(r.url.host == "example.test" for r in enterprise.calls)
            await sign_in(client)
            assert (await client.get("/api/inventory/latest")).json() is None

    asyncio.run(run())


def test_sign_out_during_held_validation_withholds_report_and_snapshot(enterprise):
    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(request):
            entered.set()
            await release.wait()
            return ok(enterprise.validations["federation-1"])

        enterprise.overrides[VALIDATE] = held
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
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
                assert "federation_validation" not in late.text
                assert all(r.url.host == "example.test" for r in enterprise.calls)
                await sign_in(client)
                assert (await client.get("/api/inventory/latest")).json() is None
            finally:
                settled = await settle_request(pending, release)
            # Checked only after a passing body, so an earlier failure is never masked.
            assert settled

    asyncio.run(run())


@pytest.mark.parametrize("case", ["at-scan", "beyond-scan", "duplicate-beyond-selection"])
def test_identity_scan_is_bounded_and_ambiguity_beyond_the_selection_withholds_validation(enterprise, case):
    registrations = [enterprise.registration]
    if case == "at-scan":
        registrations += unconfigured(validation.SCAN_ROWS - 1)
    elif case == "beyond-scan":
        registrations += unconfigured(validation.SCAN_ROWS)
    else:
        # A later same-ID row with a malformed address still makes the ID ambiguous.
        registrations += [*unconfigured(20), {"id": "federation-1", "adminUrl": 5}]
    enterprise.overrides[LISTING] = lambda request: ok({"servers": registrations})
    report = asyncio.run(collect(inventory_targets=[SERVER])).json()
    result = coverage(report)
    # Existing configured-URL enrichment of the selected first occurrence is unchanged.
    assert services(report) == {"Roads", "Parcels"}
    servers = next(c for c in report["catalogs"] if c["category"] == "servers")
    assert not servers["complete"]
    if case == "at-scan":
        assert len(enterprise.sent(VALIDATE)) == 1
        assert rows(report)["federation-1"]["facts"]["Reported validation status"] == "success"
        # The selected listing exceeded 10 rows, so coverage is retained but not complete.
        assert (result["count"], result["complete"]) == (1, False)
        assert validation.INCOMPLETE_SELECTION in result["observation"]["message"]
        assert (
            "Selected but not configured (outside validation scope): 9." in result["observation"]["message"]
        )
        return
    assert not enterprise.sent(VALIDATE) and not rows(report)
    assert (result["count"], result["complete"]) == (0, False)
    if case == "beyond-scan":
        assert result["observation"]["message"] == validation.SCAN
        assert validation.SCAN_LIMIT in report["limitations"]
    else:
        assert result["observation"]["message"].startswith(validation.NO_MATCH)
        assert "ambiguous ID (not validated): 1." in result["observation"]["message"]


@pytest.mark.parametrize("case", ["no-targets", "no-selected-match", "listing-unavailable"])
def test_empty_configuration_no_selected_match_and_unavailable_listing_stay_distinct(enterprise, case):
    options = {} if case == "no-targets" else {"inventory_targets": [SERVER]}
    if case == "no-selected-match":
        enterprise.registration["url"] = "https://elsewhere.test/arcgis"
    elif case == "listing-unavailable":
        enterprise.overrides[LISTING] = lambda request: ok({"error": {"code": 403, "message": SENTINEL}})
    report = asyncio.run(collect(**options)).json()
    result = coverage(report)
    assert (result["count"], result["complete"]) == (0, False)
    assert not enterprise.sent(VALIDATE) and not rows(report)
    message, availability = result["observation"]["message"], result["observation"]["availability"]
    if case == "no-targets":
        assert (availability, message) == ("not_configured", validation.NO_TARGETS)
    elif case == "no-selected-match":
        assert availability == "limited" and message.startswith(validation.NO_MATCH)
        assert "Selected but not configured (outside validation scope): 1." in message
    else:
        assert (availability, message) == ("limited", validation.LISTING)


@pytest.mark.parametrize("bound", ["validation-pass", "read-deadline", "requests", "collection", "resources"])
def test_bounds_distinguish_not_started_attempted_and_ended_reads(enterprise, monkeypatch, bound):
    two_registrations(enterprise)

    async def held(request):
        await asyncio.Event().wait()

    async def slow(request):
        await asyncio.sleep(2)
        return ok(enterprise.validations["federation-1"])

    if bound == "validation-pass":
        monkeypatch.setattr(validation, "VALIDATION_SECONDS", 0.5)
        enterprise.overrides[VALIDATE] = held
    elif bound == "read-deadline":
        monkeypatch.setattr(InventoryClient, "DEADLINE_SECONDS", 0.5)
        enterprise.overrides[VALIDATE] = slow
    elif bound == "requests":
        # Six global Portal reads, the organization and the listing; validation is the ninth.
        monkeypatch.setattr(CollectionRun, "MAX_REQUESTS", 8)
    elif bound == "collection":
        monkeypatch.setattr(InventoryService, "COLLECTION_SECONDS", 1)
        enterprise.overrides[VALIDATE] = held
    else:
        baseline = asyncio.run(collect(inventory_targets=[SERVER])).json()
        first = next(
            index
            for index, resource in enumerate(baseline["resources"])
            if resource["category"] == "federation_validation"
        )
        enterprise.calls.clear()
        monkeypatch.setattr(CollectionRun, "MAX_RESOURCES", first + 1)
    report = asyncio.run(collect(inventory_targets=[SERVER])).json()
    found, result = rows(report), coverage(report)
    states = {identifier: row["facts"]["Validation read"] for identifier, row in found.items()}
    message = result["observation"]["message"]
    readiness = [r for r in enterprise.calls if r.url.host == "server.test"]
    if bound == "read-deadline":
        # A per-request timeout ended its read; the pass went on to the next registration.
        assert states == {"federation-1": validation.ENDED, "federation-2": validation.RESPONDED}
        assert found["federation-1"]["observations"][0]["failure"] == "TIMEOUT"
        assert (result["count"], result["complete"]) == (1, False)
        assert not report["limited"] and len(readiness) == 2
        return
    assert report["limited"] and not result["complete"] and result["count"] == 0
    assert not enterprise.sent(SECOND)
    if bound == "validation-pass":
        assert states == {"federation-1": validation.STOPPED, "federation-2": validation.NOT_STARTED_BOUND}
        stopped = found["federation-1"]["observations"][0]
        assert (stopped["availability"], stopped["failure"]) == ("limited", "VALIDATION_BOUND")
        assert validation.BOUND_LIMIT in report["limitations"]
        # The original Server enrichment continued after the local pass deadline.
        assert len(readiness) == 2 and services(report) == {"Roads", "Parcels"}
        assert "Retained rows not started: 1." in message
        assert "Retained rows read without an admitted status: 1." in message
    elif bound == "requests":
        assert states == {
            "federation-1": validation.NOT_STARTED_REQUESTS,
            "federation-2": validation.NOT_STARTED,
        }
        assert not enterprise.sent(VALIDATE) and report["request_count"] == 8
        assert validation.UNFINISHED in message and not readiness
    elif bound == "collection":
        # The outer deadline propagated through the pass instead of being treated as its own.
        assert states == {"federation-1": validation.ATTEMPTED, "federation-2": validation.NOT_STARTED}
        assert validation.BOUND_LIMIT not in report["limitations"]
        assert any(note.startswith("Collection reached its 90-second") for note in report["limitations"])
        assert validation.UNFINISHED in message and not readiness
    else:
        # Only the retained row is described; the omitted eligible row is not an inspected outcome.
        assert states == {"federation-1": validation.NOT_STARTED}
        assert not enterprise.sent(VALIDATE) and not readiness
        for note in (
            "Eligible configured registrations: 2.",
            "Eligible rows retained in this report: 1.",
            "Eligible rows not retained and not inspected: 1.",
            "Retained rows not started: 1.",
            "Retained rows read without an admitted status: 0.",
            validation.UNFINISHED,
        ):
            assert note in message


def test_backend_collector_validates_with_its_own_identity(enterprise, isolated_operation_storage):
    enterprise.registration["adminUrl"] = "https://admin.test:6443/arcgis"

    async def run():
        async with console(**collector_settings()) as app, browser(app) as client:
            await sign_in(client)
            assert (await post(client, "/api/jobs", {"kind": "enterprise_inventory"})).status_code == 201
            await sign_out(client)
            browser_reads = len(enterprise.sent(VALIDATE))
            await app.state.operations.worker.pump()
            await settle(app)
            await sign_in(client)
            [job] = (await client.get("/api/jobs")).json()["jobs"]
            assert job["status"] == "succeeded", job
            report = (await client.get("/api/inventory/latest")).json()
            assert (coverage(report)["count"], coverage(report)["complete"]) == (1, True)
            [request] = enterprise.sent(VALIDATE)[browser_reads:]
            assert request.headers["X-Esri-Authorization"] == "Bearer backend-inventory-token"
        assert SENTINEL not in persisted_text(isolated_operation_storage)

    asyncio.run(run())


SITE_B = {
    "key": "site-b",
    "kind": "server",
    "label": "Second site",
    "public_url": "https://server-b.test/gis",
    "admin_url": "https://admin-b.test:6443/gis/admin",
}
SITE_A_ADMIN = "https://admin.test:6443/arcgis"
SITE_B_ADMIN = "https://admin-b.test:6443/gis"
SITE_B_TOKEN = "site-b-server-token"
VALIDATE_B = "portaladmin/federation/servers/federation-b/validate"


def distinct_sites(enterprise: EnterprisePortal) -> list[tuple[str, str]]:
    """A second configured site with its own bases, Server responses and exchanged token."""
    registration = {
        "id": "federation-b",
        "name": "Second site",
        "url": SITE_B["public_url"],
        "adminUrl": SITE_B_ADMIN,
        "serverRole": "FEDERATED_SERVER",
        "serverFunction": "",
    }
    enterprise.overrides[LISTING] = lambda request: ok({"servers": [enterprise.registration, registration]})
    issued = {SERVER["public_url"]: "synthetic-server-token", SITE_B["public_url"]: SITE_B_TOKEN}
    exchanges: list[tuple[str, str]] = []

    def exchange(request):
        form = parse_qs(request.content.decode())
        if "serverUrl" not in form:
            return enterprise.default(request)  # interactive sign-in
        exchanges.append((form["serverUrl"][0], form["token"][0]))
        return ok(
            {
                "token": issued[form["serverUrl"][0]],
                "ssl": True,
                "expires": int((time.time() + 3600) * 1000),
            }
        )

    enterprise.overrides["sharing/rest/generateToken"] = exchange
    for path, body in {
        "/gis/rest/info/healthcheck": {"success": True},
        "/gis/admin/services": {"folders": [], "services": [{"serviceName": "Rivers", "type": "MapServer"}]},
        "/gis/admin/services/Rivers.MapServer/status": {
            "configuredState": "STARTED",
            "realTimeState": "STARTED",
        },
        "/gis/admin/services/Rivers.MapServer": {"minInstancesPerNode": 1},
        "/gis/admin/machines": {"machines": []},
        "/gis/admin/data/findItems": {"items": []},
    }.items():
        enterprise.server_overrides[path] = lambda request, body=body: ok(body)
    return exchanges


@pytest.mark.parametrize("case", ["refusal-and-failure", "peer-site-address"])
def test_distinct_configured_sites_keep_their_own_association_endpoints_and_credentials(
    enterprise, isolated_operation_storage, case
):
    exchanges = distinct_sites(enterprise)
    second = {
        "serverId": "federation-b",
        "status": "failure",
        "adminUrl": SITE_B_ADMIN,
        "messages": [SENTINEL],
        "detail": {"url": f"https://{SENTINEL}.test/gis"},
    }
    if case == "refusal-and-failure":
        enterprise.overrides[VALIDATE] = lambda request: httpx.Response(403, text=SENTINEL)
    else:
        # Registration B's own ID, but the valid administrative site of configured site A.
        second.update(status="success", adminUrl=SITE_A_ADMIN)
    enterprise.validations["federation-b"] = second
    response = asyncio.run(collect(inventory_targets=[SERVER, SITE_B]))
    report = response.json()

    found = rows(report)
    assert {
        identifier: (r["target"], r["facts"]["Configured target"]) for identifier, r in found.items()
    } == {
        "federation-1": ("hosting", "hosting"),
        "federation-b": ("site-b", "site-b"),
    }
    assert all(o["health"] == "unknown" for row in found.values() for o in row["observations"])
    first, peer = found["federation-1"], found["federation-b"]
    if case == "refusal-and-failure":
        assert first["facts"]["Validation read"] == validation.ENDED
        assert first["observations"][0]["failure"] == "NOT_VISIBLE"
        assert peer["facts"]["Response association"] == validation.MATCHED
        assert peer["facts"]["Reported validation status"] == "failure"
        assert peer["observations"][0]["failure"] is None
    else:
        # A's own result is kept; B's status is withheld rather than matched to any configured site.
        assert first["facts"]["Reported validation status"] == "success"
        assert peer["facts"]["Response association"] == validation.ADDRESS_WITHHELD
        assert peer["facts"]["Reported validation status"] == validation.STATUS_WITHHELD
        assert peer["observations"][0]["failure"] == "VALIDATION_ADDRESS"
    result = coverage(report)
    assert (result["count"], result["complete"]) == (1, False)

    # Independent readiness and enrichment, each under its own configured target.
    servers = {r["facts"]["Federation ID"]: r for r in report["resources"] if r["category"] == "servers"}
    assert {identifier: r["target"] for identifier, r in servers.items()} == {
        "federation-1": "hosting",
        "federation-b": "site-b",
    }
    assert servers["federation-b"]["facts"]["Admin address match"] == (
        "Configured admin root without its terminal /admin (documented site base)"
    )
    assert all(r["observations"][-1]["health"] == "healthy" for r in servers.values())
    assert {(r["name"], r["target"]) for r in report["resources"] if r["category"] == "services"} == {
        ("Roads", "hosting"),
        ("Parcels", "hosting"),
        ("Rivers", "site-b"),
    }

    # Exactly the two fixed Portal GETs: no aggregate call, retry or response-derived destination.
    checks = [r for r in enterprise.calls if r.url.path.endswith("/validate")]
    assert sorted(enterprise.path(r) for r in checks) == [VALIDATE, VALIDATE_B]
    for request in checks:
        assert (request.method, request.url.host, dict(request.url.params)) == (
            "GET",
            "example.test",
            {"f": "json"},
        )
        assert request.headers["X-Esri-Authorization"] == "Bearer synthetic-token-alice"
    by_host: dict[str, list[httpx.Request]] = {}
    for request in enterprise.calls:
        if request.url.host != "example.test":
            by_host.setdefault(request.url.host, []).append(request)
    assert set(by_host) == {"server.test", "admin.test", "server-b.test", "admin-b.test"}
    assert [r.url.path for r in by_host["server.test"]] == ["/arcgis/rest/info/healthcheck"]
    assert [r.url.path for r in by_host["server-b.test"]] == ["/gis/rest/info/healthcheck"]
    assert not any(
        "X-Esri-Authorization" in r.headers for r in by_host["server.test"] + by_host["server-b.test"]
    )
    # Each configured admin root receives only the token exchanged for its own public base.
    for host, root, token in (
        ("admin.test", "/arcgis/admin/", "synthetic-server-token"),
        ("admin-b.test", "/gis/admin/", SITE_B_TOKEN),
    ):
        assert all(r.url.path.startswith(root) for r in by_host[host])
        assert {r.headers.get("X-Esri-Authorization") for r in by_host[host]} == {f"Bearer {token}"}
    # The Portal credential goes only to Portal, once per configured public base.
    assert exchanges == [
        (SERVER["public_url"], "synthetic-token-alice"),
        (SITE_B["public_url"], "synthetic-token-alice"),
    ]

    stored = persisted_text(isolated_operation_storage)
    for text in (response.text, stored):
        for secret in (SENTINEL, "synthetic-token-alice", "synthetic-server-token", SITE_B_TOKEN):
            assert secret not in text
