"""Real SessionStore/ASGI/migrated SQLite with synthetic Portal GETs; no native change."""

import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from sqlalchemy import Insert, func, select

from app.auth.limiter import PreviewRateLimiter
from app.content.sharing_action_models import SharingActionOriginal
from app.content.sharing_action_store import GroupSharingActionStore
from app.content.sharing_permissions import ConfiguredGroupSharingGrant
from app.content.sharing_previews import GroupSharingPreviewFactory
from app.main import create_app
from app.operations.catalog import Operation
from app.operations.records import Actor
from app.storage.schema import group_sharing_actions as actions
from app.storage.schema import group_sharing_item_fences as fences
from app.storage.schema import group_sharing_previews as previews
from tests.operations_support import (
    COOKIE,
    ITEM,
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    csrf,
    mutation,
    ok,
    post,
    route_outbound,
    settings,
    sign_in,
    sign_out,
)
from tests.test_group_sharing_store import AfterWrite

GROUP = "b" * 32
PREFIX = "/api/group-sharing"
BODY = {"item_id": ITEM, "group_id": GROUP, "username": "alice"}
SECRET = "synthetic-native-description-no-export"
URL = "https://uncontacted.example.test/private/FeatureServer/0"


class SharingPeer(FakePortal):
    def __init__(self):
        super().__init__()
        # Portal state after a share apply: the item is group-shared.
        self.shared = False
        self.items[ITEM] = dict(
            id=ITEM,
            owner="alice",
            title="Private map",
            type="Web Map",
            modified=100,
            typeKeywords=["Web Map"],
            access="private",
            itemControl="admin",
            protected=False,
            description=SECRET,
        )
        self.group = dict(
            id=GROUP,
            orgId="org_example",
            title="Planning",
            owner="bob",
            modified=100,
            access="org",
            userMembership={"username": "alice", "memberType": "member"},
            isViewOnly=False,
            isReadOnly=False,
            leavingDisallowed=False,
            capabilities=[],
            membershipAccess="org",
            description=SECRET,
        )

    def default(self, request):
        path = self.path(request)
        if path == "sharing/rest/community/self":
            caller = request.headers.get("X-Esri-Authorization", "").removeprefix("Bearer synthetic-token-")
            return ok(
                dict(
                    username=caller,
                    fullName="Synthetic",
                    role="org_publisher",
                    disabled=False,
                    orgId="org_example",
                    privileges=["portal:user:shareToGroup"],
                )
            )
        if path == "sharing/rest/portals/self":
            return ok({"id": "org_example"})
        if path == f"sharing/rest/content/users/alice/items/{ITEM}":
            access = "shared" if self.shared else "private"
            groups = [GROUP] if self.shared else []
            return ok(
                {
                    "item": dict(self.items[ITEM], access=access),
                    "sharing": {"access": access, "groups": groups},
                }
            )
        if path == f"sharing/rest/content/items/{ITEM}":
            return ok(dict(self.items[ITEM], access="shared" if self.shared else "private"))
        if path == f"sharing/rest/community/groups/{GROUP}":
            return ok(self.group)
        if path == f"sharing/rest/content/items/{ITEM}/data":
            return ok({"operationalLayers": [{"url": URL}], "ignoredDescription": SECRET})
        return super().default(request)


def grants(*operations):
    return [
        ConfiguredGroupSharingGrant(
            portal_url=PORTAL, username="alice", item_id=ITEM, group_id=GROUP, operation=operation
        )
        for operation in operations
    ]


@pytest.fixture
def peer(monkeypatch):
    result = SharingPeer()
    route_outbound(monkeypatch, result)
    return result


@asynccontextmanager
async def app_scope(**changes):
    options = dict(
        worker_enabled=False,
        group_sharing_enabled=True,
        group_sharing_read_only=False,
        group_sharing_grants=grants("share", "unshare"),
    )
    options.update(changes)
    config = settings(**options)
    app = create_app(config)
    clock = ManualClock()
    async with app.router.lifespan_context(app):
        app.state.group_sharing_previews = GroupSharingPreviewFactory(
            app.state.operations.database, app.state.connections, lambda: config, clock=clock
        )
        yield app, config, clock


async def saved_count(app):
    async with app.state.operations.database.transaction() as session:
        return await session.scalar(select(func.count()).select_from(previews))


class OnePreviewLimiter(PreviewRateLimiter):
    MAX_PREVIEWS = 1


def test_preview_endpoint_limits_previews_per_session(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            app.state.preview_limiter = OnePreviewLimiter()
            first = await post(client, PREFIX + "/previews", BODY)
            assert first.status_code == 201, first.text
            limited = await post(client, PREFIX + "/previews", BODY)
            assert limited.status_code == 429, limited.text
            assert limited.json()["code"] == "PREVIEW_RATE_LIMITED"
            assert limited.headers.get("retry-after")
            # The refused preview was never saved.
            assert await saved_count(app) == 1

    asyncio.run(run())


def test_real_preview_binds_current_exact_grants_and_same_native_inspection_without_a_post(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 201, response.text
            body = response.json()
            assert body["state"] == "preview" and body["before_groups"] == []
            assert body["requested_groups"] == [GROUP] and body["group_title"] == "Planning"
            assert body["membership"] == "not_reported" and not body["memberships_truncated"]
            # A saved preview can now be applied once through its confirmation endpoint.
            assert body["apply_available"] is True and body["consent_restored"] is False
            assert body["sharing_state_verified"] is False and body["effective_access_tested"] is False
            assert body["confirmation_consumed"] is False and body["native_receipt"] is None
            assert URL not in response.text and SECRET not in response.text
            assert "policy_ref" not in body and "session_ref" not in body and "evidence_ref" not in body
            assert len(body["dependencies"]) == 1 and body["dependencies"][0]["kind"] == "url"
            assert len(body["dependencies"][0]["key"]) == 64
            paths = [FakePortal.path(request) for request in peer.calls]
            for path in (
                "sharing/rest/portals/self",
                "sharing/rest/community/self",
                f"sharing/rest/content/users/alice/items/{ITEM}",
                f"sharing/rest/community/groups/{GROUP}",
            ):
                assert paths.count(path) == 2
            assert all(
                request.method == "GET" and request.url.host == "example.test" for request in peer.calls
            )
            assert all(not request.headers.get("cookie") and not request.content for request in peer.calls)
            async with app.state.operations.database.transaction() as session:
                row = (await session.execute(select(previews))).one()
                original = SharingActionOriginal.decode(row.payload)
                assert original.subject == "alice" and original.before_groups == ()
                assert original.policy_ref and original.evidence_ref and row.session_ref
                assert SECRET not in row.payload and URL not in row.payload
                assert await session.scalar(select(func.count()).select_from(actions)) == 0
                assert await session.scalar(select(func.count()).select_from(fences)) == 0
            trace = (await client.get("/api/traces/" + response.headers["x-console-trace-id"])).json()
            assert trace["trace"]["operation"] == Operation.GROUP_SHARING_PREVIEW
            assert SECRET not in str(trace) and URL not in str(trace)

    asyncio.run(run())


@pytest.mark.parametrize(
    "configuration,code",
    [
        ({"group_sharing_enabled": False}, "GROUP_SHARING_DISABLED"),
        ({"group_sharing_read_only": True}, "GROUP_SHARING_READ_ONLY"),
        ({"group_sharing_grants": []}, "GROUP_SHARING_NOT_GRANTED"),
        ({"group_sharing_grants": grants("share")}, "GROUP_SHARING_NOT_GRANTED"),
    ],
)
def test_missing_current_write_or_recovery_grant_refuses_before_native_reads(peer, configuration, code):
    async def run():
        async with app_scope(**configuration) as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 403 and response.json()["code"] == code
            assert peer.calls == [] and await saved_count(app) == 0

    asyncio.run(run())


def test_share_preview_refuses_fenced_item_before_native_reads(peer):
    async def run():
        async with app_scope() as (app, _, clock), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 201, response.text
            identifier = response.json()["id"]
            # Claim the preview through the store, as an apply would: the item
            # is now fenced by the open share.
            lease = app.state.auth_service.operator(client.cookies[COOKIE], activity=False)
            store = GroupSharingActionStore(app.state.operations.database, clock)
            async with app.state.operations.database.transaction() as session:
                row = (await session.execute(select(previews))).one()
            await store.claim(
                Actor(PORTAL, "alice"),
                lease.session_reference(),
                identifier,
                SharingActionOriginal.decode(row.payload),
                confirmed=True,
                confirm=lease.confirm,
            )
            peer.calls.clear()
            refused = await post(client, PREFIX + "/previews", BODY)
            assert refused.status_code == 409, refused.text
            assert refused.json()["code"] == "GROUP_SHARING_ITEM_FENCED"
            assert peer.calls == [] and await saved_count(app) == 0
            # The fence gate is share-only: an unshare preview still reaches
            # the Portal evidence reads (and here fails on the observed group
            # list, because the item is not shared yet).
            peer.calls.clear()
            unshare = await post(client, PREFIX + "/previews", {**BODY, "operation": "unshare"})
            assert unshare.status_code == 409, unshare.text
            assert unshare.json()["code"] == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
            assert peer.calls != [] and await saved_count(app) == 0

    asyncio.run(run())


def test_unshare_preview_succeeds_when_item_is_shared_with_exactly_the_target_group(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.shared = True
            response = await post(client, PREFIX + "/previews", {**BODY, "operation": "unshare"})
            assert response.status_code == 201, response.text
            body = response.json()
            assert body["operation"] == "unshare"
            assert body["state"] == "preview" and body["before_groups"] == [GROUP]
            assert body["requested_groups"] == [] and body["group_title"] == "Planning"
            assert body["apply_available"] is True and body["confirmation_consumed"] is False
            async with app.state.operations.database.transaction() as session:
                row = (await session.execute(select(previews))).one()
                original = SharingActionOriginal.decode(row.payload)
                assert original.operation == "unshare" and original.subject == "alice"
                assert original.before_groups == (GROUP,) and original.recovery_of is None
                assert original.policy_ref and original.evidence_ref
                assert await session.scalar(select(func.count()).select_from(actions)) == 0
                assert await session.scalar(select(func.count()).select_from(fences)) == 0

    asyncio.run(run())


@pytest.mark.parametrize(
    "operation,shared,code",
    [
        ("unshare", False, "GROUP_SHARING_EVIDENCE_UNVERIFIED"),
        ("share", True, "GROUP_SHARING_ALREADY_SHARED"),
    ],
)
def test_preview_refuses_a_change_that_does_not_match_the_observed_group_list(peer, operation, shared, code):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.shared = shared
            response = await post(client, PREFIX + "/previews", {**BODY, "operation": operation})
            assert response.status_code == 409, response.text
            assert response.json()["code"] == code
            assert await saved_count(app) == 0

    asyncio.run(run())


@pytest.mark.parametrize(
    "body",
    [
        {**BODY, "confirmed": True},
        {**BODY, "item_id": ITEM.upper()},
        {**BODY, "username": 3},
        {**BODY, "group_id": "../groups"},
        {**BODY, "operation": "delete"},
    ],
)
def test_closed_body_and_query_refuse_before_source_reads(peer, body):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", body)
            assert response.status_code == 422
            assert peer.calls == [] and await saved_count(app) == 0
            response = await post(client, PREFIX + "/previews?extra=1", BODY)
            assert response.status_code == 422 and peer.calls == []

    asyncio.run(run())


def test_anonymous_csrf_and_exact_case_scope_are_enforced_by_real_application(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            assert (await client.get(PREFIX + "/requests")).status_code == 403
            await sign_in(client)
            peer.calls.clear()
            for headers in ({}, mutation(None), mutation(await csrf(client), "https://foreign.example")):
                response = await client.post(PREFIX + "/previews", json=BODY, headers=headers)
                assert response.status_code == 403
            assert peer.calls == [] and await saved_count(app) == 0
            await sign_in(client, "Alice")
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 403 and response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            assert peer.calls == []

    asyncio.run(run())


@pytest.mark.parametrize(
    "change", ["policy", "disabled", "other-grant", "origin", "portal", "freshness", "signout"]
)
def test_final_insert_fence_rolls_back_on_current_policy_scope_source_or_session_loss(peer, change):
    async def run():
        async with app_scope() as (app, config, clock), browser(app) as client:
            await sign_in(client)

            async def expire():
                if change == "policy":
                    config.group_sharing_grants = []
                elif change == "disabled":
                    config.group_sharing_enabled = False
                elif change == "other-grant":
                    config.group_sharing_grants = [
                        *grants("share", "unshare"),
                        ConfiguredGroupSharingGrant(
                            portal_url=PORTAL,
                            username="alice",
                            item_id="c" * 32,
                            group_id=GROUP,
                            operation="share",
                        ),
                    ]
                elif change == "origin":
                    config.console_origin = "https://other.example"
                elif change == "portal":
                    config.portal_url = "https://other.example/portal"
                elif change == "freshness":
                    clock.advance(15)
                else:
                    await sign_out(client)

            database = app.state.operations.database
            app.state.group_sharing_previews = GroupSharingPreviewFactory(
                AfterWrite(database, previews.name, Insert, expire),
                app.state.connections,
                lambda: config,
                clock=clock,
            )
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == (
                401 if change == "signout" else 403 if change in ("policy", "disabled") else 409
            ), response.text
            assert await saved_count(app) == 0

    asyncio.run(run())


@pytest.mark.parametrize("change", ["policy", "freshness", "signout"])
def test_trace_wait_cannot_return_stale_preview_even_after_original_was_saved(peer, monkeypatch, change):
    async def run():
        async with app_scope() as (app, config, clock), browser(app) as client:
            await sign_in(client)
            trace_service = app.state.operations.traces
            previous = trace_service.record_request

            @asynccontextmanager
            async def delayed(*args, **kwargs):
                async with previous(*args, **kwargs) as recorder:
                    yield recorder
                if change == "policy":
                    config.group_sharing_read_only = True
                elif change == "freshness":
                    clock.advance(15)
                else:
                    await sign_out(client)

            monkeypatch.setattr(trace_service, "record_request", delayed)
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == (
                401 if change == "signout" else 403 if change == "policy" else 409
            ), response.text
            assert await saved_count(app) == 1
            async with app.state.operations.database.transaction() as session:
                assert await session.scalar(select(func.count()).select_from(actions)) == 0

    asyncio.run(run())


def test_saved_preview_and_unknown_request_reads_survive_disable_new_signin_and_never_extend_activity(peer):
    async def run():
        async with app_scope() as (app, config, clock), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", BODY)
            identifier = response.json()["id"]
            config.group_sharing_enabled = False
            peer.calls.clear()
            record = app.state.auth_service.verify(client.cookies[COOKIE], await csrf(client))
            last_seen = record.last_seen
            saved = await client.get(PREFIX + "/requests/" + identifier)
            assert saved.status_code == 200 and saved.json()["state"] == "preview"
            assert record.last_seen == last_seen and peer.calls == []
            # Seed one consumed Console request through the internal store, not a native/API apply.
            lease = app.state.auth_service.operator(client.cookies[COOKIE], activity=False)
            store = GroupSharingActionStore(app.state.operations.database, clock)
            async with app.state.operations.database.transaction() as session:
                row = (await session.execute(select(previews))).one()
            await store.claim(
                Actor(PORTAL, "alice"),
                lease.session_reference(),
                identifier,
                SharingActionOriginal.decode(row.payload),
                confirmed=True,
                confirm=lease.confirm,
            )
            await sign_out(client)
            await sign_in(client, "bob")
            assert (await client.get(PREFIX + "/requests/" + identifier)).status_code == 404
            await sign_out(client)
            await sign_in(client)
            peer.calls.clear()
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "unknown" and saved["native_receipt"] is None
            assert (
                saved["confirmation_consumed"]
                and not saved["consent_restored"]
                and not saved["apply_available"]
            )
            page = (await client.get(PREFIX + "/requests?start=0")).json()
            assert [row["id"] for row in page["records"]] == [identifier]
            assert not page["limited"] and page["next_start"] is None and peer.calls == []
            for query in ("start=1", "start=200", "start=0&start=20", "extra=1"):
                assert (await client.get(PREFIX + "/requests?" + query)).status_code == 422
            assert (await client.get(PREFIX + "/requests/" + identifier + "?extra=1")).status_code == 422

    asyncio.run(run())


def test_gateway_or_unverified_source_never_exports_native_body_or_saves_a_preview(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.overrides["sharing/rest/portals/self"] = lambda request: httpx.Response(
                503, json={"detail": SECRET}
            )
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 409
            assert SECRET not in response.text and await saved_count(app) == 0

    asyncio.run(run())


@pytest.mark.parametrize("method", ["owned", "history"])
def test_late_real_signout_withholds_storage_only_response(peer, monkeypatch, method):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            saved = await post(client, PREFIX + "/previews", BODY)
            identifier = saved.json()["id"]
            original_read = getattr(GroupSharingActionStore, method)

            async def delayed(store, *args, **kwargs):
                result = await original_read(store, *args, **kwargs)
                await sign_out(client)
                return result

            monkeypatch.setattr(GroupSharingActionStore, method, delayed)
            peer.calls.clear()
            path = PREFIX + "/requests" + ("/" + identifier if method == "owned" else "")
            response = await client.get(path)
            assert response.status_code == 401
            assert peer.calls == []

    asyncio.run(run())


@pytest.mark.parametrize("membership", ["reported_member", "unavailable"])
def test_positive_or_missing_membership_keeps_original_evidence_without_an_access_verdict(peer, membership):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            profile = {"username": "alice", "fullName": "Synthetic", "privileges": []}
            if membership == "reported_member":
                profile["groups"] = [
                    {**peer.group, "userMembership": {"username": "alice", "memberType": "member"}}
                ]
            peer.overrides["sharing/rest/community/users/alice"] = lambda request: ok(profile)
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 201, response.text
            body = response.json()
            assert body["membership"] == membership
            assert not body["effective_access_tested"] and not body["sharing_state_verified"]
            assert body["apply_available"] is True

    asyncio.run(run())


def test_preview_for_another_username_is_refused_before_native_reads(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", {**BODY, "username": "carol"})
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_SUBJECT_MISMATCH"
            assert peer.calls == [] and await saved_count(app) == 0
            # The subject check is case-insensitive: the actor's own name in
            # another case is still the actor, never someone else.
            response = await post(client, PREFIX + "/previews", {**BODY, "username": "ALICE"})
            assert response.status_code == 201, response.text
            assert response.json()["username"] == "ALICE"

    asyncio.run(run())
