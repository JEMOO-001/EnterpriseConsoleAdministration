"""Visible item sharing through real application sessions; outbound Portal HTTP is synthetic."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.access.evidence import item_sharing_groups
from app.clients.sharing import SharingError
from app.content.models import PortalItem
from app.content.sharing import ItemSharingService
from app.operations.trace_store import TraceRepository
from tests.operations_support import (
    ITEM,
    FakePortal,
    browser,
    console,
    ok,
    route_outbound,
    sign_in,
    sign_out,
    table,
)

GROUPS = f"sharing/rest/content/items/{ITEM}/groups"
META = f"sharing/rest/content/items/{ITEM}"
META_STEP = "sharing/rest/content/items/{itemId}"
GROUPS_STEP = "sharing/rest/content/items/{itemId}/groups"
G1, G2 = "1" * 32, "2" * 32
# Short enough for tests, long enough that synthetic metadata and step writes finish first.
DEADLINE = 0.5
TWO_TRACKED = (
    "Console operation completed with 2 tracked request steps; "
    "step counts do not establish dispatch or completion."
)


@pytest.fixture
def portal(monkeypatch):
    fake = FakePortal()
    fake.overrides[GROUPS] = lambda request: ok(
        {
            "admin": [{"id": G1, "title": "Zulu", "description": "private-description"}],
            "member": [{"id": G2, "title": "Alpha", "userMembership": {"username": "private-member"}}],
            "other": [{"id": G1, "title": "duplicate"}],
            "private": "private-body",
        }
    )
    route_outbound(monkeypatch, fake)
    return fake


async def read(client, suffix=""):
    return await client.get(f"/api/content/{ITEM}/sharing{suffix}")


def recorded(storage: Path) -> list[tuple]:
    """Every durable trace in start order: operation, status, class and its ordered steps."""
    return [
        (
            operation,
            status,
            error_class,
            table(
                storage,
                "SELECT number, status, endpoint, http_status, arcgis_code, error_class "
                f"FROM trace_steps WHERE trace_id = '{trace_id}' ORDER BY number",
            ),
        )
        for trace_id, operation, status, error_class in table(
            storage, "SELECT id, operation, status, error_class FROM traces ORDER BY started_at"
        )
    ]


def test_visible_groups_are_sorted_bounded_projection_not_membership_or_access_proof(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            response = await read(client)
            return response, portal.calls[before:]

    response, calls = asyncio.run(run())
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["item_id"] == ITEM and body["sharing"] == "public"
    assert body["groups"] == [{"id": G2, "title": "Alpha"}, {"id": G1, "title": "Zulu"}]
    assert body["group_evidence"] == "observed" and not body["groups_truncated"]
    assert body["sharing_complete"] is False and body["effective_access_tested"] is False
    assert "signed-in" in " ".join(body["limitations"])
    assert {FakePortal.path(request) for request in calls} == {META, GROUPS}
    assert len(calls) == 2 and all(request.method == "GET" for request in calls)
    assert all(
        secret not in response.text for secret in ("private-description", "private-member", "private-body")
    )
    assert recorded(isolated_operation_storage) == [
        (
            "content.sharing",
            "succeeded",
            None,
            [(1, "ok", META_STEP, 200, None, None), (2, "ok", GROUPS_STEP, 200, None, None)],
        )
    ]
    assert table(isolated_operation_storage, "SELECT summary FROM traces") == [(TWO_TRACKED,)]


@pytest.mark.parametrize(
    "groups, expected",
    [
        ({"admin": [], "member": [], "other": []}, "observed"),
        ({}, "unavailable"),
        ({"admin": [], "member": [], "other": [{"id": "bad", "title": "x"}]}, "unavailable"),
        ({"error": {"code": 403, "message": "private-native-message"}}, "unavailable"),
    ],
)
def test_empty_and_unavailable_group_evidence_never_claim_complete_sharing(portal, groups, expected):
    portal.overrides[GROUPS] = lambda request: ok(groups)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return await read(client)

    response = asyncio.run(run())
    body = response.json()
    assert response.status_code == 200 and body["groups"] == []
    assert body["group_evidence"] == expected and not body["sharing_complete"]
    assert not body["effective_access_tested"] and "private-native-message" not in response.text


@pytest.mark.parametrize(
    "title, observed",
    [
        # Unicode scalar values, not UTF-16 units: 1024 astral characters are 2048 JS units.
        ("\U0001f310" * 1024, True),
        ("\U0001f310" * 1025, False),
        # Python str.strip() keeps U+FEFF and U+200B, although JavaScript trim() removes U+FEFF.
        ("\U0000feff", True),
        ("\U0000200b", True),
        # Python whitespace that JavaScript trim() keeps is still blank.
        ("\x1c", False),
        ("\x85", False),
        (
            "\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f \x85\xa0"
            "\U00001680\U00002000\U0000200a\U00002028\U00002029\U0000202f\U0000205f\U00003000",
            False,
        ),
        ("", False),
    ],
)
def test_group_titles_use_unicode_scalar_length_and_python_blank_rule(portal, title, observed):
    portal.overrides[GROUPS] = lambda request: ok(
        {"admin": [{"id": G1, "title": title}], "member": [], "other": []}
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return await read(client)

    body = asyncio.run(run()).json()
    if observed:
        assert body["group_evidence"] == "observed" and body["groups"] == [{"id": G1, "title": title}]
    else:
        assert body["group_evidence"] == "unavailable" and body["groups"] == []


def native_groups(title: str) -> bytes:
    """Portal-style ASCII JSON: a lone surrogate travels as an escape no UTF-8 response can encode."""
    return json.dumps({"admin": [{"id": G1, "title": title}], "member": [], "other": []}).encode("ascii")


@pytest.mark.parametrize(
    "title, observed",
    [
        (chr(0xD800), False),
        (chr(0xDFFF), False),
        (f"A{chr(0xDC00)}B", False),
        (chr(0xDF10) + chr(0xD83C), False),
        # A valid escaped pair is one scalar value after parsing.
        ("\U0001f310" * 1024, True),
    ],
    ids=["high", "low", "embedded", "reversed-pair", "valid-pairs"],
)
def test_ascii_escaped_lone_surrogate_titles_are_parsed_then_refused(portal, title, observed):
    raw = native_groups(title)
    assert b"\x5cud" in raw
    portal.overrides[GROUPS] = lambda request: httpx.Response(
        200, content=raw, headers={"Content-Type": "application/json"}
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return await read(client)

    response = asyncio.run(run())
    assert response.status_code == 200
    body = response.json()
    if observed:
        assert body["group_evidence"] == "observed" and body["groups"] == [{"id": G1, "title": title}]
    else:
        assert body["group_evidence"] == "unavailable" and body["groups"] == []


def test_shared_group_parser_refuses_lone_surrogates_and_keeps_valid_pairs():
    # Access investigations use the same parser and treat this refusal as unavailable evidence.
    valid = "\U0001f310" * 1024
    assert item_sharing_groups(json.loads(native_groups(valid))) == ({G1: valid}, False)
    with pytest.raises(SharingError) as refused:
        item_sharing_groups(json.loads(native_groups(f"A{chr(0xDC00)}B")))
    assert refused.value.code == "INVALID_RESPONSE"


def test_truncated_visible_groups_are_explicitly_limited_to_one_hundred(portal):
    portal.overrides[GROUPS] = lambda request: ok(
        {
            "admin": [{"id": f"{index:032x}", "title": f"Group {index}"} for index in range(101)],
            "member": [],
            "other": [],
        }
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return (await read(client)).json()

    body = asyncio.run(run())
    assert body["groups_truncated"] and len(body["groups"]) == 100
    assert not body["sharing_complete"]


def test_hidden_targets_and_invalid_or_unsigned_requests_return_no_group_evidence(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            before = len(portal.calls)
            anonymous = await read(client)
            assert len(portal.calls) == before
            await sign_in(client)
            before = len(portal.calls)
            extra = await read(client, "?username=bob")
            assert len(portal.calls) == before
            del portal.items[ITEM]
            hidden = await read(client)
            return anonymous, extra, hidden

    anonymous, extra, hidden = asyncio.run(run())
    assert (anonymous.status_code, anonymous.json()["code"]) == (403, "SIGN_IN_REQUIRED")
    assert "x-console-trace-id" not in anonymous.headers
    assert extra.status_code == 422
    assert hidden.status_code == 404 and "groups" not in hidden.json()
    assert portal.sent(GROUPS) == []
    # The anonymous refusal records nothing; extra input is refused before any Portal step.
    assert recorded(isolated_operation_storage) == [
        ("content.sharing", "failed", "VALIDATION", []),
        (
            "content.sharing",
            "failed",
            "NOT_VISIBLE",
            [(1, "failed", META_STEP, 200, 400, "PORTAL_API_ERROR")],
        ),
    ]


@pytest.mark.parametrize(
    "rejection, http_status, arcgis_code",
    [
        (lambda request: httpx.Response(401, json={"error": {"code": 401}}), 401, None),
        (lambda request: ok({"error": {"code": 498, "message": "private-native-message"}}), 200, 498),
    ],
)
def test_rejected_session_on_the_group_read_withholds_the_whole_response(
    portal, isolated_operation_storage, rejection, http_status, arcgis_code
):
    portal.overrides[GROUPS] = rejection

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return await read(client)

    response = asyncio.run(run())
    # A rejected credential is never downgraded to unavailable group evidence.
    assert (response.status_code, response.json()["code"]) == (401, "SESSION_EXPIRED")
    assert "group_evidence" not in response.text and "private-native-message" not in response.text
    assert recorded(isolated_operation_storage) == [
        (
            "content.sharing",
            "failed",
            "SESSION_ENDED",
            [
                (1, "ok", META_STEP, 200, None, None),
                (2, "failed", GROUPS_STEP, http_status, arcgis_code, "AUTH_TOKEN"),
            ],
        )
    ]


def test_metadata_deadline_is_a_timeout_and_sends_no_group_request(
    portal, monkeypatch, isolated_operation_storage
):
    async def never(request):
        await asyncio.Event().wait()

    portal.overrides[META] = never
    monkeypatch.setattr(ItemSharingService, "READ_SECONDS", DEADLINE)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return await read(client)

    response = asyncio.run(run())
    assert (response.status_code, response.json()["code"]) == (504, "ITEM_SHARING_TIMEOUT")
    assert portal.sent(GROUPS) == []
    # The service's own budget is a timeout, not a network failure.
    assert recorded(isolated_operation_storage) == [
        ("content.sharing", "failed", "TIMEOUT", [(1, "cancelled", META_STEP, None, None, "CANCELLED")])
    ]


def test_deadline_during_the_group_step_record_sends_no_group_request(
    portal, monkeypatch, isolated_operation_storage
):
    original = TraceRepository.add_steps
    calls = 0

    async def slow_group_step(repository, *args, **kwargs):
        nonlocal calls
        result = await original(repository, *args, **kwargs)
        calls += 1
        if calls == 2:
            # The shielded step write drains past the deadline before cancellation is delivered.
            await asyncio.sleep(DEADLINE * 3)
        return result

    monkeypatch.setattr(TraceRepository, "add_steps", slow_group_step)
    monkeypatch.setattr(ItemSharingService, "READ_SECONDS", DEADLINE)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            response = await read(client)
            sent = portal.calls[before:]
            detail = await client.get(f"/api/traces/{response.headers['x-console-trace-id']}")
            return response, sent, detail.json()

    response, sent, detail = asyncio.run(run())
    assert response.status_code == 200 and response.json()["group_evidence"] == "unavailable"
    # Exactly one native exchange: the metadata GET. The group step is recorded intent only.
    assert [(request.method, FakePortal.path(request)) for request in sent] == [("GET", META)]
    assert portal.sent(GROUPS) == []
    assert recorded(isolated_operation_storage) == [
        (
            "content.sharing",
            "succeeded",
            None,
            [
                (1, "ok", META_STEP, 200, None, None),
                (2, "interrupted", GROUPS_STEP, None, None, "INTERRUPTED"),
            ],
        )
    ]
    # A succeeded Console operation with partial evidence never claims two completed reads; the
    # stored step statuses above carry the only outcome evidence.
    assert detail["trace"]["summary"] == TWO_TRACKED
    assert any("does not establish that the request was sent" in note for note in detail["notes"])


def test_unrelated_timeout_error_is_not_reported_as_the_observation_deadline():
    class Content:
        scope = "Signed-in Portal user alice"

        async def item(self, item_id):
            return PortalItem(
                id=item_id,
                title="Item",
                item_type="Web Map",
                owner="owner1",
                sharing="private",
                portal_item_url=f"https://example.test/portal/home/item.html?id={item_id}",
            )

    class Groups:
        async def item_groups(self, item_id):
            raise TimeoutError("not the service deadline")

        def confirm_session(self):
            raise AssertionError("an unrelated failure must not produce a report")

    with pytest.raises(TimeoutError, match="not the service deadline"):
        asyncio.run(ItemSharingService(Content(), Groups()).read(ITEM))


def test_timeout_keeps_groups_unknown_but_revocation_withholds_the_whole_response(
    portal, monkeypatch, isolated_operation_storage
):
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(request):
        entered.set()
        await release.wait()
        return ok({"admin": [{"id": G1, "title": "private-group"}], "member": [], "other": []})

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            portal.overrides[GROUPS] = held
            monkeypatch.setattr(ItemSharingService, "READ_SECONDS", DEADLINE)
            timed = await read(client)
            monkeypatch.setattr(ItemSharingService, "READ_SECONDS", 15)
            entered.clear()
            pending = asyncio.create_task(read(client))
            await entered.wait()
            await sign_out(client)
            release.set()
            return timed, await pending

    timed, ended = asyncio.run(run())
    assert timed.status_code == 200 and timed.json()["group_evidence"] == "unavailable"
    assert timed.json()["groups"] == []
    assert ended.status_code == 401 and "private-group" not in ended.text
    [deadline, revoked] = recorded(isolated_operation_storage)
    assert deadline == (
        "content.sharing",
        "succeeded",
        None,
        [(1, "ok", META_STEP, 200, None, None), (2, "cancelled", GROUPS_STEP, None, None, "CANCELLED")],
    )
    assert table(isolated_operation_storage, "SELECT summary FROM traces WHERE status = 'succeeded'") == [
        (
            f"{TWO_TRACKED} Observed: 1 failed (CANCELLED); "
            "results that depend on them are partial or unknown.",
        )
    ]
    # The late answer is recorded durably as a failed trace, and its result is withheld.
    assert revoked[:3] == ("content.sharing", "failed", "SESSION_ENDED")
