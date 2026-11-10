"""Synthetic upstream administrative endpoints for browser verification of real inventory code."""

import time
from urllib.parse import parse_qs

import httpx

SERVER = {
    "key": "fixture-hosting",
    "kind": "server",
    "label": "Synthetic hosting server",
    "public_url": "https://server.fixture.test/arcgis",
    "admin_url": "https://admin.fixture.test:6443/arcgis/admin",
}


def inventory_response(request: httpx.Request, username: str) -> httpx.Response | None:
    path = request.url.path

    def reply(body):
        return httpx.Response(200, json=body)

    if path.endswith("/generateToken") and "serverUrl" in parse_qs(request.content.decode()):
        return reply(
            {"token": "synthetic-server-fixture", "ssl": True, "expires": int((time.time() + 3600) * 1000)}
        )
    if path.endswith("/portals/self"):
        return reply({"id": "fixture-org"})
    if path.endswith("/portals/fixture-org/servers"):
        return reply(
            {
                "servers": [
                    {
                        "id": "hosting-site",
                        "name": "Synthetic hosting site",
                        "url": SERVER["public_url"],
                        "adminUrl": SERVER["admin_url"],
                        "serverRole": "HOSTING_SERVER",
                        "serverFunction": "",
                    },
                    {
                        "id": "unconfigured-site",
                        "name": "Reported site without trust configuration",
                        "url": "https://unconfigured.fixture.test/arcgis",
                        "adminUrl": "https://unconfigured.fixture.test:6443/arcgis/admin",
                        "serverRole": "FEDERATED_SERVER",
                    },
                ]
            }
        )
    portal = path.removeprefix("/portal/portaladmin/")
    if path.startswith("/portal/portaladmin/") and not path.endswith("healthCheck"):
        if username != "fixture-owner":
            return reply({"error": {"code": 403, "message": "Synthetic administrative permission refusal"}})
        if portal == "machines":
            return reply(
                {"machines": [{"machineName": "PORTAL-01", "role": "primary", "platform": "Windows"}]}
            )
        if portal == "machines/status/PORTAL-01":
            return reply({"status": "success"})
        if portal == "security/sslCertificates":
            return reply({"sslCertificates": ["portal-fixture-cert"]})
        if portal.endswith("/portal-fixture-cert"):
            return certificate(45)
        if portal == "system/indexer/status":
            return reply(
                {
                    "indexes": [
                        {"name": "users", "databaseCount": 51, "indexCount": 51},
                        {"name": "groups", "databaseCount": 0, "indexCount": 0},
                        {"name": "search", "databaseCount": 8761, "indexCount": 8754},
                    ],
                    "syncStatus": False,
                }
            )
        if portal == "license":
            return reply(license_body())
        if portal == "federation/servers/hosting-site/validate":
            # The documented registration site base, while the registration keeps the API root.
            return reply(
                {
                    "serverId": "hosting-site",
                    "status": "success with warnings",
                    "adminUrl": "https://admin.fixture.test:6443/arcgis",
                    "messages": ["Synthetic native warning that the Console never retains"],
                }
            )
    if request.url.host == "server.fixture.test":
        assert path == "/arcgis/rest/info/healthcheck"
        return reply({"success": True})
    if request.url.host != "admin.fixture.test":
        return None
    assert request.headers.get("X-Esri-Authorization") == "Bearer synthetic-server-fixture"
    admin = path.removeprefix("/arcgis/admin/")
    if admin == "services":
        return reply({"folders": ["Hosted", "Maps", "Restricted"], "services": []})
    if admin == "services/Restricted":
        return reply({"error": {"code": 403, "message": "Synthetic folder refusal"}})
    if admin in ("services/Hosted", "services/Maps"):
        return reply(
            {
                "services": [
                    {
                        "serviceName": "Roads" if admin.endswith("Hosted") else "Parcels",
                        "type": "FeatureServer",
                    }
                ]
            }
        )
    if admin.startswith("services/") and admin.endswith("/status"):
        return reply(
            {"configuredState": "STARTED", "realTimeState": "STOPPED" if "Parcels" in admin else "STARTED"}
        )
    if admin.startswith("services/"):
        return reply(
            {
                "minInstancesPerNode": 1,
                "maxInstancesPerNode": 4,
                "maxWaitTime": 60,
                "maxUsageTime": 600,
                "maxIdleTime": 1800,
            }
        )
    if admin == "machines":
        return reply({"machines": [{"machineName": "SERVER-01", "platform": "Windows"}]})
    if admin == "machines/SERVER-01/status":
        return reply({"configuredState": "STARTED", "realTimeState": "STARTED"})
    if admin == "machines/SERVER-01/sslcertificates":
        return reply({"certificates": ["server-fixture-cert"]})
    if admin.endswith("/server-fixture-cert"):
        return certificate(-2)
    if admin == "data/findItems":
        return reply(
            {
                "items": [
                    {
                        "id": "fixture-database",
                        "type": "egdb",
                        "info": {"isManaged": True, "dataStoreConnectionType": "shared"},
                    }
                ]
                if request.url.params.get("ancestorPath") == "/enterpriseDatabases"
                else []
            }
        )
    return reply({"error": {"code": 404}})


def license_body() -> dict:
    def days(count: int) -> int:
        return int((time.time() + count * 86400) * 1000)

    return {
        "currentRegisteredMembers": 42,
        "maximumRegisteredMembers": 250,
        "version": "11.4",
        "userTypes": [
            {
                "id": "creatorUT",
                "expiration": days(20),
                "currentRegisteredMembers": 30,
                "maximumRegisteredMembers": 100,
            },
            {"id": "viewerUT", "expiration": days(200), "maximumRegisteredMembers": 150},
        ],
        "appBundles": [{"id": "fieldApps", "expiration": days(-3), "maximumRegisteredMembers": 100}],
        "apps": [],
        "extensions": [{"id": "workflowManager", "expiration": 0, "maximumRegisteredMembers": 5}],
        "portalCapabilities": [{"id": "notebooks", "expiration": days(400)}],
    }


def certificate(days: int) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "subject": "CN=Synthetic fixture",
            "issuer": "CN=Fixture CA",
            "validFromEpoch": int((time.time() - 90 * 86400) * 1000),
            "validUntilEpoch": int((time.time() + days * 86400) * 1000),
        },
    )
