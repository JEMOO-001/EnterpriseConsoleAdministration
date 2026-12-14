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


def test_view_only_people_cannot_start_a_change_and_operators_can(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.auth import roles
    from tests.operations_support import FakePortal, browser, console, post, route_outbound, sign_in

    route_outbound(monkeypatch, FakePortal())
    roles.write("operator", {"bob": "viewer"})

    async def scenario() -> None:
        async with console() as app:
            async with browser(app) as viewer:
                await sign_in(viewer, "bob")
                refused = await post(viewer, "/api/people-admin/preview", {"op": "disable", "username": "x"})
                assert refused.status_code == 403 and refused.json()["code"] == "VIEW_ONLY"
                assert (await viewer.get("/api/activity")).status_code == 200  # reading stays open
                assert (await viewer.get("/api/console-roles")).json()["mine"] == "viewer"
            async with browser(app) as operator:
                await sign_in(operator, "alice")
                allowed = await post(
                    operator, "/api/people-admin/preview", {"op": "disable", "username": "x"}
                )
                assert allowed.status_code != 403 or allowed.json().get("code") != "VIEW_ONLY"
                assert (await operator.get("/api/console-roles")).json()["mine"] == "operator"

    run(scenario())


def test_the_default_role_and_a_damaged_file(tmp_path: Path) -> None:
    from app.auth import roles

    target = tmp_path / "roles.json"
    assert roles.role_of("anyone", target) == "operator"  # no file: behaves as before
    roles.write("viewer", {"alice": "operator", "": "viewer", "x" * 200: "viewer", "bob": "root"}, target)
    assert roles.read(target) == ("viewer", {"alice": "operator"})
    assert roles.role_of("alice", target) == "operator" and roles.role_of("carol", target) == "viewer"
    target.write_text("not json", encoding="utf-8")
    assert roles.role_of("alice", target) == "operator"


def test_roles_change_only_from_a_browser_on_the_console_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.auth import roles
    from tests.operations_support import FakePortal, browser, console, route_outbound, sign_in

    route_outbound(monkeypatch, FakePortal())

    async def scenario() -> None:
        async with console() as app, browser(app) as client:
            await sign_in(client, "alice")
            from tests.operations_support import ORIGIN, csrf, mutation

            headers = mutation(await csrf(client), ORIGIN)
            body = {"default": "viewer", "users": [{"username": "alice", "role": "operator"}]}
            lan = mutation(await csrf(client), "http://192.168.1.20:5173")
            refused = await client.put("/api/console-roles", json=body, headers=lan)
            assert refused.status_code == 403
            assert roles.read() == ("operator", {})
            saved = await client.put("/api/console-roles", json=body, headers=headers)
            assert saved.status_code == 200 and saved.json()["default"] == "viewer"
            assert roles.read() == ("viewer", {"alice": "operator"})
            events = (await client.get("/api/activity?area=settings")).json()["events"]
            assert [e["action"] for e in events] == ["console_roles"]

    run(scenario())
