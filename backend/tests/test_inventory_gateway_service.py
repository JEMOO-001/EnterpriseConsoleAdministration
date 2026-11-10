"""Gateway catalogue completeness and saved gateway evidence through the real app and snapshots.

Outbound Enterprise HTTP, DNS and the TLS connection are synthetic; storage is the migrated
temporary database of each console.
"""

import asyncio
from datetime import UTC, datetime

import pytest

from app.inventory.models import InventoryReport
from app.inventory.service import InventoryService
from app.inventory.snapshots import SnapshotService
from app.operations.records import Actor
from tests.operations_support import PORTAL, ManualClock, browser, console, route_outbound, sign_in
from tests.test_inventory import EnterprisePortal
from tests.test_inventory_gateways import ROW, VALID, Connection, Writer

GATEWAY = {
    "key": "edge",
    "kind": "gateway",
    "label": "Edge gateway",
    "public_url": "https://edge.test/portal",
}
DNS, TLS, CERTIFICATE = (
    "network/configured-gateway/dns",
    "network/configured-gateway/tls",
    "network/configured-gateway/tls-certificate",
)


@pytest.fixture
def enterprise(monkeypatch):
    portal = EnterprisePortal()
    route_outbound(monkeypatch, portal)
    return portal


def synthetic_network(monkeypatch, *, resolve_error=None, connect_wait=None):
    async def resolve(host, port, **options):
        assert (host, port) == ("edge.test", 443)
        if resolve_error:
            raise resolve_error
        return [ROW]

    async def connect(host, port, **options):
        if connect_wait is not None:
            await connect_wait.wait()
        return object(), Writer(Connection(VALID))

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
    monkeypatch.setattr("app.inventory.gateways.asyncio.open_connection", connect)


def gateway_evidence(report: dict) -> tuple[dict, dict]:
    [resource] = [r for r in report["resources"] if r["category"] == "gateways"]
    [catalog] = [c for c in report["catalogs"] if c["category"] == "gateways"]
    return resource, catalog


@pytest.mark.parametrize("outcome", ["complete", "dns"])
def test_catalogue_completeness_requires_each_gateway_check_and_reports_transport(
    enterprise, monkeypatch, outcome
):
    async def run():
        synthetic_network(monkeypatch, resolve_error=OSError("private") if outcome == "dns" else None)
        async with console(inventory_targets=[GATEWAY]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200, response.text
            report = response.json()
            resource, catalog = gateway_evidence(report)
            sources = [o["source"] for o in resource["observations"]]
            if outcome == "complete":
                assert sources == [DNS, TLS, CERTIFICATE]
                assert catalog["complete"] and catalog["count"] == 1
                # The catalogue keeps transport evidence, not the locally derived expiry check.
                assert catalog["observation"]["source"] == TLS
                assert resource["observations"][2]["health"] == "healthy"
            else:
                assert sources == [DNS]
                assert not catalog["complete"]
                assert catalog["observation"]["source"] == DNS
                assert catalog["observation"]["health"] == "unknown"
            assert any("leaf certificate" in limitation for limitation in report["limitations"])
            # The private saved snapshot is exactly what the inspection returned.
            latest = (await client.get("/api/inventory/latest")).json()
            assert latest == report

    asyncio.run(run())


def test_interrupted_gateway_inspection_is_configured_but_unfinished(enterprise, monkeypatch):
    monkeypatch.setattr(InventoryService, "COLLECTION_SECONDS", 2)

    async def run():
        synthetic_network(monkeypatch, connect_wait=asyncio.Event())
        async with console(inventory_targets=[GATEWAY]) as app, browser(app) as client:
            await sign_in(client)
            report = (await client.get("/api/inventory")).json()
            resource, catalog = gateway_evidence(report)
            assert report["limited"]
            assert [o["source"] for o in resource["observations"]] == [DNS]
            assert not catalog["complete"] and catalog["count"] == 0
            assert catalog["observation"]["availability"] == "limited"
            assert catalog["observation"]["health"] == "unknown"
            assert "configured but did not finish" in catalog["observation"]["message"]

    asyncio.run(run())


LEGACY = {
    "key": "gateway:edge",
    "category": "gateways",
    "name": "Edge gateway",
    "target": "edge",
    "facts": {
        "Configured base": "https://edge.test/portal",
        "Port": "443",
        "Resolved address count": "3",
        "TLS valid until": "Jan  1 00:00:00 2030 GMT",
    },
    "observations": [
        {
            "source": DNS,
            "checked_at": "2026-10-01T00:00:00Z",
            "duration_ms": 5,
            "health": "down",
            "availability": "unavailable",
            "failure": "DNS_UNAVAILABLE",
            "message": "DNS resolution was not established.",
        }
    ],
}


def test_saved_legacy_and_current_gateway_rows_round_trip_without_rewrites():
    async def run():
        async with console() as app:
            clock = ManualClock(datetime(2026, 10, 22, tzinfo=UTC))
            snapshots = SnapshotService(app.state.operations.database, clock=clock)
            alice, other = Actor.of(PORTAL, "alice"), Actor.of(PORTAL, "bob")
            current = {
                **LEGACY,
                "facts": {"TLS valid until": "2026-11-21T12:00:00+00:00"},
                "observations": [
                    {
                        "source": CERTIFICATE,
                        "checked_at": "2026-10-21T12:00:00Z",
                        "health": "degraded",
                        "failure": "CERTIFICATE_EXPIRY_WARNING",
                        "message": "At its read time, the presented certificate expires in less than 30 days.",
                    }
                ],
            }
            report = InventoryReport.model_validate(
                {
                    "actor": "alice",
                    "portal_url": alice.portal,
                    "checked_at": clock.now(),
                    "duration_ms": 0,
                    "resources": [LEGACY, current],
                    "catalogs": [],
                    "limited": False,
                    "request_count": 0,
                    "scope": "Synthetic gateway snapshot",
                    "limitations": [],
                }
            )
            saved = await snapshots.save(alice, report)
            # Read long after the 30-day threshold would have changed: the stored conclusion stays.
            clock.advance(29 * 86400)
            latest = await snapshots.latest(alice)
            assert latest == saved
            legacy, warning = latest.resources
            assert legacy.observations[0].health == "down"
            assert legacy.facts["TLS valid until"] == "Jan  1 00:00:00 2030 GMT"
            assert warning.observations[0].failure == "CERTIFICATE_EXPIRY_WARNING"
            assert await snapshots.latest(other) is None

    asyncio.run(run())
