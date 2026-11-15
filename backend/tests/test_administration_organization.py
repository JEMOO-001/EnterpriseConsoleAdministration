"""Organization summary and identity-provider listing through the real route.

Synthetic Portal only: one portals/self read per Console request, allowlisted
fields, Unknown preserved where Portal reports nothing usable.
"""

import asyncio

import httpx
import pytest

from tests.operations_support import browser, console, route_outbound, sign_in

ORG = {
    "id": "fixture-org",
    "name": "Synthetic fixture organization",
    "description": "Synthetic organization for administration checks.",
    "access": "org",
    "idp": {"name": "Synthetic SAML IdP", "idpType": "SAML"},
}


def ok(body) -> httpx.Response:
    return httpx.Response(200, json=body)


@pytest.fixture
def portal(monkeypatch):
    from tests.operations_support import FakePortal

    fake = FakePortal()
    fake.overrides["sharing/rest/portals/self"] = lambda request: ok(ORG)
    route_outbound(monkeypatch, fake)
    return fake


def test_organization_requires_sign_in_and_reads_no_portal(portal):
    async def run():
        async with console() as app, browser(app) as client:
            response = await client.get("/api/organization")
            assert (response.status_code, response.json()["code"]) == (403, "SIGN_IN_REQUIRED")
            assert (await client.get("/api/organization/identity-providers")).status_code == 403
        assert portal.reads() == []

    asyncio.run(run())


def test_organization_summary_reports_allowlisted_fields_from_one_read(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/organization")
            assert response.status_code == 200
            body = response.json()
            assert body["org_id"] == "fixture-org"
            assert body["name"] == "Synthetic fixture organization"
            assert body["description"] == "Synthetic organization for administration checks."
            assert body["access"] == "org"
            assert body["identity_provider"] == {"name": "Synthetic SAML IdP", "type": "SAML"}
            assert body["scope"] == "Signed-in Portal user alice"
            assert "synthetic-token" not in response.text
        assert portal.reads() == ["sharing/rest/portals/self"]
        request = portal.calls[-1]
        assert request.method == "GET" and request.content == b""

    asyncio.run(run())


def test_identity_providers_lists_the_single_reported_provider(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/organization/identity-providers")
            assert response.status_code == 200
            body = response.json()
            assert body["providers"] == [{"name": "Synthetic SAML IdP", "type": "SAML"}]
            assert body["scope"] == "Signed-in Portal user alice"

    asyncio.run(run())


def test_missing_identity_provider_is_unknown_not_absent(portal):
    portal.overrides["sharing/rest/portals/self"] = lambda request: ok(
        {"id": "fixture-org", "name": "Synthetic fixture organization"}
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            summary = (await client.get("/api/organization")).json()
            assert summary["org_id"] == "fixture-org"
            assert summary["description"] is None and summary["access"] == "unknown"
            assert summary["identity_provider"] is None
            assert any("did not report an identity provider" in note for note in summary["notes"])
            providers = (await client.get("/api/organization/identity-providers")).json()
            assert providers["providers"] == []

    asyncio.run(run())


def test_malformed_identity_provider_is_withheld_not_invented(portal):
    portal.overrides["sharing/rest/portals/self"] = lambda request: ok(
        {**ORG, "idp": {"name": 42, "idpType": ["SAML"]}}
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            summary = (await client.get("/api/organization")).json()
            assert summary["identity_provider"] is None
            assert any("unsupported form" in note or "without a usable" in note for note in summary["notes"])
            assert (await client.get("/api/organization/identity-providers")).json()["providers"] == []

    asyncio.run(run())
