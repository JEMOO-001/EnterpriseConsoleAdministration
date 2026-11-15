"""Content opening uses native search syntax and the current caller's visibility."""

import asyncio

import httpx
import pytest

from tests import ui_fixture
from tests.test_auth import Clock, FakePortal, browser, console, item, mutation, sign_in

BROWSE = "created:[0 TO 4102444800000]"
A, B, C, D, E, F = (value * 32 for value in "abcdef")


class BrowsePortal(FakePortal):
    """Fixed search replies; bare wildcard deliberately reproduces an empty opening page."""

    def __init__(self, wall):
        super().__init__(wall)
        self.items = [
            {**item(A), "title": "Water", "created": 0, "modified": 60},
            {**item(B), "title": "Roads", "created": 4102444800000, "modified": 50},
            {
                **item(C, owner="alice", sharing="org"),
                "title": "Water",
                "type": "Feature Service",
                "created": 1,
                "modified": 40,
            },
            {**item(D, owner="alice", sharing="private"), "title": "Water", "created": 2, "modified": 30},
            {**item(E, owner="bob", sharing="private"), "title": "Other", "created": 3, "modified": 20},
            {**item(F), "title": "Water", "created": 4102444800001, "modified": 10},
        ]

    async def __call__(self, request):
        if not request.url.path.endswith("/search"):
            return await super().__call__(request)
        self.calls.append(request)
        caller = self.user(request)
        rows = [
            row
            for row in self.items
            if row["access"] == "public"
            or (caller != "anonymous" and row["access"] == "org")
            or row["owner"] == caller
        ]
        query = request.url.params["q"]
        if query == BROWSE:
            rows = [row for row in rows if 0 <= row["created"] <= 4102444800000]
        elif query == 'owner:"alice"':
            rows = [row for row in rows if row["owner"] == "alice"]
        elif query == 'type:"Web Map"':
            rows = [row for row in rows if row["type"] == "Web Map"]
        elif query == 'access:"public"':
            rows = [row for row in rows if row["access"] == "public"]
        elif query == 'owner:"alice" AND type:"Web Map" AND access:"private"':
            rows = [
                row
                for row in rows
                if row["owner"] == "alice" and row["type"] == "Web Map" and row["access"] == "private"
            ]
        elif query == '(title:"Water") AND type:"Web Map"':
            rows = [row for row in rows if row["title"] == "Water" and row["type"] == "Web Map"]
        else:
            # In particular, old '*' and '* AND ...' requests return no results.
            rows = []
        start, num = int(request.url.params["start"]), int(request.url.params["num"])
        rows.sort(key=lambda row: row["modified"], reverse=True)
        return httpx.Response(
            200,
            json={
                "results": rows[start - 1 : start - 1 + num],
                "total": len(rows),
                "nextStart": start + num if start - 1 + num < len(rows) else -1,
            },
        )


def scenario(test):
    clock = Clock()
    portal = BrowsePortal(clock.time)

    async def run():
        async with console(portal, clock) as app:
            await test(app, portal)

    asyncio.run(run())


@pytest.mark.parametrize("signed_in", [False, True])
def test_opening_content_without_filters_returns_visible_items(signed_in):
    async def test(app, portal):
        async with browser(app) as client:
            if signed_in:
                assert (await sign_in(client)).status_code == 200
            response = await client.get("/api/content")
        assert response.status_code == 200
        body = response.json()
        expected = [A, B, C, D] if signed_in else [A, B]
        assert [row["id"] for row in body["items"]] == expected
        assert (body["total"], body["start"], body["next_start"]) == (len(expected), 1, -1)
        assert body["scope"] == (
            "Signed-in Portal user alice" if signed_in else "Anonymous Portal visibility"
        )
        assert response.headers["cache-control"] == "no-store"
        [request] = portal.sent("/search")
        assert request.method == "GET"
        assert request.url.host == "example.test" and request.url.path == "/portal/sharing/rest/search"
        assert dict(request.url.params) == {
            "f": "json",
            "q": BROWSE,
            "start": "1",
            "num": "20",
            "sortField": "modified",
            "sortOrder": "desc",
        }
        assert bool(request.headers.get("X-Esri-Authorization")) is signed_in
        assert "synthetic-token" not in response.text + str(request.url)

    scenario(test)


@pytest.mark.parametrize("signed_in", [False, True])
def test_browse_pagination_keeps_query_and_native_visibility(signed_in):
    async def test(app, portal):
        async with browser(app) as client:
            if signed_in:
                assert (await sign_in(client)).status_code == 200
            ids, starts = [], []
            start = 1
            while start != -1:
                response = await client.get("/api/content", params={"start": start, "num": 1})
                assert response.status_code == 200
                page = response.json()
                starts.append(page["start"])
                ids.extend(row["id"] for row in page["items"])
                start = page["next_start"]
        assert ids == ([A, B, C, D] if signed_in else [A, B])
        assert starts == list(range(1, len(ids) + 1))
        requests = portal.sent("/search")
        assert [request.url.params["q"] for request in requests] == [BROWSE] * len(ids)
        assert [request.url.params["start"] for request in requests] == [str(start) for start in starts]
        assert all(request.url.params["num"] == "1" for request in requests)

    scenario(test)


@pytest.mark.parametrize(
    "params,anonymous,signed_in,query",
    [
        ({"owner": "alice"}, [], [C, D], 'owner:"alice"'),
        ({"item_type": "Web Map"}, [A, B, F], [A, B, D, F], 'type:"Web Map"'),
        ({"sharing": "public"}, [A, B, F], [A, B, F], 'access:"public"'),
        (
            {"owner": "alice", "item_type": "Web Map", "sharing": "private"},
            [],
            [D],
            'owner:"alice" AND type:"Web Map" AND access:"private"',
        ),
        (
            {"q": '  title:"Water"  ', "item_type": "Web Map"},
            [A, F],
            [A, D, F],
            '(title:"Water") AND type:"Web Map"',
        ),
    ],
)
def test_filter_only_and_advanced_search_preserve_clauses_and_visibility(params, anonymous, signed_in, query):
    async def test(app, portal):
        async with browser(app) as client:
            public = await client.get("/api/content", params=params)
            assert (await sign_in(client)).status_code == 200
            private = await client.get("/api/content", params=params)
        for response, expected in ((public, anonymous), (private, signed_in)):
            assert response.status_code == 200
            assert [row["id"] for row in response.json()["items"]] == expected
            assert response.json()["total"] == len(expected)
        assert [request.url.params["q"] for request in portal.sent("/search")] == [query, query]

    scenario(test)


def test_default_browse_uses_new_account_and_returns_to_anonymous_after_logout():
    async def test(app, portal):
        async with browser(app) as client:
            assert (await sign_in(client, "alice")).status_code == 200
            alice = (await client.get("/api/content")).json()
            assert (await sign_in(client, "bob")).status_code == 200
            bob = (await client.get("/api/content")).json()
            csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
            assert (await client.post("/api/auth/logout", headers=mutation(csrf))).status_code == 200
            public = (await client.get("/api/content")).json()
        assert [row["id"] for row in alice["items"]] == [A, B, C, D]
        assert [row["id"] for row in bob["items"]] == [A, B, C, E]
        assert [row["id"] for row in public["items"]] == [A, B]
        assert [portal.user(request) for request in portal.sent("/search")] == ["alice", "bob", "anonymous"]

    scenario(test)


@pytest.mark.parametrize("caller,total", [("anonymous", 4), ("fixture-reader", 6), ("fixture-owner", 8)])
def test_synthetic_browse_has_exact_native_expression_and_keeps_visibility(caller, total):
    headers = {} if caller == "anonymous" else {"X-Esri-Authorization": f"Bearer synthetic-{caller}"}
    url = f"{ui_fixture.PORTAL}/sharing/rest/search"
    for query, expected in (("*", 0), (BROWSE, total)):
        request = httpx.Request("GET", url, headers=headers, params={"q": query, "start": 1, "num": 20})
        response = ui_fixture.handler(request)
        assert response.json()["total"] == expected
        assert len(response.json()["results"]) == expected


def test_item_picker_searches_by_title_and_type_and_returns_selection_fields():
    """Selection-first: the sharing form picks an item from this list, never by typing its ID.

    Each row must carry everything the picker shows — name, type, owner and
    sharing state — with the ID underneath.
    """

    async def test(app, portal):
        async with browser(app) as client:
            assert (await sign_in(client)).status_code == 200
            response = await client.get("/api/content", params={"q": 'title:"Water"', "item_type": "Web Map"})
        assert response.status_code == 200
        body = response.json()
        assert [row["id"] for row in body["items"]] == [A, D, F]
        for row in body["items"]:
            assert row["title"] == "Water" and row["item_type"] == "Web Map"
            assert row["owner"] and row["sharing"] in ("public", "org", "private")
        assert (body["total"], body["next_start"]) == (3, -1)

    scenario(test)
