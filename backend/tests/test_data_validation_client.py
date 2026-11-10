"""The two fixed Data Store validation POSTs on the shared inventory transport."""

import asyncio
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr

from app.inventory.client import InventoryClient, InventoryRequestError
from tests.test_inventory_client import PORTAL, PORTAL_TOKEN, REFERER, SERVER, SERVER_TOKEN, Session

ROOTS = ("enterpriseDatabases", "nosqlDatabases", "cloudStores")


def client(handler, *, timeout: float = 8.0) -> tuple[InventoryClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    async def record(request):
        seen.append(request)
        return await handler(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(record), timeout=timeout)
    return InventoryClient(http, PORTAL, Session().lease, REFERER, asyncio.Semaphore(2)), seen


async def nothing():
    return None


async def success(request):
    return httpx.Response(200, json={"status": "success"})


def test_both_fixed_posts_send_the_server_token_only_in_the_form_body():
    async def run():
        inventory, seen = client(success)
        await inventory.server_validate_all_data_items(
            SERVER, SecretStr(SERVER_TOKEN), before_dispatch=nothing
        )
        for root in ROOTS:
            await inventory.server_validate_data_store_machine(
                SERVER, SecretStr(SERVER_TOKEN), root, "AGSDataStore_x", "DS_HOST_01", before_dispatch=nothing
            )
        return seen

    seen = asyncio.run(run())
    assert [request.url.path for request in seen] == [
        "/server/data/validateAllDataItems",
        *[f"/server/data/items/{root}/AGSDataStore_x/machines/DS_HOST_01/validate" for root in ROOTS],
    ]
    for request in seen:
        assert request.method == "POST" and not request.url.params
        assert parse_qs(request.content.decode()) == {"f": ["json"], "token": [SERVER_TOKEN]}
        assert "x-esri-authorization" not in request.headers and not request.headers.get("cookie")


@pytest.mark.parametrize(
    "arguments",
    [
        {"token": PORTAL_TOKEN},
        {"hook": None},
        {"root": "../enterpriseDatabases"},
        {"root": "dataStores"},
        {"item": ".."},
        {"item": "a..b"},
        {"item": "a/b"},
        {"item": "a%2fb"},
        {"item": "a\n"},
        {"machine": " host"},
        {"machine": "host?x=1"},
        {"machine": "host#x"},
    ],
)
def test_portal_credential_missing_intent_and_unsafe_segments_refuse_before_any_request(arguments):
    async def run():
        inventory, seen = client(success)
        with pytest.raises(ValueError):
            await inventory.server_validate_data_store_machine(
                SERVER,
                SecretStr(arguments.get("token", SERVER_TOKEN)),
                arguments.get("root", "nosqlDatabases"),
                arguments.get("item", "AGSDataStore_x"),
                arguments.get("machine", "DS_HOST_01"),
                before_dispatch=arguments.get("hook", nothing),
            )
        with pytest.raises(ValueError):
            await inventory.server_validate_all_data_items(
                SERVER, SecretStr(PORTAL_TOKEN), before_dispatch=nothing
            )
        return seen

    assert asyncio.run(run()) == []


def test_only_the_validation_posts_use_the_fixed_validation_bound(monkeypatch):
    monkeypatch.setattr(InventoryClient, "VALIDATION_DEADLINE_SECONDS", 0.05)
    monkeypatch.setattr(InventoryClient, "DEADLINE_SECONDS", 1.0)

    async def slow(request):
        await asyncio.sleep(0.2)
        return httpx.Response(200, json={"status": "success", "services": []})

    async def run():
        inventory, _ = client(slow)
        with pytest.raises(InventoryRequestError) as error:
            await inventory.server_validate_all_data_items(
                SERVER, SecretStr(SERVER_TOKEN), before_dispatch=nothing
            )
        # An ordinary read keeps its own, longer bound.
        read = await inventory.read(
            SERVER, ("services",), "server/admin/services", token=SecretStr(SERVER_TOKEN)
        )
        return error.value.code, read.http_status

    assert asyncio.run(run()) == ("TIMEOUT", 200)


def test_validation_transport_overrides_a_short_shared_timeout_without_changing_other_reads():
    async def run():
        inventory, seen = client(success, timeout=3.0)
        await inventory.server_validate_all_data_items(
            SERVER, SecretStr(SERVER_TOKEN), before_dispatch=nothing
        )
        await inventory.server_validate_data_store_machine(
            SERVER,
            SecretStr(SERVER_TOKEN),
            "nosqlDatabases",
            "AGSDataStore_x",
            "DS_HOST_01",
            before_dispatch=nothing,
        )
        await inventory.read(SERVER, ("services",), "server/admin/services", token=SecretStr(SERVER_TOKEN))
        return [request.extensions["timeout"] for request in seen]

    timeouts = asyncio.run(run())
    assert timeouts[:2] == [{"connect": 60.0, "read": 60.0, "write": 60.0, "pool": 60.0}] * 2
    assert timeouts[2] == {"connect": 3.0, "read": 3.0, "write": 3.0, "pool": 3.0}
