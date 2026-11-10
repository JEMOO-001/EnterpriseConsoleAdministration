"""Synthetic Portal/Server peer and configuration for Data Store validation tests only.

Every value is synthetic. The peer records each request, enforces the fixed credential boundary
(no cookies; Server POSTs carry their token only in the form body) and serves documented-shape
bodies that also contain private sentinels which must never be retained or returned.
"""

import asyncio
import inspect
from urllib.parse import parse_qs

import httpx

from app.core.config import Settings

PORTAL = "https://portal.example/portal"
PUBLIC = "https://gateway.example/server"
ADMIN = "https://gis.example/server/admin"
SITE = "https://gis.example/server"
ORIGIN = "http://127.0.0.1:5173"
ORGANIZATION = "synthetic-org"
REGISTRATION = "registered-server"
PASSWORD = "synthetic-password-0123"
TOKENS = {"alice": "alice-portal-token-5c1e", "bob": "bob-portal-token-77ad"}
SERVER_TOKEN = "server-token-sentinel-41b0"
CONNECTION = "Server=db.internal;Password=connection-secret-9d2"
ADDRESS = "10.20.30.40"
MESSAGE = "native-message-sentinel-3f8a"
ITEM_ID = "a1b2c3d4-item-uuid-sentinel"
MACHINE = "dshost_01"
NATIVE_MACHINE = "DSHOST_01"
OTHER_MACHINE = "OTHER_HOST_9"
ITEMS = {
    "relational": "AGSDataStore_ds_rel",
    "tile_cache": "AGSDataStore_tile",
    "spatiotemporal": "AGSDataStore_bds",
    "graph": "AGSDataStore_graph",
    "object": "AGSDataStore_object",
}
ROOTS = {
    "relational": "enterpriseDatabases",
    "tile_cache": "nosqlDatabases",
    "spatiotemporal": "nosqlDatabases",
    "graph": "nosqlDatabases",
    "object": "cloudStores",
}
PRIVATE = (
    *TOKENS.values(),
    SERVER_TOKEN,
    PASSWORD,
    CONNECTION,
    ADDRESS,
    MESSAGE,
    ITEM_ID,
    MACHINE,
    NATIVE_MACHINE,
    OTHER_MACHINE,
    *ITEMS.values(),
)


def private_free(text: str) -> None:
    leaked = [value for value in PRIVATE if value.casefold() in text.casefold()]
    assert not leaked, leaked


def selector(kind: str, key: str | None = None) -> dict:
    return {
        "key": key or kind.replace("_", "-"),
        "label": f"{kind} store",
        "source": "hosting",
        "kind": kind,
        "item_name": ITEMS[kind],
        "machine": MACHINE,
    }


def configured(users=("alice",), **values) -> Settings:
    options = {
        "worker_enabled": False,
        "inventory_targets": [
            {
                "key": "hosting",
                "kind": "server",
                "label": "Hosting Server",
                "public_url": PUBLIC,
                "admin_url": ADMIN,
            }
        ],
        "data_validation_enabled": True,
        "data_validation_grants": [
            {"portal_url": PORTAL, "username": user, "source": "hosting", "operation": operation}
            for user in users
            for operation in ("validate_all", "machine")
        ],
        "data_validation_machines": [selector(kind) for kind in ITEMS],
        **values,
    }
    return Settings(_env_file=None, portal_url=PORTAL, console_origin=ORIGIN, **options)


def machine_body(kind: str) -> dict:
    """Synthetic bodies plus discarded private extras.

    Relational, tile-cache and spatiotemporal follow the Developer validatedatastore examples'
    carriers. Graph and object are representative conservative common-shape (`machines[]`)
    inputs only, not documented or verified native Graph/Object JSON.
    """
    extras = {"connectionString": CONNECTION, "message": MESSAGE, "adminURL": f"https://{ADDRESS}:2443/x"}
    if kind == "spatiotemporal":
        return {
            "nodes": [{"name": NATIVE_MACHINE, "role": "PRIMARY", "ip": ADDRESS}, {"name": OTHER_MACHINE}],
            "clusterStatus": "GREEN",
            "datastore.overallhealth": "Healthy",
            **extras,
        }
    if kind == "tile_cache":
        # Documented status-less shape with a separate unavailable list of strings.
        return {
            "machines": [{"name": OTHER_MACHINE, "role": "PRIMARY", "status": "Started"}],
            "unavailableMachines": [NATIVE_MACHINE],
            "datastore.overallhealth": "Unhealthy",
            **extras,
        }
    return {
        "status": "success",
        "machines": [
            {
                "name": OTHER_MACHINE,
                "role": "STANDBY",
                "status": "Stopped",
                "machine.overallhealth": "Unhealthy",
                "adminURL": f"https://{ADDRESS}:2443/arcgis/datastoreadmin",
            },
            {
                "name": NATIVE_MACHINE,
                # Graph follows primary/standby semantics; object is a cluster member example.
                "role": "CLUSTER_MEMBER" if kind == "object" else "PRIMARY",
                "status": "Started",
                "machine.overallhealth": "Healthy",
                "message": MESSAGE,
            },
        ],
        "datastore.overallhealth": "HealthyWithWarning",
        **extras,
    }


def item_rows(root: str) -> list[dict]:
    return [
        {
            "path": f"/{root}/{name}",
            "id": f"{ITEM_ID}-{kind}",
            "type": "anything-unused",
            "provider": "ignored",
            "info": {"isManaged": True, "connectionString": CONNECTION},
        }
        for kind, name in ITEMS.items()
        if ROOTS[kind] == root
    ]


class ValidationPeer:
    def __init__(self, clock):
        self.clock = clock
        self.roles = {"alice": "org_admin", "bob": "org_admin"}
        # A present key is reported as the native roleId of that user's (custom) role.
        self.role_ids: dict[str, object] = {}
        self.organization = ORGANIZATION
        self.servers = [{"id": REGISTRATION, "url": PUBLIC, "adminUrl": SITE}]
        self.items = {root: item_rows(root) for root in set(ROOTS.values())}
        self.calls: list[httpx.Request] = []
        self.posts: list[httpx.Request] = []
        self.respond = None
        self.on_post = None

    def validation_posts(self) -> list[str]:
        return [request.url.path for request in self.posts]

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        self.clock.advance(0.001)
        assert not request.headers.get("cookie")
        path = request.url.path
        form = parse_qs(request.content.decode()) if request.method == "POST" else {}
        bearer = request.headers.get("x-esri-authorization", "").removeprefix("Bearer ")
        users = {token: user for user, token in TOKENS.items()}
        expires = int((self.clock.now().timestamp() + 3600) * 1000)
        if path == "/portal/sharing/rest/generateToken":
            if "password" in form:
                assert form["password"] == [PASSWORD]
                return httpx.Response(
                    200, json={"token": TOKENS[form["username"][0]], "expires": expires, "ssl": True}
                )
            assert form["serverUrl"] == [PUBLIC] and form["token"][0] in users
            return httpx.Response(200, json={"token": SERVER_TOKEN, "expires": expires, "ssl": True})
        if path == "/portal/sharing/rest/community/self":
            user = users[bearer]
            return httpx.Response(
                200,
                json={
                    "username": user,
                    "fullName": user,
                    "role": self.roles[user],
                    **({"roleId": self.role_ids[user]} if user in self.role_ids else {}),
                    "disabled": False,
                    "orgId": self.organization,
                },
            )
        if path == "/portal/sharing/rest/portals/self":
            return httpx.Response(200, json={"id": self.organization})
        if path == f"/portal/sharing/rest/portals/{self.organization}/servers":
            return httpx.Response(200, json={"servers": self.servers})
        if path == "/server/rest/info":
            assert not bearer
            return httpx.Response(200, json={"owningSystemUrl": PORTAL})
        if path == "/server/admin/data/findItems" and request.method == "GET":
            assert bearer == SERVER_TOKEN
            root = request.url.params["ancestorPath"].removeprefix("/")
            return httpx.Response(200, json={"items": self.items.get(root, [])})
        if path.startswith("/server/admin/data/") and request.method == "POST":
            assert form["token"] == [SERVER_TOKEN] and form["f"] == ["json"] and set(form) == {"f", "token"}
            assert not bearer and not request.url.params
            self.posts.append(request)
            if self.on_post is not None:
                await self.on_post(request)
            if self.respond is not None:
                result = self.respond(request)
                return await result if inspect.isawaitable(result) else result
            if path.endswith("/validateAllDataItems"):
                return httpx.Response(200, json={"status": "success", "message": MESSAGE})
            kind = next(kind for kind, name in ITEMS.items() if f"/{name}/" in path)
            return httpx.Response(200, json=machine_body(kind))
        return httpx.Response(404, json={"error": {"code": 404}})


class Held:
    """Hold native POSTs until released; counts exactly what arrived."""

    def __init__(self):
        self.arrived = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, request) -> None:
        self.arrived.set()
        await self.release.wait()
