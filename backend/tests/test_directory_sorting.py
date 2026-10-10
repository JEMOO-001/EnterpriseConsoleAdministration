"""Native directory ordering is carried across pages, never applied to one local page."""

import asyncio

import httpx
import pytest

from app.clients.directory import DirectoryClient
from app.clients.sharing import SharingClient
from tests.test_directory import (
    G1,
    G2,
    G3,
    PORTAL,
    browser,
    group,
    ok,
    page,
    scenario,
    sign_in,
    user,
)
from tests.test_directory import (
    portal as portal,
)


@pytest.mark.parametrize(
    "route,native,field",
    [("/api/users", "community/users", "username"), ("/api/groups", "community/groups", "title")],
)
def test_default_ordering_and_existing_literal_filters_are_preserved(portal, route, native, field):
    async def run(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get(route, params={"q": " water ", "start": 21, "num": 5})
            assert response.status_code == 200 and response.json()["start"] == 21
            [sent] = portal.reads()
            assert portal.path(sent) == native and sent.method == "GET"
            assert dict(sent.url.params) == {
                "f": "json",
                "q": '"water"',
                "start": "21",
                "num": "5",
                "sortField": field,
                "sortOrder": "asc",
            }
            assert sent.headers["X-Esri-Authorization"] == "Bearer synthetic-token-alice"

    scenario(run)


@pytest.mark.parametrize(
    "route,native,field",
    [
        ("/api/users", "community/users", "username"),
        ("/api/users", "community/users", "fullname"),
        ("/api/users", "community/users", "created"),
        ("/api/groups", "community/groups", "title"),
        ("/api/groups", "community/groups", "owner"),
        ("/api/groups", "community/groups", "created"),
        ("/api/groups", "community/groups", "modified"),
    ],
)
@pytest.mark.parametrize("order", ["asc", "desc"])
def test_allowed_sort_is_native_and_identical_across_result_pages(portal, route, native, field, order):
    users = [
        user("zoe", fullName="Ada", created=20),
        user("amy", fullName="Zoe", created=30),
        user("max", fullName="Maya", created=10),
    ]
    groups = [
        group(G1, title="Zeta", owner="ada", created=20, modified=300),
        group(G2, title="Alpha", owner="zoe", created=30, modified=100),
        group(G3, title="Middle", owner="maya", created=10, modified=200),
    ]
    rows = users if route == "/api/users" else groups
    native_field = "fullName" if field == "fullname" else field
    identity = "username" if route == "/api/users" else "id"
    expected = [
        row[identity] for row in sorted(rows, key=lambda row: row[native_field], reverse=order == "desc")
    ]

    def native_page(request):
        params = request.url.params
        assert params["sortField"] == field and params["sortOrder"] == order
        # The synthetic Portal orders the complete set before applying its native pagination.
        ordered = sorted(rows, key=lambda row: row[native_field], reverse=params["sortOrder"] == "desc")
        start, size = int(params["start"]), int(params["num"])
        selected = ordered[start - 1 : start - 1 + size]
        next_start = start + len(selected) if start - 1 + len(selected) < len(rows) else -1
        return ok(page("results", selected, total=len(rows), next_start=next_start, start=start))

    portal.overrides[native] = native_page

    async def run(app):
        async with browser(app) as client:
            await sign_in(client)
            first = await client.get(route, params={"sort": field, "order": order, "num": 2})
            assert first.status_code == 200, first.text
            second = await client.get(
                route,
                params={"sort": field, "order": order, "num": 2, "start": first.json()["next_start"]},
            )
            assert second.status_code == 200, second.text
            key = "users" if route == "/api/users" else "groups"
            assert [row[identity] for row in first.json()[key] + second.json()[key]] == expected
            assert first.json()["next_start"] == 3 and second.json()["next_start"] == -1
            assert first.json()["total"] == second.json()["total"] == len(rows)
            assert len(portal.reads()) == 2
            for sent, start in zip(portal.reads(), ("1", "3"), strict=True):
                assert portal.path(sent) == native and sent.method == "GET"
                assert dict(sent.url.params) == {
                    "f": "json",
                    "q": "*",
                    "start": start,
                    "num": "2",
                    "sortField": field,
                    "sortOrder": order,
                }

    scenario(run)


@pytest.mark.parametrize("route,field", [("/api/users", "created"), ("/api/groups", "modified")])
def test_explicit_sort_preserves_search_phrase_and_paging(portal, route, field):
    async def run(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get(
                route,
                params={"q": ' a" OR access:public ', "start": 41, "num": 7, "sort": field, "order": "desc"},
            )
            assert response.status_code == 200 and response.json()["start"] == 41
            [sent] = portal.reads()
            assert sent.url.params["q"] == '"a\\" OR access:public"'
            assert (sent.url.params["start"], sent.url.params["num"]) == ("41", "7")
            assert (sent.url.params["sortField"], sent.url.params["sortOrder"]) == (field, "desc")

    scenario(run)


@pytest.mark.parametrize("route,valid_sort", [("/api/users", "username"), ("/api/groups", "title")])
def test_invalid_and_repeated_sort_options_are_refused_without_native_contact_or_input_echo(
    portal, route, valid_sort
):
    private = "PRIVATE_DIRECTORY_SORT_SELECTOR_SENTINEL"
    invalid = [
        [("sort", private)],
        [("sort", "")],
        [("sort", "modified" if route == "/api/users" else "fullname")],
        [("sort", valid_sort.upper())],
        [("order", private)],
        [("order", "")],
        [("order", "ASC")],
        [("sort", valid_sort), ("sort", valid_sort)],
        [("sort", private), ("sort", valid_sort)],
        [("order", "asc"), ("order", "desc")],
        [("order", "asc"), ("order", "asc")],
    ]

    async def run(app):
        async with browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            for params in invalid:
                response = await client.get(route, params=params)
                assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT", (
                    response.text
                )
                assert private not in response.text
            assert len(portal.calls) == before

    scenario(run)


def test_anonymous_invalid_sort_is_still_refused_before_validation_and_native_access(portal):
    async def run(app):
        async with browser(app) as client:
            for route in ("/api/users", "/api/groups"):
                response = await client.get(route, params={"sort": "invalid", "order": "invalid"})
                assert response.status_code == 403 and response.json()["code"] == "SIGN_IN_REQUIRED"
                assert portal.calls == []

    scenario(run)


@pytest.mark.parametrize(
    "method,sort,order",
    [
        ("search_users", "modified", "asc"),
        ("search_groups", "fullname", "asc"),
        ("search_users", "username", "ASC"),
        ("search_groups", "title", "unknown"),
    ],
)
def test_direct_directory_client_cannot_bypass_sort_allowlists(method, sort, order):
    contacts = []

    def forbidden(request):
        contacts.append(request)
        raise AssertionError("Invalid direct sort options must never contact Portal.")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden)) as http:
            client = DirectoryClient(SharingClient(http, PORTAL))
            with pytest.raises(ValueError, match="supported directory sort"):
                await getattr(client, method)("*", 1, 20, sort, order)
            assert contacts == []

    asyncio.run(run())
