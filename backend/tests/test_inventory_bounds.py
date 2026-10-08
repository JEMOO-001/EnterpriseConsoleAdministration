"""Bounds keep completed evidence while making interrupted scope explicit."""

import asyncio

import pytest

from app.inventory.run import CollectionRun
from app.inventory.service import InventoryService
from tests.operations_support import browser, console, ok, sign_in
from tests.test_inventory import SERVER, EnterprisePortal


@pytest.mark.parametrize("interrupt", ["limit", "deadline"])
def test_completed_service_runtime_survives_interrupted_enrichment(enterprise, monkeypatch, interrupt):
    if interrupt == "limit":
        monkeypatch.setattr(CollectionRun, "MAX_REQUESTS", 11)
    else:
        monkeypatch.setattr(InventoryService, "COLLECTION_SECONDS", 3)

        async def deadline(request):
            await asyncio.sleep(4)
            return ok({})

        enterprise.server_overrides["/arcgis/admin/services/Hosted/Roads.FeatureServer"] = deadline

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200, response.text
            report = response.json()
            assert report["limited"]
            service = next(r for r in report["resources"] if r["category"] == "services")
            assert service["name"] == "Roads"
            assert service["facts"]["Runtime state"] == "STARTED"
            assert service["observations"][0]["health"] == "healthy"
            assert len(service["observations"]) == 1
            for category, target in (
                ("servers", "Portal"),
                ("services", "hosting"),
                ("services", "hosting/Hosted"),
            ):
                row = next(
                    c for c in report["catalogs"] if c["category"] == category and c["target"] == target
                )
                assert row["count"] == 1 and not row["complete"]
            if interrupt == "limit":
                assert report["request_count"] == 11
                assert not any(r.url.path.endswith("Roads.FeatureServer") for r in enterprise.calls)

    asyncio.run(run())


@pytest.fixture
def enterprise(monkeypatch):
    from tests.operations_support import route_outbound

    portal = EnterprisePortal()
    route_outbound(monkeypatch, portal)
    return portal


def test_folder_named_root_has_a_distinct_count_from_site_root_services(enterprise):
    enterprise.server_overrides["/arcgis/admin/services"] = lambda request: ok(
        {
            "folders": ["Root"],
            "services": [{"serviceName": "SiteRoot", "type": "FeatureServer"}],
        }
    )
    enterprise.server_overrides["/arcgis/admin/services/Root"] = lambda request: ok(
        {
            "services": [{"serviceName": "FolderRoot", "type": "FeatureServer"}],
        }
    )

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            report = (await client.get("/api/inventory")).json()
            parent = next(
                c for c in report["catalogs"] if c["category"] == "services" and c["target"] == "hosting"
            )
            folder = next(c for c in report["catalogs"] if c["target"] == "hosting/Root")
            assert parent["complete"] and parent["count"] == 2
            assert folder["complete"] and folder["count"] == 1
            assert {r["name"] for r in report["resources"] if r["category"] == "services"} == {
                "SiteRoot",
                "FolderRoot",
            }

    asyncio.run(run())


@pytest.mark.parametrize("addresses", ["safe", "credentials"])
def test_reported_addresses_are_diagnostic_data_and_never_connection_authority(enterprise, addresses):
    if addresses == "credentials":
        enterprise.registration["url"] = "https://private-user:private-secret@untrusted.test/arcgis"
        enterprise.registration["adminUrl"] = "https://untrusted.test/admin?token=private-secret"

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            server = next(r for r in response.json()["resources"] if r["category"] == "servers")
            assert server["facts"]["Reported public base"] == (
                SERVER["public_url"] if addresses == "safe" else "Unknown"
            )
            assert server["facts"]["Reported admin base"] == (
                SERVER["admin_url"] if addresses == "safe" else "Unknown"
            )
            assert "private-secret" not in response.text and "private-user" not in response.text
            assert all(request.url.host == "example.test" for request in enterprise.calls)

    asyncio.run(run())
