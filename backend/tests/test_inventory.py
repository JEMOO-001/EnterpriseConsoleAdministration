"""Real app/session/traces/migrated snapshots with only outbound Enterprise HTTP synthetic."""

import asyncio
import time
from urllib.parse import parse_qs

import pytest

from tests.operations_support import (
    FakePortal,
    browser,
    console,
    ok,
    persisted_text,
    route_outbound,
    sign_in,
    sign_out,
)

SERVER = {
    "key": "hosting",
    "kind": "server",
    "label": "Hosting server",
    "public_url": "https://server.test/arcgis",
    "admin_url": "https://admin.test:6443/arcgis/admin",
}
SENTINEL = "must-never-persist-encrypted-credential"


class EnterprisePortal(FakePortal):
    def __init__(self):
        super().__init__()
        self.server_overrides = {}
        self.registration = {
            "id": "federation-1",
            "name": "Hosting site",
            "url": SERVER["public_url"],
            "adminUrl": SERVER["admin_url"],
            "serverRole": "HOSTING_SERVER",
            "serverFunction": "",
        }
        self.indexer = {
            "indexes": [
                {"name": "users", "databaseCount": 51, "indexCount": 51},
                {"name": "groups", "databaseCount": 325, "indexCount": 325},
                {"name": "search", "databaseCount": 8761, "indexCount": 8760},
            ],
            "syncStatus": True,
        }
        expires = int((time.time() + 180 * 86400) * 1000)
        self.license = {
            "currentRegisteredMembers": 12,
            "maximumRegisteredMembers": 100,
            "version": "11.4",
            "userTypes": [
                {
                    "id": "creatorUT",
                    "expiration": expires,
                    "currentRegisteredMembers": 5,
                    "maximumRegisteredMembers": 50,
                    "itemId": SENTINEL,
                }
            ],
            "appBundles": [{"id": "fieldApps", "expiration": expires, "maximumRegisteredMembers": 50}],
            "apps": [{"id": "arcgisNavigator", "expiration": expires, "maximumRegisteredMembers": 10}],
            "extensions": [{"id": "workflowManager", "expiration": expires, "maximumRegisteredMembers": 5}],
            "portalCapabilities": [{"id": "notebooks", "expiration": expires, "licenseString": SENTINEL}],
            "licenseManagerInfo": {"url": f"https://{SENTINEL}.test", "owner": SENTINEL},
            "purchase": {"contact": SENTINEL},
        }
        # Native validation of a registration; each registration ID gets its own response.
        self.validations = {"federation-1": self.validation("federation-1")}

    @staticmethod
    def validation(identifier: str, status: str = "success") -> dict:
        return {
            "serverId": identifier,
            "status": status,
            "adminUrl": "https://admin.test:6443/arcgis",
            "messages": [SENTINEL],
            "detail": {"url": f"https://{SENTINEL}.test", "token": SENTINEL},
        }

    def default(self, request):
        if request.url.host == "example.test":
            path = self.path(request)
            if path.startswith("portaladmin/federation/servers/") and path.endswith("/validate"):
                identifier = path.removeprefix("portaladmin/federation/servers/").removesuffix("/validate")
                if identifier in self.validations:
                    return ok(self.validations[identifier])
            if path == "portaladmin/system/indexer/status":
                return ok(self.indexer)
            if path == "portaladmin/license":
                return ok(self.license)
            if (
                path == "sharing/rest/community/self"
                and request.headers.get("X-Esri-Authorization") == "Bearer backend-inventory-token"
            ):
                return ok({"username": "alice", "disabled": False})
            if path == "sharing/rest/portals/self":
                return ok({"id": "org-123"})
            if path == "sharing/rest/portals/org-123/servers":
                return ok({"servers": [self.registration]})
            if path == "sharing/rest/generateToken" and "serverUrl" in parse_qs(request.content.decode()):
                form = parse_qs(request.content.decode())
                assert form["serverUrl"] == [SERVER["public_url"]]
                assert form["token"] in (["synthetic-token-alice"], ["backend-inventory-token"])
                return ok(
                    {
                        "token": "synthetic-server-token",
                        "ssl": True,
                        "expires": int((time.time() + 3600) * 1000),
                    }
                )
            if path == "portaladmin/machines":
                return ok(
                    {
                        "machines": [
                            {
                                "machineName": "portal-machine",
                                "role": "primary",
                                "platform": "Windows",
                                "adminURL": "https://untrusted.test:7443/arcgis",
                            }
                        ]
                    }
                )
            if path == "portaladmin/machines/status/portal-machine":
                return ok({"status": "success"})
            if path == "portaladmin/security/sslCertificates":
                return ok({"sslCertificates": ["portal-cert"]})
            if path.endswith("/portal-cert"):
                return self.certificate()
            return super().default(request)
        override = self.server_overrides.get(request.url.path)
        if override:
            return override(request)
        if request.url.host == "server.test":
            assert "X-Esri-Authorization" not in request.headers
            assert request.url.path == "/arcgis/rest/info/healthcheck"
            return ok({"success": True})
        assert request.url.host == "admin.test"
        assert request.headers.get("X-Esri-Authorization") == "Bearer synthetic-server-token"
        path = request.url.path.removeprefix("/arcgis/admin/")
        if path == "services":
            return ok({"folders": ["Hosted", "Maps"], "services": []})
        if path in ("services/Hosted", "services/Maps"):
            return ok(
                {
                    "services": [
                        {
                            "serviceName": "Roads" if path.endswith("Hosted") else "Parcels",
                            "type": "FeatureServer",
                        }
                    ]
                }
            )
        if path.startswith("services/") and path.endswith("/status"):
            return ok(
                {"configuredState": "STARTED", "realTimeState": "STOPPED" if "Parcels" in path else "STARTED"}
            )
        if path.startswith("services/"):
            return ok(
                {
                    "minInstancesPerNode": 1,
                    "maxInstancesPerNode": 4,
                    "maxWaitTime": 60,
                    "properties": {"password": SENTINEL},
                }
            )
        if path == "machines":
            return ok(
                {
                    "machines": [
                        {
                            "machineName": "server-machine",
                            "platform": "Windows",
                            "adminURL": "https://untrusted.test/admin",
                        }
                    ]
                }
            )
        if path == "machines/server-machine/status":
            return ok({"configuredState": "STARTED", "realTimeState": "STARTED"})
        if path == "machines/server-machine/sslcertificates":
            return ok({"certificates": ["server-cert"]})
        if path.endswith("/server-cert"):
            return self.certificate()
        if path == "data/findItems":
            assert request.url.params.get("ancestorPath")
            if request.url.params["ancestorPath"] == "/enterpriseDatabases":
                return ok(
                    {
                        "items": [
                            {
                                "id": "database-1",
                                "type": "egdb",
                                "info": {
                                    "isManaged": True,
                                    "dataStoreConnectionType": "shared",
                                    "connectionString": SENTINEL,
                                    "password": SENTINEL,
                                },
                                "secret": SENTINEL,
                            }
                        ]
                    }
                )
            return ok({"items": []})
        return ok({"error": {"code": 404, "message": SENTINEL}})

    @staticmethod
    def certificate():
        return ok(
            {
                "issuer": "CN=Fixture CA",
                "subject": "CN=Fixture",
                "validFromEpoch": int((time.time() - 3600) * 1000),
                "validUntilEpoch": int((time.time() + 45 * 86400) * 1000),
                "privateKey": SENTINEL,
            }
        )


@pytest.fixture
def enterprise(monkeypatch):
    portal = EnterprisePortal()
    route_outbound(monkeypatch, portal)
    return portal


def test_inventory_traverses_real_folders_keeps_health_independent_and_persists_safe_snapshot(
    enterprise, isolated_operation_storage
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200, response.text
            report = response.json()
            assert report["id"] and report["actor"] == "alice"
            assert not report["limited"]
            resources = report["resources"]
            services = [r for r in resources if r["category"] == "services"]
            assert {r["name"] for r in services} == {"Roads", "Parcels"}
            parcels = next(r for r in services if r["name"] == "Parcels")
            assert parcels["facts"]["Configured state"] == "STARTED"
            assert parcels["facts"]["Runtime state"] == "STOPPED"
            assert parcels["observations"][0]["health"] == "down"
            assert (
                next(r for r in resources if r["category"] == "data_stores")["observations"][0]["health"]
                == "unknown"
            )
            assert len([r for r in resources if r["category"] == "certificates"]) == 2
            assert all(
                r["observations"][0]["health"] == "healthy"
                for r in resources
                if r["category"] == "certificates"
            )
            latest = (await client.get("/api/inventory/latest")).json()
            assert latest["id"] == report["id"]
            trace = (await client.get(f"/api/traces/{response.headers['X-Console-Trace-ID']}")).json()
            assert trace["trace"]["operation"] == "inventory.collect"
            assert trace["trace"]["step_count"] == report["request_count"]
            assert all("admin.test" not in (s["endpoint"] or "") for s in trace["steps"])
            assert SENTINEL not in response.text and "synthetic-server-token" not in response.text
            assert not any(r.url.host == "untrusted.test" for r in enterprise.calls)
        stored = persisted_text(isolated_operation_storage)
        for secret in (SENTINEL, "synthetic-token-alice", "synthetic-server-token"):
            assert secret not in stored
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            assert (await client.get("/api/inventory/latest")).json()["id"] == report["id"]

    asyncio.run(run())


def test_unconfigured_discovery_never_contacts_reported_targets(enterprise):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            report = (await client.get("/api/inventory")).json()
            assert any(
                r["category"] == "servers" and r["facts"]["Trust"].startswith("Not configured")
                for r in report["resources"]
            )
            assert any(c["category"] == "services" and not c["complete"] for c in report["catalogs"])
            assert all(r.url.host == "example.test" for r in enterprise.calls)
            assert len(enterprise.sent("sharing/rest/generateToken")) == 1  # sign-in only

    asyncio.run(run())


def test_partial_forbidden_folder_preserves_observed_services_and_failure_status(enterprise):
    enterprise.server_overrides["/arcgis/admin/services/Maps"] = lambda request: ok(
        {"error": {"code": 403, "message": SENTINEL}}
    )

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200
            report = response.json()
            assert [r["name"] for r in report["resources"] if r["category"] == "services"] == ["Roads"]
            catalog = next(c for c in report["catalogs"] if c["target"] == "hosting/Maps")
            assert not catalog["complete"] and catalog["observation"]["health"] == "unknown"
            assert (
                catalog["observation"]["http_status"] == 200 and catalog["observation"]["arcgis_code"] == 403
            )
            assert SENTINEL not in response.text

    asyncio.run(run())


def test_latest_snapshot_is_private_and_anonymous_inventory_requires_sign_in(enterprise):
    async def run():
        async with console() as app, browser(app) as owner, browser(app) as reader:
            anonymous = await owner.get("/api/inventory")
            assert anonymous.status_code == 403
            assert not enterprise.calls
            await sign_in(owner)
            assert (await owner.get("/api/inventory")).status_code == 200
            await sign_in(reader, "Alice")
            assert (await reader.get("/api/inventory/latest")).json() is None
            await sign_out(owner)
            assert (await owner.get("/api/inventory/latest")).status_code == 403

    asyncio.run(run())
