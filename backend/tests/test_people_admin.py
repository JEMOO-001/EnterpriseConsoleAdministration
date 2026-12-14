"""Plans and changes for members: validation, preview match, switch, transfer-before-delete. Sample data only."""

import asyncio
from collections.abc import Coroutine, Iterable
from types import SimpleNamespace
from typing import Any

import pytest

from app.clients.sharing import SharingError
from app.people import rules
from app.people.service import Change, PeopleAdmin, token_for

ROLES = {**rules.DEFAULT_ROLES, "mowPBsNMfxNNGF1N": "Web Tool Publisher"}
CSV = (
    "Email,Role,User Type,First Name,Last Name,Username,Password\n"
    "a@example.org,Viewer,Viewer,A,One,UserViewer,Passw0rd!x\n"
    "b@example.org,Creator,DataEditor,B,Two,UserEditor,Passw0rd!x\n"
)


class FakeClient:
    def __init__(self, fail: Iterable[str] = ()) -> None:
        self.calls, self.fail = [], set(fail)

    async def portal_member_post(
        self, segments: tuple[str, ...], template: str, form: dict[str, str]
    ) -> SimpleNamespace:
        self.calls.append((segments, dict(form)))
        if segments[-1] in self.fail:
            raise SharingError("ARCGIS_ERROR", "refused", 502)
        return SimpleNamespace(body={"success": True})


class FakeDirectoryClient:
    def __init__(self, items: Iterable[str] = (), groups: Iterable[str] = ()) -> None:
        self.items, self.groups = list(items), list(groups)

    async def org_users(self, start: int, num: int) -> dict[str, Any]:
        return {"users": [], "nextStart": -1}

    async def user_content(self, username: str, folder: str | None, start: int, num: int) -> dict[str, Any]:
        return {
            "items": [{"id": i} for i in self.items] if folder is None else [],
            "folders": [],
            "nextStart": -1,
        }

    async def groups_owned_by(self, username: str, start: int, num: int) -> dict[str, Any]:
        return {"results": [{"id": g, "owner": username} for g in self.groups], "nextStart": -1}


class FakeDirectory:
    def __init__(self, **owned: Iterable[str]) -> None:
        self._client = FakeDirectoryClient(**owned)

    async def roles(self, start: int, num: int) -> SimpleNamespace:
        roles = [SimpleNamespace(id=k, name=v) for k, v in ROLES.items()]
        return SimpleNamespace(roles=roles, next_start=-1)

    async def user_detail(self, username: str) -> SimpleNamespace:
        return SimpleNamespace(
            user=SimpleNamespace(role="org_user", role_id=None, user_type=self.user_type, disabled=False)
        )

    user_type = "viewerUT"


def admin(
    enabled: bool = True, fail: Iterable[str] = (), **owned: Iterable[str]
) -> tuple[PeopleAdmin, FakeClient]:
    client = FakeClient(fail)
    return PeopleAdmin(client, FakeDirectory(**owned), lambda: None, lambda: enabled), client


def run[T](coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


def test_csv_swapped_columns_are_detected_and_password_rule_applies() -> None:
    rows = rules.parse_csv(CSV, ROLES)
    assert rows[0].role == "iAAAAAAAAAAAAAAA" and rows[0].user_type == "viewerUT" and not rows[0].errors
    assert rows[1].role == "iBBBBBBBBBBBBBBB" and rows[1].user_type == "creatorUT"
    assert rows[1].notes and not rows[1].errors
    weak = rules.parse_csv(CSV.replace("Passw0rd!x", "PasswordTest"), ROLES)
    assert any("Password" in e for e in weak[0].errors)


def test_viewer_type_cannot_take_publisher_role() -> None:
    row = rules.Row("A", "B", "a@b.co", "someuser1", "Passw0rd1", "org_publisher", "viewerUT")
    assert rules.validate_row(row, ROLES).errors


def test_apply_needs_switch_confirm_and_matching_preview() -> None:
    change = Change(op="disable", username="someone")
    service, client = admin(enabled=False)
    token = token_for(change)
    for _kwargs, code in (({}, "WRITES_OFF"),):
        with pytest.raises(SharingError) as caught:
            run(service.apply(change, token, True))
        assert caught.value.code == code
    service, client = admin()
    with pytest.raises(SharingError):
        run(service.apply(change, token, False))
    with pytest.raises(SharingError):
        run(service.apply(Change(op="disable", username="other"), token, True))
    assert client.calls == []
    result = run(service.apply(change, token, True))
    assert (
        client.calls and len(result.failed) == 1
    )  # fake Portal keeps the account active, so no success is shown
    assert client.calls[0][0] == ("sharing", "rest", "community", "users", "someone", "disable")


def test_create_user_form_matches_esri_parameters() -> None:
    change = Change(
        op="create_user",
        first_name="A",
        last_name="B",
        email="a@b.co",
        username="someuser1",
        password="Passw0rd1",
        role="iBBBBBBBBBBBBBBB",
        user_type="editorUT",
    )
    service, client = admin()
    plan = run(service.preview(change))
    assert plan.ok and plan.token
    run(service.apply(change, plan.token, True))
    segments, form = client.calls[0]
    assert segments == ("portaladmin", "security", "users", "createUser")
    assert (
        form["userLicenseTypeId"] == "editorUT"
        and form["firstname"] == "A"
        and form["role"] == "iBBBBBBBBBBBBBBB"
    )
    assert "Passw0rd1" not in plan.model_dump_json()


def test_import_preview_flags_all_rows_and_refuses_bad_rows() -> None:
    service, client = admin()
    plan = run(service.preview(Change(op="import_users", csv_text=CSV.replace("Passw0rd!x", "short"))))
    assert not plan.ok and len(plan.rows) == 2
    with pytest.raises(SharingError):
        run(service.apply(Change(op="import_users", csv_text=CSV.replace("Passw0rd!x", "short")), "x", True))
    assert client.calls == []
    good = Change(op="import_users", csv_text=CSV)
    plan = run(service.preview(good))
    assert plan.ok
    run(service.apply(good, plan.token, True))
    assert len(client.calls) == 2


def test_delete_requires_transfer_when_user_owns_things_and_moves_before_delete() -> None:
    service, client = admin(items=["a" * 32, "b" * 32], groups=["g" * 32])
    plan = run(service.preview(Change(op="delete_user", username="leaver")))
    assert not plan.ok
    change = Change(op="delete_user", username="leaver", transfer_to="stayer")
    plan = run(service.preview(change))
    assert plan.ok
    run(service.apply(change, plan.token, True))
    last = [call[0][-1] for call in client.calls]
    assert last == ["reassign", "reassign", "reassign", "delete"]


def test_delete_not_run_when_a_move_fails() -> None:
    service, client = admin(fail=("reassign",), items=["a" * 32])
    change = Change(op="delete_user", username="leaver", transfer_to="stayer")
    plan = run(service.preview(change))
    result = run(service.apply(change, plan.token, True))
    assert result.failed and all(call[0][-1] != "delete" for call in client.calls)


def test_delete_without_owned_things_deletes_directly() -> None:
    service, client = admin()
    change = Change(op="delete_user", username="plain")
    plan = run(service.preview(change))
    assert plan.ok
    run(service.apply(change, plan.token, True))
    assert [c[0][-1] for c in client.calls] == ["delete"]


def test_role_must_fit_the_current_user_type() -> None:
    plan = run(admin()[0].preview(Change(op="change_role", username="TestUser", role="iBBBBBBBBBBBBBBB")))
    assert not plan.ok and "cannot be used" in plan.errors[0]


def test_success_is_never_shown_unless_portal_reports_the_change() -> None:
    pa, client = admin()
    pa._directory.user_type = "creatorUT"
    change = Change(op="change_role", username="TestUser", role="iBBBBBBBBBBBBBBB")
    result = run(pa.apply(change, token_for(change), True))
    # The fake Portal says success but still reports the old role: must be a failure.
    assert result.done == [] and "not applied" in result.failed[0]


def test_disable_reports_what_portal_holds() -> None:
    pa, _ = admin()
    change = Change(op="disable", username="TestUser")
    result = run(pa.apply(change, token_for(change), True))
    assert result.done == [] and "still reports the account as active" in result.failed[0]


def test_combined_type_and_role_preview_and_order() -> None:
    pa, client = admin()
    change = Change(op="change_role", username="TestUser", role="iBBBBBBBBBBBBBBB", user_type="creatorUT")
    plan = run(pa.preview(change))
    assert (
        plan.ok and plan.before.startswith("TestUser is Viewer / ") and "Creator / Data Editor" in plan.after
    )
    assert "updateUserLicenseType" in plan.steps[0].path and plan.steps[1].path.endswith("updateUserRole")
    result = run(pa.apply(change, token_for(change), True))
    assert [c[0][-1] for c in client.calls[:2]] == [
        "updateUserLicenseType",
        "updateUserRole",
    ] or client.calls[0][0][-1] == "updateUserLicenseType"
    assert result.failed  # fake Portal never changes, so the re-read must not claim success


G1 = "a" * 32


class GroupDirectory(FakeDirectory):
    def __init__(self) -> None:
        super().__init__()
        self.group = {"title": "Old", "access": "private", "owner": "alice", "isInvitationOnly": False}
        self._client.group = self._group

    async def _group(self, gid: str) -> dict[str, Any]:
        return dict(self.group)

    async def group_members(self, gid: str, start: int, num: int) -> SimpleNamespace:
        return SimpleNamespace(
            owner=SimpleNamespace(username="alice"),
            members=[SimpleNamespace(username="bob", member_type="member")],
            next_start=-1,
        )


def group_admin() -> tuple[PeopleAdmin, FakeClient]:
    client = FakeClient()
    return PeopleAdmin(client, GroupDirectory(), lambda: None, lambda: True), client


def test_group_update_preview_lists_only_real_differences() -> None:
    pa, _ = group_admin()
    plan = run(pa.preview(Change(op="group_update", group_id=G1, title="New", access="private")))
    assert plan.ok and plan.before == "Title: Old" and plan.after == "Title: New"
    nothing = run(pa.preview(Change(op="group_update", group_id=G1, title="Old")))
    assert not nothing.ok


def test_group_owner_cannot_be_removed_and_apply_is_verified() -> None:
    pa, client = group_admin()
    plan = run(pa.preview(Change(op="group_remove", group_id=G1, usernames=["alice"])))
    assert not plan.ok
    change = Change(op="group_update", group_id=G1, title="New")
    result = run(pa.apply(change, token_for(change), True))
    assert result.failed and not result.done  # fake Portal keeps the old title: no success is shown
    change = Change(op="group_owner", group_id=G1, transfer_to="bob")
    assert run(pa.preview(change)).ok


class RoleDirectory(FakeDirectory):
    def __init__(self) -> None:
        super().__init__()
        self.roles_list = [
            SimpleNamespace(id="custom1", name="Field", description="d", privileges=["a:b:c"]),
            SimpleNamespace(
                id="org_admin", name="Administrator", description="", privileges=["a:b:c", "a:b:d"]
            ),
        ]

    async def roles(self, start: int, num: int) -> SimpleNamespace:
        return SimpleNamespace(roles=self.roles_list, next_start=-1)


def role_admin(members: Iterable[str] = ()) -> PeopleAdmin:
    d = RoleDirectory()

    async def org_users(start: int, num: int) -> dict[str, Any]:
        return {"users": [{"username": m, "roleId": "custom1"} for m in members], "nextStart": -1}

    d._client.org_users = org_users
    return PeopleAdmin(FakeClient(), d, lambda: None, lambda: True)


def test_built_in_roles_are_read_only_and_delete_needs_no_members() -> None:
    pa = role_admin(members=["bob"])
    assert "read-only" in run(pa.preview(Change(op="role_update", role_id="org_admin", title="x"))).errors[0]
    assert "still have this role" in run(pa.preview(Change(op="role_delete", role_id="custom1"))).errors[0]
    assert run(role_admin().preview(Change(op="role_delete", role_id="custom1"))).ok


def test_role_update_is_verified_against_portal() -> None:
    pa = role_admin()
    change = Change(
        op="role_update", role_id="custom1", title="New name", description="d", privileges=["a:b:c"]
    )
    result = run(pa.apply(change, token_for(change), True))
    assert result.failed and not result.done  # fake Portal never renames, so no success is shown
