"""Real SessionStore/ASGI/migrated SQLite with one synthetic fixed owner POST; no replay.

The synthetic Portal answers the documented share/unshare receipts and flips the
observed group list on success, so the live recheck is exercised end to end.
"""

import asyncio
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import func, select

from app.operations.catalog import Operation
from app.storage.schema import group_sharing_actions as actions
from app.storage.schema import group_sharing_item_fences as fences
from app.storage.schema import group_sharing_previews as previews
from tests.operations_support import browser, csrf, mutation, ok, post, sign_in
from tests.test_group_sharing_previews import (
    BODY,
    GROUP,
    ITEM,
    PREFIX,
    SharingPeer,
    app_scope,
    grants,
)

SHARE = f"sharing/rest/content/users/alice/items/{ITEM}/share"
UNSHARE = f"sharing/rest/content/users/alice/items/{ITEM}/unshare"
GROUPS = f"sharing/rest/content/items/{ITEM}/groups"


class ActionPeer(SharingPeer):
    """SharingPeer with a stateful group list and the fixed owner POST receipts."""

    def __init__(self):
        super().__init__()
        self.shared = False
        self.refuse_group = False
        self.fail_share: str | None = None
        self.fail_groups = False
        self.hide_groups = False
        self.fail_item = False
        self.fail_item_after_post = False
        self.recheck_after_unshare = None
        self.did_unshare = False
        self.expire_on_recheck_groups = False
        self.expire_on_post = False
        self.expire_session = None

    def default(self, request):
        path = self.path(request)
        if path == f"sharing/rest/content/items/{ITEM}" and self.fail_item:
            return httpx.Response(503, json={"error": {"code": 500}})
        if path == SHARE and request.method == "POST":
            form = parse_qs(request.content.decode())
            assert form["everyone"] == ["false"] and form["org"] == ["false"]
            assert form["groups"] == [GROUP] and form["confirmItemControl"] == ["false"]
            assert form["f"] == ["json"] and form.get("token")
            if self.fail_share == "http":
                return httpx.Response(503, json={"error": {"code": 500}})
            if self.fail_share == "invalid":
                return ok({"notSharedWith": [], "itemId": "c" * 32})
            if self.refuse_group:
                return ok({"notSharedWith": [GROUP], "itemId": ITEM})
            self.shared = True
            if self.expire_on_post and self.expire_session is not None:
                self.expire_session()
            if self.fail_item_after_post:
                self.fail_item = True
            return ok({"notSharedWith": [], "itemId": ITEM})
        if path == UNSHARE and request.method == "POST":
            form = parse_qs(request.content.decode())
            assert form["groups"] == [GROUP]
            assert form["f"] == ["json"] and form.get("token")
            if self.refuse_group:
                return ok({"notUnsharedFrom": [GROUP], "itemId": ITEM})
            self.shared = False
            self.did_unshare = True
            return ok({"notUnsharedFrom": [], "itemId": ITEM})
        if path == GROUPS:
            if self.did_unshare and self.recheck_after_unshare == "groups_unavailable":
                return httpx.Response(503, json={"error": {"code": 500}})
            if self.did_unshare and self.recheck_after_unshare == "groups_truncated":
                groups = [{"id": f"{index:032x}", "title": f"Group {index}"} for index in range(1, 102)]
                return ok({"admin": [], "member": groups, "other": []})
            if self.fail_groups:
                return httpx.Response(503, json={"error": {"code": 500}})
            if self.expire_on_recheck_groups and self.shared and self.expire_session is not None:
                # The recheck is the only group read after the native POST.
                self.expire_session()
            member = [{"id": GROUP, "title": "Planning"}] if self.shared and not self.hide_groups else []
            return ok({"admin": [], "member": member, "other": []})
        return super().default(request)

    def posts(self, path: str) -> list[httpx.Request]:
        return [request for request in self.calls if self.path(request) == path and request.method == "POST"]


@pytest.fixture
def peer(monkeypatch):
    from tests.operations_support import route_outbound

    result = ActionPeer()
    route_outbound(monkeypatch, result)
    return result


async def preview_id(client) -> str:
    response = await post(client, PREFIX + "/previews", BODY)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def apply(client, identifier: str, body: dict | None = None) -> httpx.Response:
    return await post(client, PREFIX + f"/requests/{identifier}/apply", body)


async def counts(app):
    async with app.state.operations.database.transaction() as session:
        return (
            await session.scalar(select(func.count()).select_from(previews)),
            await session.scalar(select(func.count()).select_from(actions)),
            await session.scalar(select(func.count()).select_from(fences)),
        )


def test_apply_share_sends_one_fixed_post_receipt_and_verified_recheck(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "accepted" and body["recheck"] == "verified"
            assert body["recheck_checked_at"] is not None
            assert body["request"]["state"] == "receipt_observed"
            assert body["request"]["native_receipt"] == "accepted"
            assert body["request"]["apply_available"] is False
            assert body["request"]["confirmation_consumed"] is True
            assert len(peer.posts(SHARE)) == 1 and peer.posts(UNSHARE) == []
            assert peer.shared is True
            # The accepted share with a verified recheck released the fence,
            # so an additive share can follow without an unshare first.
            assert await counts(app) == (0, 2, 0)
            trace = (await client.get("/api/traces/" + response.headers["x-console-trace-id"])).json()
            assert trace["trace"]["operation"] == Operation.GROUP_SHARING_APPLY
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "receipt_observed" and saved["native_receipt"] == "accepted"
            # A consumed request cannot be applied again; no second native POST is sent.
            again = await apply(client, identifier, {"confirmed": True})
            assert again.status_code == 409
            assert len(peer.posts(SHARE)) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "body",
    [{}, {"confirmed": False}, {"confirmed": "true"}, {"confirmed": True, "operation": "share"}],
)
def test_apply_requires_literal_confirmation_and_sends_nothing(peer, body):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            response = await apply(client, identifier, body)
            assert response.status_code == 422, response.text
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "preview" and saved["apply_available"] is True
            assert await counts(app) == (1, 0, 0)

    asyncio.run(run())


def test_apply_without_a_json_body_is_rejected_without_a_native_post(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            response = await apply(client, identifier, None)
            assert response.status_code == 415, response.text
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "preview" and saved["apply_available"] is True
            assert await counts(app) == (1, 0, 0)

    asyncio.run(run())


def test_apply_refuses_after_policy_change_without_a_native_post(peer):
    async def run():
        async with app_scope() as (app, config, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            config.group_sharing_grants = grants("share")
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_CONFIGURATION_CHANGED"
            assert peer.posts(SHARE) == [] and await counts(app) == (1, 0, 0)

    asyncio.run(run())


def test_apply_native_refusal_settles_refused_without_recheck_or_retry(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.refuse_group = True
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "refused" and body["recheck"] == "not_attempted"
            assert body["recheck_checked_at"] is None
            assert body["request"]["native_receipt"] == "refused"
            assert len(peer.posts(SHARE)) == 1 and peer.shared is False
            assert await counts(app) == (0, 2, 1)

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["http", "invalid"])
def test_apply_native_failure_settles_unknown_without_retry(peer, failure):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.fail_share = failure
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "unknown" and body["recheck"] == "not_attempted"
            assert body["request"]["native_receipt"] == "unknown"
            assert len(peer.posts(SHARE)) == 1
            assert await counts(app) == (0, 2, 1)

    asyncio.run(run())


def test_apply_unknown_or_anonymous_sends_nothing(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            unknown = "d" * 32
            response = await apply(client, unknown, {"confirmed": True})
            assert response.status_code == 404
            assert peer.posts(SHARE) == []
            assert (await client.get(PREFIX + "/requests/" + identifier)).status_code == 200
            response = await client.post(
                PREFIX + f"/requests/{identifier}/apply",
                json={"confirmed": True},
                headers=mutation(await csrf(client), "https://foreign.example"),
            )
            assert response.status_code == 403
            assert peer.posts(SHARE) == []
            response = await client.post(PREFIX + f"/requests/{identifier}/apply", json={"confirmed": True})
            assert response.status_code == 403
            assert peer.posts(SHARE) == []

    asyncio.run(run())


async def recovery(client, identifier: str) -> httpx.Response:
    return await client.post(
        PREFIX + f"/requests/{identifier}/recovery", headers=mutation(await csrf(client))
    )


def test_recovery_unshares_after_accepted_share_and_recheck_verifies(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier, {"confirmed": True})).status_code == 200
            peer.calls.clear()
            response = await recovery(client, identifier)
            assert response.status_code == 201, response.text
            recovery_preview = response.json()
            assert recovery_preview["operation"] == "unshare"
            assert recovery_preview["before_groups"] == [GROUP]
            assert recovery_preview["id"] != identifier
            assert recovery_preview["apply_available"] is True
            assert recovery_preview["requested_groups"] == []
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            applied = await apply(client, recovery_preview["id"], {"confirmed": True})
            assert applied.status_code == 200, applied.text
            body = applied.json()
            assert body["native_receipt"] == "accepted" and body["recheck"] == "verified"
            assert len(peer.posts(UNSHARE)) == 1 and len(peer.posts(SHARE)) == 0
            assert peer.shared is False
            # The accepted unshare released the fence.
            assert await counts(app) == (0, 2, 0)
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "receipt_observed"

    asyncio.run(run())


def test_direct_unshare_preview_applies_once_after_accepted_share_and_recheck_verifies(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier, {"confirmed": True})).status_code == 200
            assert peer.shared is True
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", {**BODY, "operation": "unshare"})
            assert response.status_code == 201, response.text
            direct = response.json()
            assert direct["operation"] == "unshare"
            assert direct["before_groups"] == [GROUP] and direct["requested_groups"] == []
            assert direct["id"] != identifier and direct["apply_available"] is True
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            applied = await apply(client, direct["id"], {"confirmed": True})
            assert applied.status_code == 200, applied.text
            body = applied.json()
            assert body["native_receipt"] == "accepted" and body["recheck"] == "verified"
            assert body["request"]["operation"] == "unshare"
            assert body["request"]["state"] == "receipt_observed"
            assert len(peer.posts(UNSHARE)) == 1 and len(peer.posts(SHARE)) == 0
            assert peer.shared is False
            # The accepted unshare released the fence.
            assert await counts(app) == (0, 2, 0)
            # A consumed direct unshare cannot be applied again; no second native POST.
            again = await apply(client, direct["id"], {"confirmed": True})
            assert again.status_code == 409
            assert len(peer.posts(UNSHARE)) == 1
            # Full cycle, as in the live 2026-11-16 retest: share again after
            # the accepted unshare, with no fence left to block the claim.
            second = await preview_id(client)
            applied = await apply(client, second, {"confirmed": True})
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            # One share POST since peer.calls was cleared above (the first
            # share's POST predates the clear).
            assert len(peer.posts(SHARE)) == 1 and peer.shared is True
            # The second share also completed accepted with a verified
            # recheck, so its fence was released too.
            assert await counts(app) == (0, 4, 0)

    asyncio.run(run())


def test_direct_unshare_of_a_portal_shared_item_applies_without_a_console_share(peer):
    """The item was shared from Portal, so no Console share ever reserved a
    recovery: the direct claim creates its own action row and the single
    unshare POST lands in Portal."""

    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.shared = True
            response = await post(client, PREFIX + "/previews", {**BODY, "operation": "unshare"})
            assert response.status_code == 201, response.text
            direct = response.json()
            assert direct["operation"] == "unshare"
            assert direct["before_groups"] == [GROUP] and direct["requested_groups"] == []
            assert direct["apply_available"] is True
            peer.calls.clear()
            applied = await apply(client, direct["id"], {"confirmed": True})
            assert applied.status_code == 200, applied.text
            body = applied.json()
            assert body["native_receipt"] == "accepted" and body["recheck"] == "verified"
            assert body["request"]["state"] == "receipt_observed"
            assert len(peer.posts(UNSHARE)) == 1 and peer.posts(SHARE) == []
            assert peer.shared is False
            assert await counts(app) == (0, 1, 0)

    asyncio.run(run())


def test_recovery_requires_completed_accepted_share(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            response = await recovery(client, identifier)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_RECOVERY_UNVERIFIED"
            assert (await recovery(client, "d" * 32)).status_code == 404
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []

    asyncio.run(run())


def test_recovery_refuses_when_group_is_no_longer_observed(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier, {"confirmed": True})).status_code == 200
            peer.shared = False  # External unshare: the observed state no longer matches.
            response = await recovery(client, identifier)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_RECOVERY_UNVERIFIED"
            assert peer.posts(UNSHARE) == []

    asyncio.run(run())


def test_apply_keeps_receipt_when_session_ends_during_recheck(peer):
    """Review finding 1 (route layer): the receipt is recorded and the recheck
    verifies, but the session ends before the response returns. The trace
    finish and the trailing lease confirm must not turn it into a 401."""

    from hashlib import sha256

    from tests.operations_support import COOKIE

    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            session_id = client.cookies[COOKIE]
            key = sha256(session_id.encode()).hexdigest()
            peer.expire_session = lambda: app.state.auth_service._store.expire(key)
            peer.expire_on_recheck_groups = True
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "accepted"
            # The recheck read itself needs the dead session, so it cannot
            # verify; the receipt is still returned instead of a 401.
            assert body["recheck"] == "unverified" and body["recheck_checked_at"] is None
            assert body["request"]["state"] == "receipt_observed"
            assert body["request"]["native_receipt"] == "accepted"
            assert body["request"]["apply_available"] is False
            assert body["request"]["confirmation_consumed"] is True
            assert len(peer.posts(SHARE)) == 1 and peer.posts(UNSHARE) == []
            assert peer.shared is True
            assert await counts(app) == (0, 2, 1)

    asyncio.run(run())


def test_apply_reports_session_expired_when_session_ends_before_native_result_returns(peer):
    """Deliberate fence, not finding 1: the session ends inside the native POST,
    before the client returns the validated receipt. The result is withheld,
    the intent settles unknown, and the 401 stands."""

    from hashlib import sha256

    from app.content.sharing_action_store import GroupSharingActionStore
    from app.operations.records import Actor
    from tests.operations_support import COOKIE
    from tests.test_group_sharing_previews import PORTAL

    def allow():
        pass

    async def run():
        async with app_scope() as (app, _, clock), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            session_id = client.cookies[COOKIE]
            key = sha256(session_id.encode()).hexdigest()
            peer.expire_session = lambda: app.state.auth_service._store.expire(key)
            peer.expire_on_post = True
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 401, response.text
            assert response.json()["code"] == "SESSION_EXPIRED"
            assert len(peer.posts(SHARE)) == 1 and peer.posts(UNSHARE) == []
            store = GroupSharingActionStore(app.state.operations.database, clock)
            saved = await store.owned(Actor(PORTAL, "alice"), identifier, confirm=allow)
            assert saved.state == "completed" and saved.receipt == "unknown"
            assert await counts(app) == (0, 2, 1)

    asyncio.run(run())


def test_settle_projects_recorded_receipt_when_reread_fails(peer):
    """Review finding 1 (dispatch layer): the receipt is durably recorded, then
    the settle re-read fails. The view is projected from the already-read
    record instead of losing the receipt."""

    from app.clients.sharing import PortalAuthenticationError
    from app.content.sharing_action_store import GroupSharingActionStore
    from app.content.sharing_dispatch import GroupSharingDispatchService
    from app.operations.records import Actor
    from tests.test_group_sharing_previews import PORTAL
    from tests.test_group_sharing_store import original

    def allow():
        pass

    class FailingRereadStore:
        """Real store, except the settle re-read raises like an ended session."""

        def __init__(self, store):
            self._store = store

        def __getattr__(self, name):
            return getattr(self._store, name)

        async def owned(self, *args, **kwargs):
            raise PortalAuthenticationError()

    async def run():
        async with app_scope() as (app, _, clock):
            store = GroupSharingActionStore(app.state.operations.database, clock)
            preview = await store.create_preview(Actor(PORTAL, "alice"), "f" * 64, original(), confirm=allow)
            claim = await store.claim(
                Actor(PORTAL, "alice"),
                "f" * 64,
                preview.id,
                preview.original,
                confirmed=True,
                confirm=allow,
            )
            intent = await store.record_intent(claim, confirm=allow)
            service = GroupSharingDispatchService(
                FailingRereadStore(store),
                Actor(PORTAL, "alice"),
                "f" * 64,
                None,
                None,
                lambda: None,
                clock=clock,
            )
            view, receipt = await service._settle(intent, "accepted", preview.original, fallback=preview)
            assert receipt == "accepted"
            assert view.state == "receipt_observed" and view.native_receipt == "accepted"
            assert view.apply_available is False and view.confirmation_consumed is True
            saved = await store.owned(Actor(PORTAL, "alice"), claim.id, confirm=allow)
            assert saved.state == "completed" and saved.receipt == "accepted"

    asyncio.run(run())


@pytest.mark.parametrize("reason", ["groups_unavailable", "groups_truncated"])
def test_unshare_receipt_does_not_verify_absence_without_group_evidence(peer, reason):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier, {"confirmed": True})).json()["recheck"] == "verified"
            recovery_response = await recovery(client, identifier)
            assert recovery_response.status_code == 201, recovery_response.text
            peer.recheck_after_unshare = reason
            response = await apply(client, recovery_response.json()["id"], {"confirmed": True})
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["native_receipt"] == "accepted"
            assert (result["recheck"], result["recheck_reason"]) == ("unverified", reason)
            assert len(peer.posts(UNSHARE)) == 1

    asyncio.run(run())


def test_apply_share_reports_unverified_recheck_when_group_read_fails(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.fail_groups = True
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "accepted"
            # The group read fails, so the report carries no groups; the read
            # itself still completes, so the recheck is timestamped.
            assert body["recheck"] == "unverified" and body["recheck_checked_at"] is not None
            assert body["recheck_reason"] == "groups_unavailable"
            assert body["request"]["state"] == "receipt_observed"
            assert len(peer.posts(SHARE)) == 1

    asyncio.run(run())


def test_apply_share_reports_unverified_recheck_when_item_read_fails(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.fail_item_after_post = True
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "accepted"
            # The item read itself fails, so the recheck cannot run at all.
            assert body["recheck"] == "unverified" and body["recheck_checked_at"] is None
            assert body["recheck_reason"] == "read_failed"
            assert body["request"]["state"] == "receipt_observed"
            assert len(peer.posts(SHARE)) == 1

    asyncio.run(run())


def test_apply_share_reports_unverified_recheck_when_group_not_observed(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.hide_groups = True
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "accepted"
            # The read completes but the group is absent, so the recheck is
            # timestamped and unverified.
            assert body["recheck"] == "unverified" and body["recheck_checked_at"] is not None
            assert body["request"]["state"] == "receipt_observed"
            assert len(peer.posts(SHARE)) == 1

    asyncio.run(run())


def test_recovery_from_a_record_naming_another_user_is_refused(peer):
    """A pre-fix record that named someone else can never be recovered by this operator."""
    from app.content.sharing_action_store import GroupSharingActionStore
    from app.operations.records import Actor
    from tests.test_group_sharing_previews import PORTAL
    from tests.test_group_sharing_store import original

    def allow():
        pass

    async def run():
        async with app_scope() as (app, _, clock), browser(app) as client:
            await sign_in(client)
            store = GroupSharingActionStore(app.state.operations.database, clock)
            parent = await store.create_preview(
                Actor(PORTAL, "alice"), "f" * 64, original(subject="reader"), confirm=allow
            )
            claim = await store.claim(
                Actor(PORTAL, "alice"),
                "f" * 64,
                parent.id,
                parent.original,
                confirmed=True,
                confirm=allow,
            )
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            response = await recovery(client, parent.id)
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_SUBJECT_MISMATCH"

    asyncio.run(run())


def test_apply_within_window_takes_one_fresh_snapshot_before_claim(peer):
    """An apply straight after its preview still takes one fresh single-snapshot
    evidence read before the claim: an external share/unshare inside the 15 s
    freshness fence must not pass the final fence with the preview's snapshot.
    The only Portal calls are that snapshot, the native POST and the recheck."""

    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            assert response.json()["native_receipt"] == "accepted"
            assert response.json()["recheck"] == "verified"
            paths = [(request.method, peer.path(request)) for request in peer.calls]
            # One fresh evidence observation, no dependency walk. observe() reads
            # the four-path snapshot twice (before and after) and refuses if the
            # two differ, so each path appears twice for one observation.
            assert paths.count(("GET", "sharing/rest/portals/self")) == 2
            assert paths.count(("GET", "sharing/rest/community/self")) == 2
            assert paths.count(("GET", f"sharing/rest/content/users/alice/items/{ITEM}")) == 2
            assert paths.count(("GET", f"sharing/rest/community/groups/{GROUP}")) == 2
            assert ("GET", f"sharing/rest/content/items/{ITEM}/data") not in paths
            assert ("POST", SHARE) in paths
            assert len(peer.posts(SHARE)) == 1
            # The post-dispatch recheck reads the item and its groups.
            assert ("GET", f"sharing/rest/content/items/{ITEM}") in paths
            assert ("GET", GROUPS) in paths

    asyncio.run(run())


def test_apply_after_window_re_runs_evidence_without_dependency_inspection(peer):
    """Sixteen seconds after its preview, an apply re-reads the evidence (the
    fingerprint still has to match) but does not re-walk dependencies."""

    async def run():
        async with app_scope() as (app, _, clock), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            clock.advance(16)
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            assert response.json()["native_receipt"] == "accepted"
            assert response.json()["recheck"] == "verified"
            paths = [(request.method, peer.path(request)) for request in peer.calls]
            # Two snapshots of four parallel reads each.
            assert paths.count(("GET", "sharing/rest/portals/self")) == 2
            assert paths.count(("GET", "sharing/rest/community/self")) == 2
            assert paths.count(("GET", f"sharing/rest/content/users/alice/items/{ITEM}")) == 2
            assert paths.count(("GET", f"sharing/rest/community/groups/{GROUP}")) == 2
            # The dependency walk reads the item data; the recheck does not.
            assert ("GET", f"sharing/rest/content/items/{ITEM}/data") not in paths
            assert ("POST", SHARE) in paths
            assert len(peer.posts(SHARE)) == 1

    asyncio.run(run())


def test_apply_after_window_refuses_when_evidence_changed_without_a_post(peer):
    """Re-evidence after the window still guards the apply: an item shared
    outside the Console with the target group no longer matches the preview,
    so the apply is refused as already shared and nothing is posted."""

    async def run():
        async with app_scope() as (app, _, clock), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.shared = True
            clock.advance(16)
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_ALREADY_SHARED"
            assert peer.posts(SHARE) == []

    asyncio.run(run())
