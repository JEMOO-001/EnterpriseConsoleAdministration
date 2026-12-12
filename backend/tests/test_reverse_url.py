"""URL checks through real routes/session/traces and isolated migrated storage; HTTP peers are synthetic."""

import asyncio
import json

import httpx
import pytest

from app.dependencies.reverse_url import ReverseUrlLookup
from app.dependencies.reverse_url_models import target_url_key, url_reference_key
from tests.operations_support import (
    browser,
    console,
    csrf,
    mutation,
    ok,
    persisted_text,
    post,
    route_outbound,
    sign_in,
    sign_out,
)
from tests.test_reverse_references_api import (
    LAYER,
    MAPS,
    OWN_BUDGET,
    IndexPortal,
    batch,
    bound,
    owned_failed_trace,
    start,
    status,
)

ADDRESS = "https://service.test/server/rest/services/S/FeatureServer/0"
PATH = "/api/references/url-lookup"


@pytest.fixture
def portal(monkeypatch):
    fake = IndexPortal()
    route_outbound(monkeypatch, fake)
    return fake


async def indexed(client):
    return (await batch(client, await start(client))).json()["run"]


async def check(client, run, **values):
    return await post(client, PATH, {**bound(run), "url": ADDRESS, **values})


@pytest.mark.parametrize(
    "address",
    [
        "https://user:password@service.test/S/FeatureServer",
        "https://service.test/S/FeatureServer?token=secret",
        "https://service.test/S/FeatureServer#fragment",
        "https://service.test:99999/S/FeatureServer",
        "/S/FeatureServer",
        "file:///S/FeatureServer",
        "https://service.test/S/FeatureServer/name",
        "https://service.test/S/FeatureServer/0\n",
        "https://service.test/S/FeatureServer\ud800",
    ],
)
def test_invalid_addresses_are_not_comparison_keys(address):
    assert url_reference_key(address) is None


@pytest.mark.parametrize(
    "address",
    [
        "https://service.test/S/FeatureServer?",  # A bare query delimiter is refused, not dropped.
        "https://service.test/S/FeatureServer#",
        "https://service.test:/S/FeatureServer",  # Empty port.
        "https://[::1]:/S/FeatureServer",
        "https://service.test:0/S/FeatureServer",
        "https://service.test\\S\\FeatureServer",
        "https://service.test/S\\FeatureServer",
        "https:///service.test/S/FeatureServer",  # Repaired empty authority.
        "https:/service.test/S/FeatureServer",
        "https:service.test/S/FeatureServer",
        "https://@service.test/S/FeatureServer",
    ],
)
def test_selected_addresses_must_already_have_canonical_raw_structure(address):
    assert target_url_key(address) is None


def test_valid_selected_addresses_keep_their_exact_distinctions():
    valid = [
        ADDRESS,
        "HTTPS://SERVICE.TEST:443/server/rest/services/S/FeatureServer/0",
        "https://service.test:8443/server/rest/services/S/FeatureServer/0",
        "http://service.test/server/rest/services/S/FeatureServer/0",
        ADDRESS + "/",
        ADDRESS.replace("/S/", "/%53/"),
        "https://[::1]:6443/arcgis/rest/services/S/MapServer",
    ]
    keys = [target_url_key(address) for address in valid]
    assert all(
        key is not None and key == url_reference_key(address)
        for key, address in zip(keys, valid, strict=True)
    )
    # Explicit default port equals the implicit one; non-default port, scheme, slash and encoding differ.
    assert keys[0] == keys[1] and len({keys[0], *keys[2:6]}) == 5


def test_malformed_selected_addresses_are_refused_without_native_reads_or_persistence(
    portal, isolated_operation_storage
):
    malformed = [
        ADDRESS + "?",
        ADDRESS + "#",
        ADDRESS.replace("service.test/", "service.test:/"),
        ADDRESS.replace("/S/", "\\S\\"),
        ADDRESS.replace("https://", "https:///"),
    ]

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            before = len(portal.calls)
            answers = [await check(client, saved, url=address) for address in malformed]
            return saved, answers, len(portal.calls) - before, (await status(client))["run"]

    saved, answers, reads, current = asyncio.run(run())
    assert [answer.status_code for answer in answers] == [422] * len(malformed)
    assert all(answer.json()["code"] == "INVALID_INPUT" for answer in answers)
    assert all("service.test" not in answer.text for answer in answers)
    assert reads == 0 and current == saved
    persisted = persisted_text(isolated_operation_storage)
    assert "service.test" not in persisted


def test_comparison_normalizes_authority_only():
    assert url_reference_key(ADDRESS) == url_reference_key(
        "HTTPS://SERVICE.TEST:443/server/rest/services/S/FeatureServer/0"
    )
    key = url_reference_key(ADDRESS)
    for different in [
        ADDRESS + "/",
        ADDRESS.replace("/S/", "/s/"),
        ADDRESS.replace("/S/", "/%53/"),
        ADDRESS.removesuffix("/0"),
        ADDRESS.replace("https:", "http:"),
    ]:
        assert url_reference_key(different) != key


def test_fresh_configuration_page_is_private_read_only_and_target_is_never_contacted(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            # Newly added URL text is found even though metadata modification time did not change.
            portal.configs[MAPS[0]] = {"operationalLayers": [{"url": ADDRESS + "?token=synthetic-secret"}]}
            portal.configs[MAPS[1]] = {"url": ADDRESS.upper().replace("/SERVER/", "/server/")}
            portal.configs[MAPS[2]] = {"url": ADDRESS.removesuffix("/0")}
            del portal.items[MAPS[3]]
            records = app.state.auth_service._store._records
            record = next(value for value in records.values() if value.state == "authenticated")
            seen = record.last_seen
            before = len(portal.calls)
            response = await check(client, saved)
            calls = portal.calls[before:]
            after = record.last_seen
            unchanged = (await status(client))["run"]
            traces = (await client.get("/api/traces?operation=references.url_lookup")).json()["traces"]
            detail = (await client.get(f"/api/traces/{traces[0]['id']}")).json()
            return saved, response, calls, unchanged, seen, after, detail

    saved, response, calls, unchanged, seen, after, detail = asyncio.run(run())
    assert response.status_code == 200, response.text
    report = response.json()
    assert [entry["source"]["id"] for entry in report["matches"]] == [MAPS[0]]
    assert report["matches"][0]["paths"] == ["$.operationalLayers[0].url"]
    assert report["target_url"] == ADDRESS and report["index"] == saved == unchanged
    assert report["withheld"] is True and report["partial"] is False
    assert report["next_start"] is None and seen == after
    assert len(calls) <= 8 and all(request.method == "GET" for request in calls)
    assert all(
        request.url.host == "example.test" and "/content/items/" in request.url.path for request in calls
    )
    assert all("search" not in request.url.path for request in calls)
    assert detail["trace"]["status"] == "succeeded" and len(detail["steps"]) == len(calls)
    persisted = persisted_text(isolated_operation_storage)
    assert ADDRESS not in persisted and "synthetic-secret" not in persisted
    assert "$.operationalLayers" not in persisted


@pytest.mark.parametrize("count", [3, 4, 10])
def test_current_reference_paths_report_when_more_observed_paths_are_omitted(
    count, portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.configs[MAPS[0]] = {
                "operationalLayers": [{"url": ADDRESS, "itemId": LAYER} for _ in range(count)]
            }
            before = len(portal.calls)
            url_report = await check(client, saved)
            url_calls = portal.calls[before:]
            item_report = await client.get(f"/api/references/{LAYER}?start=0")
            return saved, url_report, item_report, url_calls, (await status(client))["run"]

    saved, url_response, item_response, calls, current = asyncio.run(run())
    assert url_response.status_code == item_response.status_code == 200
    for response in (url_response, item_response):
        match = next(entry for entry in response.json()["matches"] if entry["source"]["id"] == MAPS[0])
        assert len(match["paths"]) == len(set(match["paths"])) == 3
        assert match.get("paths_truncated", False) is (count > 3)
        assert match["state"] == "confirmed_now"
    assert current == saved
    assert len(calls) == 8
    assert all(request.method == "GET" and request.url.host == "example.test" for request in calls)
    assert ADDRESS not in persisted_text(isolated_operation_storage)


def test_url_check_keeps_a_positive_match_when_modified_time_is_not_representable(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.configs[MAPS[0]] = {"url": ADDRESS}
            portal.items[MAPS[0]]["modified"] = 2**53
            response = await check(client, saved)
            return saved, response, (await status(client))["run"]

    saved, response, current = asyncio.run(run())
    assert response.status_code == 200
    match = response.json()["matches"][0]
    assert match["source"]["id"] == MAPS[0] and match["source"]["modified_ms"] is None
    assert match["paths"] == ["$.url"] and match["state"] == "confirmed_now"
    assert current == saved


def test_url_check_compares_current_metadata_and_closed_address_keys_without_more_reads(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.items[MAPS[0]]["url"] = ADDRESS + "?token=synthetic-metadata-secret"
            portal.configs[MAPS[0]] = None
            portal.configs[MAPS[1]] = {"serviceUrl": ADDRESS}
            portal.configs[MAPS[2]] = {"layerUrl": ADDRESS}
            portal.configs[MAPS[3]] = {}
            before = len(portal.calls)
            response = await check(client, saved)
            return saved, response, portal.calls[before:], (await status(client))["run"]

    saved, response, calls, current = asyncio.run(run())
    assert response.status_code == 200
    matches = response.json()["matches"]
    assert [(entry["source"]["id"], entry["paths"]) for entry in matches] == [
        (MAPS[0], ["item.url"]),
        (MAPS[1], ["$.serviceUrl"]),
        (MAPS[2], ["$.layerUrl"]),
    ]
    assert all(entry["state"] == "confirmed_now" and entry["source"]["url"] is None for entry in matches)
    assert response.json()["withheld"] is True and response.json()["partial"] is False
    assert len(calls) == 8 and current == saved
    assert all(request.method == "GET" and request.url.host == "example.test" for request in calls)
    assert "synthetic-metadata-secret" not in response.text
    persisted = persisted_text(isolated_operation_storage)
    assert ADDRESS not in persisted and "synthetic-metadata-secret" not in persisted


@pytest.mark.parametrize("uncompared", [ADDRESS + "/query", "https://other.test/application"])
def test_noncomparison_address_keeps_positive_paths_and_marks_url_evidence_incomplete(uncompared, portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.configs[MAPS[0]] = {"first": {"url": ADDRESS}, "other": {"url": uncompared}}
            response = await check(client, saved)
            return saved, response, (await status(client))["run"]

    saved, response, current = asyncio.run(run())
    assert response.status_code == 200
    assert response.json()["matches"][0]["paths"] == ["$.first.url"]
    assert response.json()["withheld"] is True
    assert response.json()["partial"] is False and current == saved


@pytest.mark.parametrize(
    "metadata_url",
    [
        "https://synthetic-user:synthetic-secret@service.test/S/FeatureServer",
        "https://other.test/application",
        True,
    ],
)
def test_unusable_or_noncomparison_metadata_url_is_unknown_not_a_clean_negative(metadata_url, portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.items[MAPS[0]]["url"] = metadata_url
            portal.configs[MAPS[0]] = {}
            response = await check(client, saved)
            return saved, response, (await status(client))["run"]

    saved, response, current = asyncio.run(run())
    assert response.status_code == 200
    assert response.json()["matches"] == []
    assert response.json()["withheld"] is True and current == saved
    assert "synthetic-secret" not in response.text


def test_pages_are_explicit_stable_and_bounded_to_twenty_gets(portal):
    identifiers = [f"{value:032x}" for value in range(1, 13)]
    for offset, identifier in enumerate(identifiers):
        portal.add(identifier, 10 + offset, {"url": ADDRESS})

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            before = len(portal.calls)
            first = await check(client, saved)
            first_calls = len(portal.calls) - before
            before = len(portal.calls)
            second = await check(client, saved, start=10)
            return first, first_calls, second, len(portal.calls) - before

    first, first_calls, second, second_calls = asyncio.run(run())
    assert first.status_code == second.status_code == 200
    assert first_calls == 20 and second_calls == 4
    assert [match["source"]["id"] for match in first.json()["matches"]] == identifiers[:10]
    assert first.json()["next_start"] == 10
    assert [match["source"]["id"] for match in second.json()["matches"]] == identifiers[10:]
    assert second.json()["next_start"] is None


def test_input_csrf_owner_and_revision_refusals_send_no_native_request(portal):
    async def run():
        async with (
            console() as app,
            browser(app) as client,
            browser(app) as foreign,
            browser(app) as anonymous,
        ):
            await sign_in(client)
            await sign_in(foreign, "Alice")
            saved = await indexed(client)
            before = len(portal.calls)
            refused = [
                await client.post(PATH, json={**bound(saved), "url": ADDRESS}, headers=mutation(None)),
                await client.post(
                    PATH,
                    json={**bound(saved), "url": ADDRESS},
                    headers=mutation(await csrf(client), "https://foreign.test"),
                ),
                await check(foreign, saved),
                await check(anonymous, saved),
                await check(client, saved, revision=saved["revision"] + 1),
                await check(client, saved, start=1),
                await check(client, saved, start=True),
                await check(client, saved, url=ADDRESS + "?token=secret"),
                await check(client, saved, actor="forged"),
                await post(client, PATH + "?url=secret", {**bound(saved), "url": ADDRESS}),
            ]
            return refused, before, len(portal.calls)

    refused, before, after = asyncio.run(run())
    assert [response.status_code for response in refused] == [
        403,
        403,
        409,
        403,
        409,
        422,
        422,
        422,
        422,
        422,
    ]
    assert before == after


@pytest.mark.parametrize("interruption", ["delete", "sign_out", "native_rejection"])
def test_late_index_or_authority_change_withholds_entire_response(portal, interruption):
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(request):
        entered.set()
        await release.wait()
        if interruption == "native_rejection":
            return ok({"error": {"code": 498}})
        return portal.default(request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.overrides[f"sharing/rest/content/items/{MAPS[0]}/data"] = held
            pending = asyncio.create_task(check(client, saved))
            await asyncio.wait_for(entered.wait(), 3)
            if interruption == "delete":
                assert (
                    await post(client, "/api/references/index/delete", {**bound(saved), "confirm": True})
                ).status_code == 200
            elif interruption == "sign_out":
                await sign_out(client)
            release.set()
            return await pending

    response = asyncio.run(run())
    assert response.status_code == (409 if interruption == "delete" else 401)
    assert "matches" not in response.json()


def test_partial_deadline_keeps_positive_observations_but_never_claims_full_page(portal, monkeypatch):
    monkeypatch.setattr(ReverseUrlLookup, "LOOKUP_SECONDS", 0.1)
    portal.configs[MAPS[0]] = {"url": ADDRESS}
    stalled = asyncio.Event()

    async def slow(request):
        await stalled.wait()
        return portal.default(request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.overrides[f"sharing/rest/content/items/{MAPS[3]}/data"] = slow
            response = await check(client, saved)
            return response, saved, (await status(client))["run"]

    response, saved, after = asyncio.run(run())
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["partial"] and report["withheld"] and saved == after
    assert [match["source"]["id"] for match in report["matches"]] == [MAPS[0]]


def test_limited_positive_configuration_and_unreadable_or_unsupported_sources_remain_honest(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.items[MAPS[0]]["title"] = "😀" * 1024
            portal.items[MAPS[1]]["type"] = "Feature Service"
            portal.overrides[f"sharing/rest/content/items/{MAPS[0]}/data"] = lambda request: httpx.Response(
                200,
                content=json.dumps({"url": ADDRESS, "\ud800": {"url": ADDRESS}}, ensure_ascii=True),
                headers={"Content-Type": "application/json"},
            )
            portal.overrides[f"sharing/rest/content/items/{MAPS[2]}/data"] = lambda request: ok(
                {"error": {"code": 500}}
            )
            return await check(client, saved)

    response = asyncio.run(run())
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["withheld"] is True and report["partial"] is False
    assert len(report["matches"]) == 1
    assert report["matches"][0]["source"]["title"] == "😀" * 1024
    assert report["matches"][0]["paths"] == ["$.url"]
    assert "\\ud800" not in response.text


def test_waiting_for_shared_admission_ends_without_a_native_request(
    portal, monkeypatch, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            # Shorten only the URL check's own budget, after the index was built normally.
            monkeypatch.setattr(ReverseUrlLookup, "LOOKUP_SECONDS", 0.02)
            gate = app.state.connections._traversal_gate
            async with gate, gate:
                before = len(portal.calls)
                response = await check(client, saved)
                after = len(portal.calls)
            return response, before, after, saved, (await status(client))["run"]

    response, before, after, saved, current = asyncio.run(run())
    assert response.status_code == 504
    # The persisted operation class names the URL check's own budget, not a network failure, and
    # admission expired before any native request: the trace has no step at all.
    error_class, steps = owned_failed_trace(isolated_operation_storage, "references.url_lookup")
    assert error_class == "TIMEOUT" and steps == []
    # Intentional wire change: the own-budget refusal now has its own closed reason code.
    assert response.json()["code"] == OWN_BUDGET
    assert before == after and saved == current


def test_unrelated_timeout_is_not_published_as_a_partial_budget_result(portal):
    async def unrelated(request):
        raise TimeoutError("synthetic unrelated source failure")

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = await indexed(client)
            portal.overrides[f"sharing/rest/content/items/{MAPS[0]}/data"] = unrelated
            with pytest.raises(TimeoutError, match="synthetic unrelated"):
                await check(client, saved)
            assert (await status(client))["run"] == saved

    asyncio.run(run())
