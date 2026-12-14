"""Console activity record: what is written, what is left out, and who can read it."""

import asyncio
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

import pytest

from app.audit.log import AuditLog
from app.clients.sharing import SharingError
from app.people.service import Change, PeopleAdmin, token_for
from app.storage.database import Database, DatabaseLocation
from tests.test_people_admin import CSV, FakeClient, FakeDirectory

PORTAL = "https://portal.example.com/portal"


def run[T](coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


class Recorder:
    def __init__(self) -> None:
        self.events: list[dict] = []

    async def __call__(self, **event: str) -> None:
        self.events.append(event)


def service(enabled: bool = True, fail: tuple[str, ...] = ()) -> tuple[PeopleAdmin, Recorder]:
    recorder = Recorder()
    admin = PeopleAdmin(
        FakeClient(fail), FakeDirectory(), lambda: None, lambda: enabled, recorder, (PORTAL, "operator01")
    )
    return admin, recorder


def test_a_created_user_is_recorded_with_the_operator_and_no_password() -> None:
    admin, recorder = service()
    change = Change(
        op="create_user",
        first_name="A",
        last_name="B",
        email="a@b.co",
        username="someuser1",
        password="Passw0rd1-secret",
        role="iBBBBBBBBBBBBBBB",
        user_type="editorUT",
    )
    plan = run(admin.preview(change))
    run(admin.apply(change, plan.token, True))
    assert len(recorder.events) == 1
    event = recorder.events[0]
    assert (event["actor"], event["portal"], event["area"], event["action"]) == (
        "operator01",
        PORTAL,
        "people",
        "create_user",
    )
    assert event["target"] == "someuser1" and event["outcome"] == "done"
    assert "Passw0rd1-secret" not in repr(recorder.events)


def test_an_import_records_a_count_and_never_the_file_body() -> None:
    admin, recorder = service()
    change = Change(op="import_users", csv_text=CSV)
    run(admin.apply(change, run(admin.preview(change)).token, True))
    assert recorder.events[0]["target"] == "2 users from CSV"
    assert "Passw0rd!x" not in repr(recorder.events) and "a@example.org" not in repr(recorder.events)


def test_a_change_portal_refuses_is_recorded_as_failed() -> None:
    admin, recorder = service(fail=("createUser",))
    change = Change(op="import_users", csv_text=CSV)
    result = run(admin.apply(change, run(admin.preview(change)).token, True))
    assert result.failed
    assert recorder.events[0]["outcome"] == "failed"


def test_a_refusal_before_portal_is_not_recorded() -> None:
    change = Change(op="disable", username="someone")
    off, recorder = service(enabled=False)
    with pytest.raises(SharingError):
        run(off.apply(change, token_for(change), True))
    on, recorder_on = service()
    with pytest.raises(SharingError):
        run(on.apply(change, token_for(change), False))
    with pytest.raises(SharingError):
        run(on.apply(Change(op="disable", username="other"), token_for(change), True))
    assert recorder.events == [] and recorder_on.events == []


def test_group_and_role_changes_use_their_own_area() -> None:
    admin, _ = service()
    assert admin._target(Change(op="group_create", title="Field team")) == "Field team"
    assert admin._target(Change(op="role_create", title="Reviewer")) == "Reviewer"


def test_the_log_stores_newest_first_and_cleans_text(tmp_path: Path) -> None:
    async def scenario() -> None:
        database = Database(DatabaseLocation.sqlite_file(tmp_path / "audit.sqlite3"))
        assert await database.open()
        try:
            log = AuditLog(database)
            await log.record(
                portal=PORTAL,
                actor="op\n\x00erator",
                area="people",
                action="disable",
                target="a",
                outcome="done",
            )
            await log.record(
                portal=PORTAL,
                actor="operator02",
                area="groups",
                action="group_delete",
                target="Field team",
                outcome="partial",
                detail="x" * 1000,
            )
            events, limited = await log.recent()
            assert [event.action for event in events] == ["group_delete", "disable"] and not limited
            assert len(events[0].detail) == 400
            assert events[1].actor == "op erator"
            only_people, _ = await log.recent("people")
            assert [event.area for event in only_people] == ["people"]
            with pytest.raises(ValueError):
                await log.recent("everything")
            with pytest.raises(ValueError):
                await log.record(portal=PORTAL, actor="a", area="bogus", action="x", outcome="done")
        finally:
            await database.close()

    run(scenario())


def test_a_broken_store_never_hides_a_finished_change(tmp_path: Path) -> None:
    async def scenario() -> None:
        database = Database(DatabaseLocation.sqlite_file(tmp_path / "audit.sqlite3"))  # never opened
        await AuditLog(database).record(
            portal=PORTAL, actor="operator01", area="people", action="disable", outcome="done"
        )

    run(scenario())


def test_signed_in_operators_read_the_same_record_and_anonymous_visitors_cannot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.operations_support import FakePortal, browser, console, route_outbound, sign_in

    route_outbound(monkeypatch, FakePortal())

    async def scenario() -> None:
        async with console() as app:
            await app.state.audit_log.record(
                portal=PORTAL, actor="operator01", area="people", action="disable", target="a", outcome="done"
            )
            async with browser(app) as anonymous:
                assert (await anonymous.get("/api/activity")).status_code in (401, 403)
            async with browser(app) as colleague:
                await sign_in(colleague, "bob")
                body = (await colleague.get("/api/activity")).json()
                assert body["limited"] is False
                assert [(e["actor"], e["action"]) for e in body["events"]] == [("operator01", "disable")]
                assert (await colleague.get("/api/activity?area=groups")).json()["events"] == []
                assert (await colleague.get("/api/activity?area=bogus")).status_code == 422

    run(scenario())


def test_a_publisher_cannot_use_people_or_the_admin_areas_and_an_administrator_can(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.operations_support import ROLE_FOR, FakePortal, browser, console, post, route_outbound, sign_in

    route_outbound(monkeypatch, FakePortal())
    ROLE_FOR["pat"] = ("org_publisher", ["portal:publisher:publishFeatures", "portal:user:createItem"])
    ROLE_FOR["hr"] = ("custom_hr", ["portal:admin:viewUsers", "portal:admin:disableUsers"])
    try:

        async def scenario() -> None:
            async with console() as app:
                async with browser(app) as publisher:
                    await sign_in(publisher, "pat")
                    status = (await publisher.get("/api/auth/session")).json()
                    assert status["identity"]["capabilities"] == []
                    for path in ("/api/people-admin/options", "/api/activity", "/api/inventory/latest"):
                        refused = await publisher.get(path)
                        assert refused.status_code == 403 and refused.json()["code"] == "NOT_PERMITTED", path
                    change = {"op": "disable", "username": "x"}
                    denied = await post(publisher, "/api/people-admin/preview", change)
                    assert denied.status_code == 403 and denied.json()["code"] == "NOT_PERMITTED"
                async with browser(app) as custom:
                    await sign_in(custom, "hr")
                    caps = (await custom.get("/api/auth/session")).json()["identity"]["capabilities"]
                    assert caps == ["admin", "people", "people:disable", "people:enable"]
                    assert (
                        await post(custom, "/api/people-admin/preview", {"op": "disable", "username": "x"})
                    ).status_code != 403
                    denied = await post(
                        custom, "/api/people-admin/preview", {"op": "delete_user", "username": "x"}
                    )
                    assert denied.status_code == 403 and denied.json()["code"] == "NOT_PERMITTED"
                async with browser(app) as admin:
                    await sign_in(admin, "alice")
                    caps = (await admin.get("/api/auth/session")).json()["identity"]["capabilities"]
                    assert caps[:2] == ["admin", "people"] and "people:delete_user" in caps
                    assert (await admin.get("/api/activity")).status_code == 200

        run(scenario())
    finally:
        ROLE_FOR.clear()


def test_access_follows_portal_privileges_and_fails_closed() -> None:
    from app.auth.access import Access

    assert Access().capabilities() == []  # nothing reported: nothing offered
    assert Access("org_publisher", frozenset({"portal:publisher:publishFeatures"})).capabilities() == []
    admin = Access("org_admin")
    assert admin.admin and admin.can_view_people() and admin.can_change_people("role_delete")
    assert not admin.can_change_people("not_a_real_change")
    viewer = Access("custom", frozenset({"portal:admin:viewUsers"}))
    assert viewer.capabilities() == ["admin", "people"]
    assert not viewer.can_change_people("create_user")
