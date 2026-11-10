"""Certificate validity through the real app, native client, inventory and private snapshots.

Only outbound Enterprise HTTP and the certificate interpretation clock are injected.
No host, certificate store or real Portal is contacted.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.operations_support import ManualClock, browser, console, ok, route_outbound, sign_in
from tests.test_inventory import SERVER, EnterprisePortal

START = datetime(2026, 1, 1, tzinfo=UTC)
END = datetime(2026, 11, 21, 12, tzinfo=UTC)
SENTINEL = "private-certificate-date-or-key"


def millis(value: datetime) -> int:
    return int(value.timestamp() * 1000)


@pytest.fixture
def certificate_peer(monkeypatch):
    peer = EnterprisePortal()
    route_outbound(monkeypatch, peer)
    return peer


def provide_metadata(monkeypatch, payload: dict):
    # A deliberately malformed upstream can send non-finite JSON numbers. Exercise
    # the real reader/projection, rather than failing in httpx's strict JSON encoder.
    monkeypatch.setattr(
        EnterprisePortal,
        "certificate",
        staticmethod(
            lambda: httpx.Response(
                200, content=json.dumps(payload), headers={"Content-Type": "application/json"}
            )
        ),
    )


def certificates(report: dict) -> list[dict]:
    rows = [r for r in report["resources"] if r["category"] == "certificates"]
    assert len(rows) == 2  # The fixture traverses both Portal and configured Server catalogues.
    return rows


@pytest.mark.parametrize(
    ("checked_at", "health", "failure"),
    [
        (END - timedelta(days=31), "healthy", None),
        (END - timedelta(days=30), "healthy", None),
        (END - timedelta(days=30) + timedelta(microseconds=1), "degraded", "CERTIFICATE_EXPIRY_WARNING"),
        (END - timedelta(days=7), "degraded", "CERTIFICATE_EXPIRY_WARNING"),
        (END - timedelta(days=7) + timedelta(microseconds=1), "degraded", "CERTIFICATE_EXPIRY_CRITICAL"),
        (END - timedelta(microseconds=1), "degraded", "CERTIFICATE_EXPIRY_CRITICAL"),
        (END, "degraded", "CERTIFICATE_CATALOGUE_EXPIRED"),
        (END + timedelta(days=1), "degraded", "CERTIFICATE_CATALOGUE_EXPIRED"),
        (START - timedelta(microseconds=1), "degraded", "CERTIFICATE_CATALOGUE_NOT_YET_VALID"),
        (START, "healthy", None),
    ],
)
def test_catalogue_validity_is_exact_at_its_recorded_interpretation_time(
    certificate_peer, monkeypatch, checked_at, health, failure
):
    clock = ManualClock(checked_at)
    monkeypatch.setattr("app.inventory.certificates.Clock", lambda: clock)
    provide_metadata(
        monkeypatch, {"validFromEpoch": millis(START), "validUntilEpoch": millis(END), "privateKey": SENTINEL}
    )

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200, response.text
            report = response.json()
            for row in certificates(report):
                [observation] = row["observations"]
                assert (observation["health"], observation["failure"]) == (health, failure)
                assert observation["availability"] == "observed"
                assert datetime.fromisoformat(observation["checked_at"]) == checked_at
                assert row["facts"]["Valid from"] == START.isoformat()
                assert row["facts"]["Valid until"] == END.isoformat()
                assert "does not establish trust" in observation["message"]
                assert "application health" in observation["message"]
            assert SENTINEL not in response.text
            trace = (await client.get(f"/api/traces/{response.headers['X-Console-Trace-ID']}")).json()
            assert trace["trace"]["step_count"] == report["request_count"]

    asyncio.run(run())


@pytest.mark.parametrize(
    "overrides",
    [
        {"validUntilEpoch": None},
        {"validFromEpoch": None},
        {"validUntilEpoch": SENTINEL},
        {"validUntilEpoch": True},
        {"validUntilEpoch": float("nan")},
        {"validUntilEpoch": float("inf")},
        {"validUntilEpoch": 10**100},
        {"validUntilEpoch": millis(START) - 1},
    ],
)
def test_bad_catalogue_dates_do_not_inherit_healthy_from_a_successful_metadata_read(
    certificate_peer, monkeypatch, overrides
):
    clock = ManualClock(END - timedelta(days=45))
    monkeypatch.setattr("app.inventory.certificates.Clock", lambda: clock)
    provide_metadata(
        monkeypatch,
        {
            "validFromEpoch": millis(START),
            "validUntilEpoch": millis(END),
            "privateKey": SENTINEL,
            **overrides,
        },
    )

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200, response.text
            report = response.json()
            for row in certificates(report):
                [observation] = row["observations"]
                assert (observation["health"], observation["availability"], observation["failure"]) == (
                    "unknown",
                    "unavailable",
                    "CERTIFICATE_CATALOGUE_DATES_UNAVAILABLE",
                )
                assert observation["http_status"] == 200
            # Catalogue completeness describes the enumerated aliases, not validity/trust.
            assert all(c["complete"] for c in report["catalogs"] if c["category"] == "certificates")
            assert SENTINEL not in response.text
            latest = await client.get("/api/inventory/latest")
            assert latest.json() == report and SENTINEL not in latest.text

    asyncio.run(run())


def test_saved_certificate_conclusions_are_not_recomputed_against_a_later_clock(
    certificate_peer, monkeypatch
):
    clock = ManualClock(END - timedelta(days=5))
    monkeypatch.setattr("app.inventory.certificates.Clock", lambda: clock)
    provide_metadata(monkeypatch, {"validFromEpoch": millis(START), "validUntilEpoch": millis(END)})

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            report = (await client.get("/api/inventory")).json()
            before = len(certificate_peer.calls)
            clock.advance(10 * 86400)
            latest = (await client.get("/api/inventory/latest")).json()
            assert latest == report and len(certificate_peer.calls) == before
            assert all(
                r["observations"][0]["failure"] == "CERTIFICATE_EXPIRY_CRITICAL" for r in certificates(latest)
            )
            # Only a new explicit inspection produces a new, now-expired interpretation.
            refreshed = (await client.get("/api/inventory")).json()
            assert all(
                r["observations"][0]["failure"] == "CERTIFICATE_CATALOGUE_EXPIRED"
                for r in certificates(refreshed)
            )

    asyncio.run(run())


def test_unavailable_metadata_preserves_the_native_failure_instead_of_inventing_validity(
    certificate_peer, monkeypatch
):
    monkeypatch.setattr(
        EnterprisePortal,
        "certificate",
        staticmethod(lambda: ok({"error": {"code": 403, "message": SENTINEL}})),
    )

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200, response.text
            for row in certificates(response.json()):
                [observation] = row["observations"]
                assert observation["health"] == "unknown" and observation["arcgis_code"] == 403
                assert observation["failure"] != "CERTIFICATE_CATALOGUE_DATES_UNAVAILABLE"
                assert row["facts"]["Valid until"] == "Unknown"
            assert SENTINEL not in response.text

    asyncio.run(run())
