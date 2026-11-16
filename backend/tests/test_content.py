import asyncio
import json

import httpx
import pytest
from pydantic import SecretStr

from app.access.service import AccessService
from app.clients.sharing import SharingClient, SharingError, safe_url
from app.content import extractor as extractor_module
from app.content.extractor import ReferenceExtractor
from app.content.service import ContentService
from app.core.config import Settings
from app.dependencies.service import DependencyService
from app.main import create_app

A, B, C = "a" * 32, "b" * 32, "c" * 32
PORTAL = "https://example.test/portal"


def item(item_id=A, sharing="public", item_type="Web Map", owner="owner"):
    return {
        "id": item_id,
        "title": f"Item {item_id[0]}",
        "type": item_type,
        "owner": owner,
        "access": sharing,
        "modified": 1234,
        "tags": ["planning"],
    }


def services(http, token=None):
    client = SharingClient(http, PORTAL, token)
    content = ContentService(client, ReferenceExtractor(PORTAL))
    dependencies = DependencyService(content)
    return client, content, dependencies, AccessService(dependencies)


@pytest.mark.parametrize(
    "body", [{"error": {"code": 499, "message": "private-detail"}}, [], "html", {"error": "private-detail"}]
)
def test_reader_rejects_arcgis_errors_and_unexpected_shapes(body):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body))
        ) as http:
            reader, *_ = services(http)
            with pytest.raises(SharingError) as error:
                await reader.item(A)
            assert "private-detail" not in error.value.message

    asyncio.run(run())


@pytest.mark.parametrize("status", [302, 401, 403, 404, 503])
def test_reader_rejects_unexpected_http_responses(status):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(status))
        ) as http:
            with pytest.raises(SharingError):
                await services(http)[0].item(A)

    asyncio.run(run())


def test_token_uses_header_and_response_data_is_allowlisted():
    async def run():
        def handler(request):
            assert request.headers["X-Esri-Authorization"] == "Bearer synthetic-token"
            assert "synthetic-token" not in str(request.url)
            return httpx.Response(
                200,
                json={
                    **item(),
                    "password": "not-for-browser",
                    "description": "<script>not-for-browser</script>",
                    "url": "https://services.test/FeatureServer?token=not-for-browser",
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            _, content, *_ = services(http, SecretStr("synthetic-token"))
            detail = await content.detail(A)
            assert detail.scope == "Configured Portal identity"
            assert "not-for-browser" not in detail.model_dump_json()
            assert detail.item.url == "https://services.test/FeatureServer"

    asyncio.run(run())


@pytest.mark.parametrize(
    "modified, expected",
    [
        (0, 0),
        (2**53 - 1, 2**53 - 1),
        (2**53, None),
        (10**100, None),
        (-1, None),
        (True, None),
        (1.5, None),
        ("1234", None),
        (None, None),
    ],
)
def test_item_modification_time_preserves_only_exact_browser_integers(modified, expected):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={**item(), "modified": modified})
            )
        ) as http:
            current = await services(http)[1].item(A)
            assert current.id == A and current.title == "Item a"
            assert current.modified_ms == expected

    asyncio.run(run())


@pytest.mark.parametrize(
    "created, expected",
    [
        (0, 0),
        (2**53 - 1, 2**53 - 1),
        (2**53, None),
        (-1, None),
        (True, None),
        (1.5, None),
        ("1234", None),
        (None, None),
    ],
)
def test_item_creation_time_preserves_only_exact_browser_integers(created, expected):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={**item(), "created": created})
            )
        ) as http:
            current = await services(http)[1].item(A)
            assert current.created_ms == expected

    asyncio.run(run())


def test_detail_resolves_the_owner_folder_title():
    async def run():
        calls = []

        def handler(request):
            calls.append(str(request.url))
            if "/content/users/" in str(request.url):
                return httpx.Response(
                    200,
                    json={"folders": [{"id": "fld1", "title": "Lakes"}, {"id": "fld2", "title": "Ports"}]},
                )
            return httpx.Response(200, json={**item(), "ownerFolder": "fld1"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            detail = await services(http)[1].detail(A)
            assert detail.item.folder == "Lakes"
            assert any("/content/users/owner" in url for url in calls)

    asyncio.run(run())


@pytest.mark.parametrize(
    "item_body, folders_body, status",
    [
        ({**item(), "ownerFolder": "missing"}, {"folders": [{"id": "fld1", "title": "Lakes"}]}, 200),
        ({**item(), "ownerFolder": "fld1"}, {"folders": []}, 200),
        ({**item(), "ownerFolder": "fld1"}, {"unexpected": True}, 200),
        ({**item(), "ownerFolder": "fld1"}, None, 404),
    ],
)
def test_detail_folder_stays_unknown_when_it_cannot_be_resolved(item_body, folders_body, status):
    async def run():
        calls = []

        def handler(request):
            calls.append(str(request.url))
            if "/content/users/" in str(request.url):
                return httpx.Response(status, json=folders_body or {})
            return httpx.Response(200, json=item_body)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            detail = await services(http)[1].detail(A)
            assert detail.item.folder is None
            assert any("/content/users/owner" in url for url in calls)

    asyncio.run(run())


def test_detail_folder_is_empty_for_the_root_folder():
    """Root-folder items report "" (no folder), never None: None is reserved
    for a folder lookup that failed, so the page can tell the two apart."""

    async def run():
        calls = []

        def handler(request):
            calls.append(str(request.url))
            return httpx.Response(200, json={**item(), "ownerFolder": ""})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            detail = await services(http)[1].detail(A)
            assert detail.item.folder == ""
            assert not any("/content/users/" in url for url in calls)

    asyncio.run(run())


@pytest.mark.parametrize("key", ["url", "serviceUrl", "layerUrl", "SERVICEURL"])
def test_closed_address_keys_are_extracted_with_existing_safety_and_sensitive_subtree_rules(key):
    address = "https://service.test/S/FeatureServer/0"
    extraction = ReferenceExtractor(PORTAL).inspect(
        {
            key: address,
            "credentials": {"serviceUrl": "https://sensitive.test/S/MapServer"},
            "customEndpoint": "https://custom.test/S/MapServer",
        }
    )
    assert [(entry.kind, entry.target, entry.path) for entry in extraction.references] == [
        ("url", address, f"$.{key}")
    ]
    assert extraction.limited is False

    rejected = ReferenceExtractor(PORTAL).inspect(
        {
            key: "https://synthetic-user:synthetic-secret@service.test/S/FeatureServer",
            "independent": {"url": address},
        }
    )
    assert rejected.limited is True
    assert [(entry.target, entry.path) for entry in rejected.references] == [(address, "$.independent.url")]
    assert "synthetic-secret" not in str(rejected.notes)


def test_nonservice_assets_keep_item_id_evidence_separate_from_url_comparison():
    extraction = ReferenceExtractor(PORTAL).inspect(
        {"url": "https://assets.test/logo.png", "known": {"itemId": B}}
    )
    assert extraction.limited is False and extraction.notes == []
    assert extraction.url_comparison_limited is True
    assert [(entry.kind, entry.target) for entry in extraction.references] == [("item", B)]


def test_reader_enforces_size_limit(monkeypatch):
    monkeypatch.setattr(SharingClient, "MAX_RESPONSE_BYTES", 10)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text="x" * 50))
        ) as http:
            with pytest.raises(SharingError) as error:
                await services(http)[0].item(A)
            assert error.value.code == "RESPONSE_LIMIT"

    asyncio.run(run())


def test_reader_timeout_and_connection_are_safe():
    async def run():
        for exception, code in ((httpx.ReadTimeout, "TIMEOUT"), (httpx.ConnectError, "CONNECTION")):

            def handler(request, exception=exception):
                raise exception("sensitive-connection-detail", request=request)

            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
                with pytest.raises(SharingError) as error:
                    await services(http)[0].item(A)
                assert error.value.code == code
                assert "sensitive" not in str(error.value)

    asyncio.run(run())


def test_search_preserves_pagination_and_quotes_filters():
    async def run():
        def handler(request):
            assert request.url.params["start"] == "21"
            assert 'owner:"a\\"b"' in request.url.params["q"]
            assert 'type:"Web Map"' in request.url.params["q"]
            return httpx.Response(200, json={"results": [item()], "total": 30, "nextStart": -1})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            result = await services(http)[1].search("water", 21, 20, 'a"b', "Web Map", "public")
            assert result.start == 21
            assert result.total == 30
            assert result.next_start == -1
            assert result.scope == "Anonymous Portal visibility"

    asyncio.run(run())


@pytest.mark.parametrize(
    "body",
    [
        {"results": [], "total": True, "nextStart": -1},
        {"results": [None], "total": 1, "nextStart": -1},
        {"results": [], "total": -1, "nextStart": -1},
        {"results": [], "total": 30, "nextStart": 0},
        {"results": [item()], "total": 30, "nextStart": 1},
    ],
)
def test_malformed_search_is_not_an_empty_success(body):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body))
        ) as http:
            with pytest.raises(SharingError):
                await services(http)[1].search("", 1, 20, "", "", "")

    asyncio.run(run())


def test_mixed_app_reference_formats_and_sensitive_fields():
    references, notes = ReferenceExtractor(PORTAL).extract(
        {
            "map": {"itemId": A},
            "dataSources": {"source": {"itemId": B}},
            "portalItem": {"id": C},
            "operationalLayers": [
                {
                    "itemId": B,
                    "url": "https://services.test/arcgis/rest/services/Water/FeatureServer/0?token=sensitive",
                }
            ],
            "credentials": {"itemId": A},
            "thumbnail": {"url": "https://images.test/a.png"},
        }
    )
    assert {reference.target for reference in references if reference.kind == "item"} == {A, B, C}
    assert any(reference.path == "$.portalItem.id" for reference in references)
    assert not any("credentials" in reference.path for reference in references)
    assert not any(
        "sensitive" in reference.target or "images.test" in reference.target for reference in references
    )
    assert notes == []


def test_external_portal_scope_is_inherited_and_not_followed():
    refs, notes = ReferenceExtractor(PORTAL).extract(
        {"portalUrl": "https://other.test/portal", "dataSources": {"nested": {"itemId": A}}}
    )
    assert len(refs) == 1
    assert refs[0].kind == "url"
    assert "other.test" in refs[0].target
    assert notes


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "https://user:pass@example.test/a", "https://[", None]
)
def test_unsafe_item_links_are_rejected(url):
    assert safe_url(url) is None


def test_graph_handles_cycles_duplicates_missing_items_and_external_services():
    async def run():
        calls = []

        def handler(request):
            calls.append(str(request.url))
            assert request.url.host == "example.test"
            path = request.url.path
            if path.endswith(f"/{C}"):
                return httpx.Response(200, json={"error": {"code": 400}})
            if path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"one": {"itemId": B}, "two": {"itemId": B}})
            if path.endswith(f"/{B}/data"):
                return httpx.Response(
                    200,
                    json={
                        "webmap": A,
                        "missing": {"itemId": C},
                        "operationalLayers": [{"url": "https://external.test/FeatureServer?token=sensitive"}],
                    },
                )
            return httpx.Response(200, json=item(B if path.endswith(B) else A))

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            graph = await services(http)[2].inspect(A)
            assert len(graph.nodes) == 4
            assert sum(edge.source == A and edge.target == B for edge in graph.edges) == 2
            assert any(edge.source == B and edge.target == A for edge in graph.edges)
            assert next(node for node in graph.nodes if node.key == C).state == "unavailable"
            assert next(node for node in graph.nodes if node.kind == "url").state == "unverified"
            assert len(calls) == 5
            assert "sensitive" not in graph.model_dump_json()
            assert DependencyService.paths(graph)[C] == [A, B, C]

    asyncio.run(run())


def test_graph_depth_and_node_limits_are_explicit(monkeypatch):
    async def run():
        def handler(request):
            if request.url.path.endswith("/data"):
                return httpx.Response(200, json={"layers": [{"itemId": B}, {"itemId": C}]})
            return httpx.Response(200, json=item(request.url.path.rsplit("/", 1)[-1]))

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            dependency = services(http)[2]
            monkeypatch.setattr(dependency, "MAX_NODES", 2)
            report = await dependency.inspect(A, 1)
            assert len(report.nodes) == 2
            assert report.truncated is True
            assert report.warnings

    asyncio.run(run())


def test_graph_time_budget_preserves_unverified_state(monkeypatch):
    async def run():
        async def handler(request):
            await asyncio.Event().wait()

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            dependency = services(http)[2]
            monkeypatch.setattr(dependency, "INSPECTION_SECONDS", 0.001)
            report = await dependency.inspect(A)
            assert report.truncated is True
            assert report.nodes[0].state == "unverified"
            assert report.warnings

    asyncio.run(run())


def test_graph_edge_limit_does_not_create_disconnected_nodes(monkeypatch):
    async def run():
        def handler(request):
            if request.url.path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"layers": [{"itemId": B}, {"itemId": C}]})
            if request.url.path.endswith("/data"):
                return httpx.Response(200, json={})
            return httpx.Response(200, json=item(request.url.path.rsplit("/", 1)[-1]))

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            dependency = services(http)[2]
            monkeypatch.setattr(dependency, "MAX_EDGES", 1)
            report = await dependency.inspect(A)
            assert report.truncated is True
            assert len(report.edges) == 1
            reachable = {report.root_id} | {edge.target for edge in report.edges}
            assert {node.key for node in report.nodes} == reachable
            assert report.warnings

    asyncio.run(run())


@pytest.mark.parametrize(
    "username,verdict,child_finding",
    [
        (None, "blocked_by_sharing", "sharing_blocks"),
        ("visitor", "incomplete", "unknown"),
        ("owner", "sharing_consistent", "sharing_allows"),
    ],
)
def test_access_distinguishes_public_blockers_from_named_user_prerequisites(username, verdict, child_finding):
    async def run():
        def handler(request):
            path = request.url.path
            if path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"webmap": B})
            if path.endswith("/data"):
                return httpx.Response(200, json={})
            return httpx.Response(200, json=item(B, "private") if path.endswith(B) else item())

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            report = await services(http, SecretStr("synthetic-token"))[3].investigate(A, username)
            assert report.verdict == verdict
            assert report.steps[1].finding == child_finding
            assert report.steps[1].path == ["Item a", "Item b"]
            assert report.effective_access_tested is False

    asyncio.run(run())


def test_api_routes_validate_ids_and_keep_reads_only():
    async def run():
        app = create_app(Settings(_env_file=None))
        calls = []

        def handler(request):
            calls.append(request)
            if request.url.path.endswith("/search"):
                return httpx.Response(200, json={"results": [], "total": 0, "nextStart": -1})
            return httpx.Response(200, json={} if request.url.path.endswith("/data") else item())

        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.MockTransport(handler)) as external,
        ):
            _, content, dependency, access = services(external)
            app.state.content_service, app.state.dependency_service, app.state.access_service = (
                content,
                dependency,
                access,
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
            ) as browser:
                assert (await browser.get("/api/content")).json()["total"] == 0
                assert (await browser.get(f"/api/content/{A}")).json()["item"]["id"] == A
                assert (await browser.get(f"/api/dependencies/{A}")).status_code == 200
                assert (await browser.get(f"/api/access/{A}?username=visitor")).json()[
                    "effective_access_tested"
                ] is False
                count = len(calls)
                assert (await browser.get("/api/content/not-an-id")).status_code == 422
                assert (await browser.get(f"/api/dependencies/{A}?depth=4")).status_code == 422
                assert (await browser.get("/api/content?num=1000")).status_code == 422
                assert (await browser.post(f"/api/content/{A}")).status_code == 405
                assert len(calls) == count
                response = await browser.get("/api/content", params={"q": "ok"})
                assert response.headers["cache-control"] == "no-store"

    asyncio.run(run())


@pytest.mark.parametrize(
    "malformed",
    [
        {f"invalid-{chr(0xD800)}": {"itemId": C}},
        {"itemId": f"invalid-{chr(0xDC00)}"},
        {"url": f"https://uncontacted.test/{chr(0xD800)}/FeatureServer"},
        {"external": {"portalUrl": f"https://uncontacted.test/{chr(0xDC00)}", "itemId": C}},
    ],
    ids=["reference-path", "item-identifier", "service-url", "portal-base"],
)
def test_malformed_reference_text_is_limited_without_losing_other_observed_references(malformed):
    extraction = ReferenceExtractor(PORTAL).inspect({"operationalLayers": [{"itemId": B}], **malformed})
    assert extraction.limited is True
    assert [(reference.kind, reference.target) for reference in extraction.references] == [("item", B)]
    assert any("malformed" in note.lower() for note in extraction.notes)
    assert "invalid-" not in " ".join(extraction.notes)
    for reference in extraction.references:
        reference.model_dump_json().encode("utf-8")
    for note in extraction.notes:
        note.encode("utf-8")


def test_valid_unicode_reference_paths_and_sensitive_exclusions_remain_complete():
    key = "\U0001f310"
    extraction = ReferenceExtractor(PORTAL).inspect(
        {key: {"itemId": B}, "credentials": {f"invalid-{chr(0xD800)}": {"itemId": C}}}
    )
    assert extraction.limited is False and extraction.notes == []
    assert [(reference.target, reference.path) for reference in extraction.references] == [
        (B, f"$.{key}.itemId")
    ]
    extraction.references[0].model_dump_json().encode("utf-8")


@pytest.mark.parametrize(
    "declared, kinds, limited, notes",
    [
        # Too long for a safe base: every item stays unfollowed with one fixed note.
        (
            "https://other.test/" + "p" * 1_900_000,
            set(),
            True,
            ["A reference has an invalid Portal address and was not followed."],
        ),
        # The configured Portal with trailing slashes: local items until the reference cap.
        (PORTAL + "/" * 1_900_000, {"item"}, True, ["Configuration extraction reached its size limit."]),
    ],
    ids=["unusable-base", "local-base"],
)
def test_inherited_portal_text_is_inspected_once_not_per_descendant(
    monkeypatch, declared, kinds, limited, notes
):
    children = [{} for _ in range(8_000)] + [{"itemId": A} for _ in range(1_000)]
    body = {"portalUrl": declared, "children": children}
    size = len(json.dumps(body))
    assert size < SharingClient.MAX_RESPONSE_BYTES
    # Linear in the body, with room for harmless extra calls; per-descendant rescans exceed it at once.
    bound = 3 * size + 100_000
    inspected = 0

    def counted(check):
        def wrapped(value):
            nonlocal inspected
            inspected += len(value) if isinstance(value, str) else 0
            if inspected > bound:
                raise AssertionError(f"extractor inspected over {bound} characters")
            return check(value)

        return wrapped

    # Real validation still runs; only the characters handed to it are counted.
    monkeypatch.setattr(extractor_module, "scalar_text", counted(extractor_module.scalar_text))
    monkeypatch.setattr(extractor_module, "safe_url", counted(extractor_module.safe_url))
    extraction = ReferenceExtractor(PORTAL).inspect(body)
    assert {reference.kind for reference in extraction.references} == kinds
    assert len(extraction.references) == (200 if kinds else 0)
    assert extraction.limited is limited and extraction.notes == notes


@pytest.mark.parametrize(
    "unusable",
    [
        {"external": {"portalUrl": None, "itemId": C}},
        {
            "external": {
                "portalUrl": "https://synthetic-user:synthetic-secret@uncontacted.test/portal",
                "itemId": C,
            }
        },
        {"external": {"portalUrl": "https://uncontacted.test/" + "p" * 4096, "itemId": C}},
        {"url": "https://synthetic-user:synthetic-secret@uncontacted.test/S/FeatureServer"},
        {"url": "/relative/S/FeatureServer"},
        {"url": "https://uncontacted.test/" + "p" * 4096 + "/FeatureServer"},
        {"url": 0},
        {"url": False},
        {"url": []},
        {"url": {}},
    ],
    ids=[
        "null-portal",
        "credential-portal",
        "overlong-portal",
        "credential-url",
        "relative-url",
        "overlong-url",
        "numeric-url",
        "boolean-url",
        "list-url",
        "object-url",
    ],
)
def test_unusable_reference_addresses_are_limited_and_keep_independent_references(unusable):
    extraction = ReferenceExtractor(PORTAL).inspect({"known": {"itemId": B}, **unusable})
    assert extraction.limited is True
    assert [(reference.kind, reference.target) for reference in extraction.references] == [("item", B)]
    assert extraction.notes
    assert "synthetic-secret" not in " ".join(extraction.notes)
    assert "uncontacted.test" not in " ".join(extraction.notes)


def test_empty_urls_nonservice_assets_and_sensitive_subtrees_do_not_create_unknown_references():
    extraction = ReferenceExtractor(PORTAL).inspect(
        {
            "known": {"itemId": B},
            "url": "",
            "empty": {"url": None},
            "thumbnail": {"url": "https://images.test/asset.png"},
            "credentials": {
                "url": "https://synthetic-user:synthetic-secret@uncontacted.test/S/FeatureServer"
            },
        }
    )
    assert extraction.limited is False and extraction.notes == []
    assert [(reference.kind, reference.target) for reference in extraction.references] == [("item", B)]


# Documented web-map picture marker/fill symbols carry a relative image-resource name in `url`
# (for example esriPMS "471E7E31" and esriPFS "866880A0"); it is not a service or item reference.
# https://developers.arcgis.com/web-map-specification/objects/esriPMS_symbol/
# https://developers.arcgis.com/web-map-specification/objects/esriPFS_symbol/
@pytest.mark.parametrize(
    "symbol",
    [
        {"type": "esriPMS", "url": "471E7E31", "contentType": "image/png", "width": 15},
        {"type": "esriPFS", "url": "866880A0", "contentType": "image/png", "outline": {}},
        {"type": "esriPMS", "url": "marker-icon_2.png"},
    ],
    ids=["marker-resource-id", "fill-resource-id", "marker-image-filename"],
)
def test_picture_symbol_image_resources_are_not_unknown_references(symbol):
    extraction = ReferenceExtractor(PORTAL).inspect(
        {"layers": [{"itemId": B, "drawingInfo": {"renderer": {"symbol": symbol}}}]}
    )
    assert extraction.limited is False and extraction.notes == []
    assert [(reference.kind, reference.target) for reference in extraction.references] == [("item", B)]


def test_picture_symbol_subtrees_are_still_inspected_for_independent_references():
    service = "https://services.test/server/rest/services/S/FeatureServer"
    extraction = ReferenceExtractor(PORTAL).inspect(
        {
            "known": {"itemId": B},
            "symbol": {
                "type": "esriPMS",
                "url": "471E7E31",
                "nested": {"itemId": C, "layer": {"url": service}},
            },
        }
    )
    assert extraction.limited is False and extraction.notes == []
    assert sorted((reference.kind, reference.target) for reference in extraction.references) == [
        ("item", B),
        ("item", C),
        ("url", service),
    ]


@pytest.mark.parametrize(
    "symbol",
    [
        # A structured url under a picture symbol is the wrong native type: limited, yet the
        # recognized item inside it is still observed.
        {"type": "esriPMS", "url": {"itemId": C}},
        {"type": "esriPFS", "url": [{"itemId": C}]},
        # Only a simple relative resource name is exempt; service or item links are not.
        {"type": "esriPMS", "url": "../rest/services/S/FeatureServer"},
        {"type": "esriPMS", "url": "home/item.html?id=" + C},
        {"type": "esriPFS", "url": "https://synthetic-user:synthetic-secret@uncontacted.test/fill.png"},
        {"type": "esriPMS", "url": "{icon}.png"},
        {"type": "esriPMS", "url": "p" * 4096 + ".png"},
        # Other or inexact symbol types never exempt a bare name.
        {"type": "esriSMS", "url": "471E7E31"},
        {"type": "ESRIPMS", "url": "471E7E31"},
        {"url": "471E7E31"},
    ],
    ids=[
        "object-url",
        "list-url",
        "relative-service",
        "relative-item-link",
        "credential-absolute",
        "template",
        "overlong-name",
        "simple-marker-type",
        "inexact-type",
        "no-symbol-type",
    ],
)
def test_other_picture_symbol_addresses_remain_limited_with_independent_references(symbol):
    extraction = ReferenceExtractor(PORTAL).inspect({"known": {"itemId": B}, "symbol": symbol})
    assert extraction.limited is True
    found = [(reference.kind, reference.target) for reference in extraction.references]
    assert ("item", B) in found
    if isinstance(symbol["url"], (dict, list)):
        assert ("item", C) in found
    assert extraction.notes
    joined = " ".join(extraction.notes)
    assert "synthetic-secret" not in joined and "uncontacted.test" not in joined and C not in joined


def test_unavailable_configuration_does_not_claim_sharing_completeness():
    async def run():
        def handler(request):
            return (
                httpx.Response(200, text="binary")
                if request.url.path.endswith("/data")
                else httpx.Response(200, json=item())
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            report = await services(http)[3].investigate(A)
            assert report.verdict == "incomplete"
            assert report.steps[0].finding == "sharing_allows"

    asyncio.run(run())
