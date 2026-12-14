"""Member administration. Every change is planned first (Before/After, exact calls),
then applied only when the writes switch is on, the caller confirms, and the request
is byte-for-byte the one that was previewed. Passwords are never stored, logged or returned."""

import hashlib
import hmac
import json
import re
import secrets
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from app.clients.sharing import SharingError
from app.people import default_privileges, rules

if TYPE_CHECKING:
    from app.directory.service import DirectoryService
    from app.inventory.client import InventoryClient

_SECRET = secrets.token_bytes(32)
# One Portal member call: (label, path segments, path template, form) -> succeeded.
RunStep = Callable[[str, tuple[str, ...], str, dict], Awaitable[bool]]
MAX_OWNED = 1000
# Refused before anything reached Portal: nothing changed, so nothing is recorded.
_REFUSED_BEFORE_PORTAL = frozenset({"WRITES_OFF", "NOT_CONFIRMED", "PREVIEW_MISMATCH", "INVALID"})
Op = Literal[
    "create_user",
    "import_users",
    "change_role",
    "add_to_group",
    "reset_password",
    "disable",
    "enable",
    "delete_user",
    "change_type",
    "group_create",
    "group_update",
    "group_remove",
    "group_member_type",
    "group_owner",
    "group_delete",
    "role_create",
    "role_update",
    "role_delete",
]


class Change(BaseModel):
    op: Op
    username: str = Field(default="", max_length=128)
    usernames: list[str] = Field(default_factory=list, max_length=100)
    group_id: str = Field(default="", max_length=64)
    role: str = Field(default="", max_length=64)
    user_type: str = Field(default="", max_length=40)
    first_name: str = Field(default="", max_length=100)
    last_name: str = Field(default="", max_length=100)
    email: str = Field(default="", max_length=254)
    password: str = Field(default="", max_length=128, repr=False)
    csv_text: str = Field(default="", max_length=400_000, repr=False)
    transfer_to: str = Field(default="", max_length=128)
    title: str = Field(default="", max_length=250)
    description: str = Field(default="", max_length=4000)
    snippet: str = Field(default="", max_length=250)
    tags: str = Field(default="", max_length=500)
    access: str = Field(default="", max_length=10)
    invitation_only: str = Field(default="", max_length=5)
    view_only: str = Field(default="", max_length=5)
    member_type: str = Field(default="", max_length=6)
    role_id: str = Field(default="", max_length=64)
    privileges: list[str] = Field(default_factory=list, max_length=400)


class Step(BaseModel):
    label: str
    method: str = "POST"
    path: str


class Preview(BaseModel):
    ok: bool
    errors: list[str]
    notes: list[str]
    before: str
    after: str
    steps: list[Step]
    rows: list[dict] = Field(default_factory=list)
    token: str = ""


class ApplyResult(BaseModel):
    done: list[str]
    failed: list[str]
    member: dict | None = None


class Ownership(BaseModel):
    items: int
    groups: int
    capped: bool


def token_for(change: Change) -> str:
    body = json.dumps(change.model_dump(), sort_keys=True, ensure_ascii=True).encode()
    return hmac.new(_SECRET, body, hashlib.sha256).hexdigest()


class PeopleAdmin:
    def __init__(
        self,
        client: "InventoryClient",
        directory: "DirectoryService",
        confirm: Callable[[], None],
        writes_enabled: Callable[[], bool],
        audit: "Callable[..., Awaitable[None]] | None" = None,
        actor: tuple[str, str] = ("", ""),
    ) -> None:
        self._client, self._directory = client, directory
        self._confirm, self._writes_enabled = confirm, writes_enabled
        self._audit, self._actor = audit, actor  # (portal, username) of the signed-in operator

    # ---- reads -------------------------------------------------------------------------
    async def roles(self) -> dict[str, str]:
        found: dict[str, str] = {}
        start = 1
        for _ in range(10):
            page = await self._directory.roles(start, 50)
            for role in page.roles:
                found[role.id] = role.name
            if page.next_start < 1:
                break
            start = page.next_start
        for role_id, name in rules.DEFAULT_ROLES.items():
            found.setdefault(role_id, name)
        return found

    async def options(self) -> dict:
        roles = await self.roles()
        return {
            "roles": [{"id": rid, "name": name} for rid, name in roles.items()],
            "user_types": [
                {"id": tid, "name": name, "role_ids": rules.allowed_roles(tid, roles)}
                for name, tid in rules.USER_TYPES.items()
            ],
            "writes_enabled": self._writes_enabled(),
        }

    async def ownership(self, username: str) -> Ownership:
        items, capped = len(await self._owned_item_ids(username)), False
        groups = len(await self._owned_group_ids(username))
        capped = items >= MAX_OWNED or groups >= MAX_OWNED
        return Ownership(items=items, groups=groups, capped=capped)

    async def _owned_item_ids(self, username: str) -> list[tuple[str, str | None]]:
        found: list[tuple[str, str | None]] = []
        client = self._directory._client
        folders: list[str | None] = [None]
        index = 0
        while index < len(folders) and len(found) < MAX_OWNED:
            folder, start = folders[index], 1
            index += 1
            for _ in range(20):
                body = await client.user_content(username, folder, start, 100)
                for item in body.get("items", []) or []:
                    if isinstance(item, dict) and isinstance(item.get("id"), str):
                        found.append((item["id"], folder))
                if folder is None and start == 1:
                    folders += [
                        f["id"] for f in body.get("folders", []) or [] if isinstance(f, dict) and f.get("id")
                    ]
                nxt = body.get("nextStart", -1)
                if not isinstance(nxt, int) or nxt < 1 or len(found) >= MAX_OWNED:
                    break
                start = nxt
        return found[:MAX_OWNED]

    async def _owned_group_ids(self, username: str) -> list[str]:
        found: list[str] = []
        start = 1
        for _ in range(20):
            body = await self._directory._client.groups_owned_by(username, start, 100)
            for group in body.get("results", []) or []:
                if (
                    isinstance(group, dict)
                    and group.get("owner") == username
                    and isinstance(group.get("id"), str)
                ):
                    found.append(group["id"])
            nxt = body.get("nextStart", -1)
            if not isinstance(nxt, int) or nxt < 1:
                break
            start = nxt
        return found[:MAX_OWNED]

    # ---- planning ----------------------------------------------------------------------
    async def preview(self, change: Change) -> Preview:
        roles = await self.roles()
        errors: list[str] = []
        notes: list[str] = []
        steps: list[Step] = []
        rows: list[dict] = []
        before = after = ""
        who = change.username.strip()
        if change.op in ("change_role", "reset_password", "disable", "enable", "delete_user") and not who:
            errors.append("Pick a person first.")
        if change.op == "create_user":
            row = rules.validate_row(self._row(change), roles)
            errors += row.errors
            before = "Account does not exist"
            after = f"{row.username} ({row.first_name} {row.last_name}) is created as {roles.get(row.role, row.role)} / {self._type_name(row.user_type)}. The password is set by you and never shown again."
            steps.append(Step(label="Create the account", path="portaladmin/security/users/createUser"))
        elif change.op == "import_users":
            try:
                parsed = rules.parse_csv(change.csv_text, roles)
            except ValueError as error:
                errors.append(str(error))
                parsed = []
            for row in parsed:
                rows.append(
                    {
                        "username": row.username,
                        "name": f"{row.first_name} {row.last_name}".strip(),
                        "email": row.email,
                        "role": roles.get(row.role, row.role),
                        "user_type": self._type_name(row.user_type),
                        "notes": row.notes,
                        "errors": row.errors,
                    }
                )
                errors += [f"{row.username or 'row'}: {e}" for e in row.errors]
                notes += [f"{row.username}: {n}" for n in row.notes]
            before = "None of these accounts exist yet"
            after = f"{len(parsed)} accounts are created, one by one."
            steps.append(
                Step(
                    label=f"Create {len(parsed)} accounts",
                    path="portaladmin/security/users/createUser (each)",
                )
            )
        elif change.op == "change_role":
            if change.role not in roles:
                errors.append("Pick a role from the list.")
            current = await self._current(who)
            cur_type = current.get("user_type")
            new_type = change.user_type or cur_type
            if change.user_type and change.user_type not in rules.USER_TYPES.values():
                errors.append("Pick a user type from the list.")
            if (
                new_type in rules.ALLOWED_DEFAULT_ROLES
                and change.role in roles
                and change.role not in rules.allowed_roles(new_type, roles)
            ):
                errors.append(
                    f"{roles.get(change.role, change.role)} cannot be used with the user type {self._type_name(new_type)}. Pick another role or user type."
                )
            cur_role = roles.get(
                current.get("role_id") or "",
                roles.get(current.get("role", ""), current.get("role") or "role not reported"),
            )
            cur_type_name = self._type_name(cur_type or "") if cur_type else "type not reported"
            before = f"{who} is {cur_type_name} / {cur_role}"
            type_changes = bool(change.user_type) and change.user_type != cur_type
            after = f"{who} becomes {self._type_name(new_type or '') if new_type else cur_type_name} / {roles.get(change.role, change.role)}. Groups stay."
            if type_changes:
                notes.append(
                    "The user type is changed first, then the role. Portal needs a free license of the new type."
                )
                steps.append(
                    Step(
                        label="1. Change the user type",
                        path="sharing/rest/portals/self/updateUserLicenseType (not in Esri's public reference; Portal's own Licenses page uses it)",
                    )
                )
            steps.append(
                Step(
                    label=("2. " if type_changes else "") + "Change the role",
                    path="sharing/rest/portals/self/updateUserRole",
                )
            )
        elif change.op == "change_type":
            current = await self._current(who)
            if change.user_type not in rules.USER_TYPES.values():
                errors.append("Pick a user type from the list.")
            cur_role = current.get("role_id") or current.get("role") or ""
            if (
                change.user_type in rules.ALLOWED_DEFAULT_ROLES
                and cur_role in rules.DEFAULT_ROLES
                and cur_role not in rules.allowed_roles(change.user_type, roles)
            ):
                errors.append(
                    f"The current role ({roles.get(cur_role, cur_role)}) does not fit this user type. Change the role first."
                )
            before = f"{who} is user type {self._type_name(current.get('user_type') or '') or 'not reported'}"
            after = f"{who} becomes user type {self._type_name(change.user_type)}. The role stays."
            notes.append(
                "Portal needs the current role to be compatible with the new user type, and a free license of that type."
            )
            steps.append(
                Step(
                    label="Change the user type",
                    path="sharing/rest/portals/self/updateUserLicenseType (not in Esri's public reference; used by Portal itself)",
                )
            )
        elif change.op.startswith("role_"):
            await self._plan_role(change, errors, notes, steps)
            before, after = self._group_text["before"], self._group_text["after"]
        elif change.op.startswith("group_"):
            await self._plan_group(change, errors, notes, steps)
            before, after = self._group_text["before"], self._group_text["after"]
        elif change.op == "add_to_group":
            users = [u.strip() for u in (change.usernames or [who]) if u.strip()]
            if not users:
                errors.append("Pick at least one person.")
            if not change.group_id:
                errors.append("Pick a group.")
            before = f"{len(users)} people: not necessarily in this group"
            after = f"{', '.join(users)} are added to the group you picked. Other groups stay."
            steps.append(
                Step(label="Add to the group", path="sharing/rest/community/groups/{group}/addUsers")
            )
        elif change.op == "reset_password":
            if len(change.password) < 8:
                errors.append("The new password needs 8 or more characters.")
            before = f"{who} signs in with the current password"
            after = f"{who} gets the new password you typed. Tell them it; it is never shown again."
            steps.append(
                Step(label="Set the new password", path="sharing/rest/community/users/{user}/update")
            )
        elif change.op in ("disable", "enable"):
            word = "cannot sign in" if change.op == "disable" else "can sign in again"
            before = f"{who} is {'active' if change.op == 'disable' else 'disabled'}"
            after = f"{who} {word}. Items and groups stay."
            steps.append(
                Step(
                    label=change.op.capitalize() + " the account",
                    path="sharing/rest/community/users/{user}/" + change.op,
                )
            )
        elif change.op == "delete_user":
            owned = await self.ownership(who) if who else Ownership(items=0, groups=0, capped=False)
            before = f"{who} owns {owned.items} items and {owned.groups} groups"
            if owned.capped:
                errors.append("Too many items to move from here. Move them in Portal, then delete.")
            if (owned.items or owned.groups) and not change.transfer_to.strip():
                errors.append("This person owns items or groups. Pick who they go to first.")
            if change.transfer_to.strip().casefold() == who.casefold():
                errors.append("Pick someone else to receive them.")
            after = (
                f"{owned.items} items and {owned.groups} groups move to {change.transfer_to}, then {who} is deleted."
                if owned.items or owned.groups
                else f"{who} is deleted."
            )
            if owned.items or owned.groups:
                steps.append(
                    Step(
                        label="Move items and groups",
                        path="sharing/rest/content/users/{user}/items/{id}/reassign and community/groups/{id}/reassign",
                    )
                )
            steps.append(Step(label="Delete the account", path="sharing/rest/community/users/{user}/delete"))
        ok = not errors
        return Preview(
            ok=ok,
            errors=errors,
            notes=notes,
            before=before,
            after=after,
            steps=steps,
            rows=rows,
            token=token_for(change) if ok else "",
        )

    # ---- applying ----------------------------------------------------------------------
    async def apply(self, change: Change, token: str, confirmed: bool) -> ApplyResult:
        """Apply one previewed change and record how it ended in the Console activity log."""
        try:
            result = await self._apply(change, token, confirmed)
        except SharingError as error:
            if error.code not in _REFUSED_BEFORE_PORTAL:
                await self._record(change, "failed", error.message)
            raise
        if result.failed:
            await self._record(change, "partial" if result.done else "failed", "; ".join(result.failed))
        else:
            await self._record(change, "done", "; ".join(result.done))
        return result

    async def _record(self, change: Change, outcome: str, detail: str) -> None:
        if self._audit is None:
            return
        op = change.op
        await self._audit(
            portal=self._actor[0],
            actor=self._actor[1],
            area="groups" if op.startswith("group_") else "roles" if op.startswith("role_") else "people",
            action=op,
            target=self._target(change),
            outcome=outcome,
            detail=detail,
        )

    @staticmethod
    def _target(change: Change) -> str:
        """Names only: never a password or the body of an imported file."""
        if change.op == "import_users":
            lines = [line for line in change.csv_text.splitlines() if line.strip()]
            return f"{max(len(lines) - 1, 0)} users from CSV"
        if change.op.startswith("group_"):
            return change.title.strip() or change.group_id.strip() or change.username.strip()
        if change.op.startswith("role_"):
            return change.title.strip() or change.role_id.strip()
        return change.username.strip()

    async def _apply(self, change: Change, token: str, confirmed: bool) -> ApplyResult:
        if not self._writes_enabled():
            raise SharingError(
                "WRITES_OFF", "Changes to people are switched off. Switch them on in Settings first.", 403
            )
        if not confirmed:
            raise SharingError("NOT_CONFIRMED", "Tick the confirmation first.", 400)
        if not hmac.compare_digest(token_for(change), token):
            raise SharingError(
                "PREVIEW_MISMATCH", "This is not the change that was previewed. Preview it again.", 409
            )
        plan = await self.preview(change)
        if not plan.ok:
            raise SharingError("INVALID", "; ".join(plan.errors)[:300], 422)
        self._confirm()
        done: list[str] = []
        failed: list[str] = []
        roles = await self.roles()
        who = change.username.strip()

        last: dict = {}

        async def run(label: str, segments: tuple[str, ...], template: str, form: dict) -> bool:
            try:
                body = (await self._client.portal_member_post(segments, template, form)).body
            except SharingError as error:
                detail = ", ".join(
                    f"{name} {value}"
                    for name, value in (
                        ("code", error.code),
                        ("HTTP", getattr(error, "http_status", None)),
                        ("Portal code", getattr(error, "arcgis_code", None)),
                    )
                    if value is not None
                )
                failed.append(f"{label}: {error.message} ({detail})")
                return False
            last.clear()
            last.update(body)
            for key, word in (("notAdded", "add"), ("notRemoved", "remove"), ("notUpdated", "update")):
                missed = body.get(key)
                if isinstance(missed, list) and missed:
                    failed.append(
                        f"{label}: Portal did not {word} {len(missed)} of them ({', '.join(str(x) for x in missed[:5])})."
                    )
                    return False
            done.append(label)
            return True

        if change.op in ("create_user", "import_users"):
            rows = (
                [self._row(change)] if change.op == "create_user" else rules.parse_csv(change.csv_text, roles)
            )
            for row in rows:
                await run(
                    f"Created {row.username}",
                    ("portaladmin", "security", "users", "createUser"),
                    "portaladmin/security/users/createUser",
                    {
                        "username": row.username,
                        "password": row.password,
                        "firstname": row.first_name,
                        "lastname": row.last_name,
                        "email": row.email,
                        "role": row.role,
                        "userLicenseTypeId": row.user_type,
                        "provider": "arcgis",
                        "f": "json",
                    },
                )
        elif change.op == "change_role":
            before_state = await self._current(who)
            go = True
            if change.user_type and change.user_type != before_state.get("user_type"):
                go = await run(
                    f"User type of {who} changed",
                    ("sharing", "rest", "portals", "self", "updateUserLicenseType"),
                    "sharing/rest/portals/{id}/updateUserLicenseType",
                    {"users": who, "userLicenseType": change.user_type, "f": "json"},
                )
                if go:
                    now = await self._current(who)
                    if now.get("user_type") not in (change.user_type, None):
                        done.pop()
                        failed.append(
                            f"Step 1 (user type): Portal still reports {self._type_name(now.get('user_type') or '')}. The role was not changed."
                        )
                        go = False
                else:
                    failed.append("The role was not changed because the user type step failed.")
            if go:
                await run(
                    f"Role of {who} changed",
                    ("sharing", "rest", "portals", "self", "updateUserRole"),
                    "sharing/rest/portals/{id}/updateUserRole",
                    {"user": who, "role": change.role, "f": "json"},
                )
        elif change.op == "change_type":
            await run(
                f"User type of {who} changed",
                ("sharing", "rest", "portals", "self", "updateUserLicenseType"),
                "sharing/rest/portals/{id}/updateUserLicenseType",
                {"users": who, "userLicenseType": change.user_type, "f": "json"},
            )
        elif change.op.startswith("role_"):
            await self._apply_role(change, run, done, failed, last)
        elif change.op.startswith("group_"):
            await self._apply_group(change, run, done, failed)
        elif change.op == "add_to_group":
            users = [u.strip() for u in (change.usernames or [who]) if u.strip()]
            for index in range(0, len(users), 25):
                chunk = users[index : index + 25]
                await run(
                    f"Added {len(chunk)} to the group",
                    ("sharing", "rest", "community", "groups", change.group_id, "addUsers"),
                    "sharing/rest/community/groups/{groupId}/addUsers",
                    {"users": ",".join(chunk), "f": "json"},
                )
        elif change.op == "reset_password":
            await run(
                f"Password of {who} set",
                ("sharing", "rest", "community", "users", who, "update"),
                "sharing/rest/community/users/{userName}/update",
                {"password": change.password, "f": "json"},
            )
        elif change.op in ("disable", "enable"):
            await run(
                f"{who} {change.op}d",
                ("sharing", "rest", "community", "users", who, change.op),
                "sharing/rest/community/users/{userName}/" + change.op,
                {"f": "json"},
            )
        elif change.op == "delete_user":
            target = change.transfer_to.strip()
            moved_ok = True
            for item_id, _folder in await self._owned_item_ids(who):
                self._confirm()
                moved_ok &= await run(
                    f"Item {item_id[:8]} moved",
                    ("sharing", "rest", "content", "users", who, "items", item_id, "reassign"),
                    "sharing/rest/content/users/{userName}/items/{itemId}/reassign",
                    {"targetUsername": target, "targetFolderName": "/", "f": "json"},
                )
            for group_id in await self._owned_group_ids(who):
                self._confirm()
                moved_ok &= await run(
                    f"Group {group_id[:8]} moved",
                    ("sharing", "rest", "community", "groups", group_id, "reassign"),
                    "sharing/rest/community/groups/{groupId}/reassign",
                    {"targetUsername": target, "f": "json"},
                )
            if moved_ok:
                await run(
                    f"{who} deleted",
                    ("sharing", "rest", "community", "users", who, "delete"),
                    "sharing/rest/community/users/{userName}/delete",
                    {"f": "json"},
                )
            else:
                failed.append("The account was NOT deleted because some items or groups could not be moved.")
        member = None
        if change.op in ("change_role", "change_type", "disable", "enable") and who:
            # Re-read from Portal: report what Portal holds now, never what we asked for.
            try:
                member = await self._current(who)
            except SharingError:
                failed.append("Could not re-read the person from Portal to verify the change.")
            if member is not None:
                want = {
                    "change_role": (
                        lambda m: change.role in (m.get("role"), m.get("role_id")),
                        f"Portal still reports the role as {roles.get(member.get('role_id') or '', member.get('role') or 'not reported')}",
                    ),
                    "change_type": (
                        lambda m: m.get("user_type") == change.user_type or m.get("user_type") is None,
                        f"Portal still reports the user type as {self._type_name(member.get('user_type') or '')}",
                    ),
                    "disable": (
                        lambda m: m.get("disabled") is True,
                        "Portal still reports the account as active",
                    ),
                    "enable": (
                        lambda m: m.get("disabled") is not True,
                        "Portal still reports the account as disabled",
                    ),
                }[change.op]
                if done and not want[0](member):
                    if change.op == "change_role":
                        done[:] = [d for d in done if not d.startswith("Role of")]
                        failed.append("Step 2 (role): " + want[1] + ". The role was not applied.")
                    else:
                        done.clear()
                        failed.append(want[1] + ". The change was not applied.")
        return ApplyResult(done=done, failed=failed, member=member)

    # ---- helpers -----------------------------------------------------------------------
    @staticmethod
    def _row(change: Change) -> rules.Row:
        return rules.Row(
            first_name=change.first_name.strip(),
            last_name=change.last_name.strip(),
            email=change.email.strip(),
            username=change.username.strip(),
            password=change.password,
            role=change.role,
            user_type=change.user_type,
        )

    @staticmethod
    def _type_name(type_id: str) -> str:
        return next((name for name, tid in rules.USER_TYPES.items() if tid == type_id), type_id)

    async def _current(self, username: str) -> dict:
        """What Portal holds now. Prefers the organization members list (what Portal's own
        Members page shows) and falls back to the single-user record."""
        if not username:
            return {}
        detail = (await self._directory.user_detail(username)).user
        found = {
            "role": detail.role,
            "role_id": detail.role_id,
            "user_type": detail.user_type,
            "disabled": detail.disabled,
        }
        start = 1
        for _ in range(40):
            try:
                body = await self._directory._client.org_users(start, 100)
            except SharingError:
                break  # members list unavailable: keep the single-user record
            for row in body.get("users", []) or []:
                if isinstance(row, dict) and str(row.get("username", "")).lower() == username.lower():
                    for key, raw in (
                        ("role", "role"),
                        ("role_id", "roleId"),
                        ("user_type", "userLicenseTypeId"),
                    ):
                        if isinstance(row.get(raw), str) and row[raw]:
                            found[key] = row[raw]
                    if isinstance(row.get("disabled"), bool):
                        found["disabled"] = row["disabled"]
                    return found
            nxt = body.get("nextStart", -1)
            if not isinstance(nxt, int) or nxt < 1:
                break
            start = nxt
        return found

    async def member(self, username: str) -> dict:
        return await self._current(username.strip())

    # ---- groups ------------------------------------------------------------------------
    _group_text: dict = {}
    _ACCESS = ("private", "org", "public")

    async def group_state(self, group_id: str) -> dict:
        raw = await self._directory._client.group(group_id)
        if not isinstance(raw, dict):
            raise SharingError("INVALID_RESPONSE", "Portal returned malformed group metadata.")
        owner = raw.get("owner")
        return {
            "id": group_id,
            "title": raw.get("title") or "",
            "description": raw.get("description") or "",
            "snippet": raw.get("snippet") or "",
            "tags": ", ".join(t for t in raw.get("tags", []) if isinstance(t, str))
            if isinstance(raw.get("tags"), list)
            else "",
            "access": raw.get("access") or "",
            "invitation_only": bool(raw.get("isInvitationOnly")),
            "view_only": bool(raw.get("isViewOnly")),
            "owner": owner if isinstance(owner, str) else "",
            "protected": bool(raw.get("protected")),
        }

    async def group_people(self, group_id: str) -> dict:
        admins: list[str] = []
        members: list[str] = []
        owner = ""
        start = 1
        for _ in range(40):
            page = await self._directory.group_members(group_id, start, 100)
            if page.owner:
                owner = page.owner.username
            for m in page.members:
                (admins if m.member_type == "admin" else members).append(m.username)
            if page.next_start < 1:
                break
            start = page.next_start
        return {"owner": owner, "admins": admins, "members": members}

    async def _plan_group(
        self, change: Change, errors: list[str], notes: list[str], steps: list[Step]
    ) -> None:
        gid = change.group_id.strip()
        text = {"before": "", "after": ""}
        self._group_text = text
        users = [u.strip() for u in (change.usernames or []) if u.strip()]
        if change.op != "group_create":
            if not gid:
                errors.append("Pick a group.")
                return
            try:
                state = await self.group_state(gid)
            except SharingError:
                errors.append("Portal did not let this identity read that group.")
                return
        else:
            state = {}
        name = state.get("title") or gid
        if change.op == "group_create":
            if not change.title.strip():
                errors.append("A title is required.")
            if change.access not in self._ACCESS:
                errors.append("Pick who can see the group (private, organization, public).")
            text["before"] = "The group does not exist yet"
            text["after"] = (
                f'New group "{change.title.strip()}", visible to {change.access or "?"}. You become its owner.'
            )
            steps.append(Step(label="Create the group", path="sharing/rest/community/createGroup"))
        elif change.op == "group_update":
            diffs = []
            for label, key, new in (
                ("Title", "title", change.title),
                ("Description", "description", change.description),
                ("Summary", "snippet", change.snippet),
                ("Tags", "tags", change.tags),
                ("Access", "access", change.access),
            ):
                if new != "" and new != state.get(key):
                    diffs.append((label, state.get(key) or "empty", new))
            for label, key, new in (
                ("Invitation only", "invitation_only", change.invitation_only),
                ("View only", "view_only", change.view_only),
            ):
                if new in ("true", "false") and (new == "true") != state.get(key):
                    diffs.append((label, "yes" if state.get(key) else "no", "yes" if new == "true" else "no"))
            if change.access and change.access not in self._ACCESS:
                errors.append("Access must be private, org or public.")
            if "title" in [d[0].lower() for d in diffs] and not change.title.strip():
                errors.append("The title cannot be empty.")
            if not diffs:
                errors.append("Nothing is different from what Portal has now.")
            text["before"] = "; ".join(f"{a}: {b}" for a, b, _ in diffs) or name
            text["after"] = "; ".join(f"{a}: {c}" for a, _, c in diffs) or name
            steps.append(Step(label="Update the group", path="sharing/rest/community/groups/{group}/update"))
        elif change.op == "group_remove":
            if not users:
                errors.append("Pick at least one person.")
            if len(users) > 25:
                errors.append("Up to 25 people at a time.")
            if state.get("owner") in users:
                errors.append("The group owner cannot be removed. Change the owner first.")
            text["before"] = f"{', '.join(users)} are in {name}"
            text["after"] = f"{', '.join(users)} are removed from {name}. Their items stay with them."
            steps.append(
                Step(label="Remove from the group", path="sharing/rest/community/groups/{group}/removeUsers")
            )
        elif change.op == "group_member_type":
            if change.member_type not in ("admin", "member"):
                errors.append("Pick Member or Group manager.")
            if not users:
                errors.append("Pick at least one person.")
            if state.get("owner") in users:
                errors.append("The owner is always a group manager.")
            now = "group manager" if change.member_type == "member" else "member"
            text["before"] = f"{', '.join(users)}: {now}"
            text["after"] = (
                f"{', '.join(users)}: {'group manager' if change.member_type == 'admin' else 'member'}"
            )
            steps.append(
                Step(label="Change member access", path="sharing/rest/community/groups/{group}/updateUsers")
            )
        elif change.op == "group_owner":
            target = change.transfer_to.strip()
            if not target:
                errors.append("Pick the new owner.")
            if target == state.get("owner"):
                errors.append("That person already owns the group.")
            text["before"] = f"{name} is owned by {state.get('owner')}"
            text["after"] = f"{name} is owned by {target}."
            notes.append("The new owner must be a member of the organization and allowed to own groups.")
            steps.append(
                Step(label="Change the owner", path="sharing/rest/community/groups/{group}/reassign")
            )
        elif change.op == "group_delete":
            if state.get("protected"):
                errors.append("This group is protected. Turn off protection in Portal first.")
            text["before"] = f'Group "{name}" exists'
            text["after"] = (
                f'Group "{name}" is deleted. Items that were shared to it stay with their owners. This cannot be undone.'
            )
            steps.append(Step(label="Delete the group", path="sharing/rest/community/groups/{group}/delete"))

    async def _apply_group(self, change: Change, run: RunStep, done: list[str], failed: list[str]) -> None:
        gid = change.group_id.strip()
        base = ("sharing", "rest", "community", "groups", gid)
        users = [u.strip() for u in (change.usernames or []) if u.strip()]
        if change.op == "group_create":
            form = {"title": change.title.strip(), "access": change.access, "f": "json"}
            for key, value in (
                ("description", change.description),
                ("snippet", change.snippet),
                ("tags", change.tags),
            ):
                if value:
                    form[key] = value
            form["isInvitationOnly"] = "true" if change.invitation_only == "true" else "false"
            form["isViewOnly"] = "true" if change.view_only == "true" else "false"
            await run(
                f'Group "{change.title.strip()}" created',
                ("sharing", "rest", "community", "createGroup"),
                "sharing/rest/community/createGroup",
                form,
            )
            return
        before = await self.group_state(gid)
        if change.op == "group_update":
            form = {"f": "json", "clearEmptyFields": "false"}
            for key, raw, value in (
                ("title", "title", change.title),
                ("description", "description", change.description),
                ("snippet", "snippet", change.snippet),
                ("tags", "tags", change.tags),
                ("access", "access", change.access),
            ):
                if value != "" and value != before.get(key):
                    form[raw] = value
            if change.invitation_only in ("true", "false"):
                form["isInvitationOnly"] = change.invitation_only
            if change.view_only in ("true", "false"):
                form["isViewOnly"] = change.view_only
            if await run(
                "Group updated", base + ("update",), "sharing/rest/community/groups/{groupId}/update", form
            ):
                after = await self.group_state(gid)
                bad = [
                    k
                    for k, v in (
                        ("title", change.title),
                        ("description", change.description),
                        ("snippet", change.snippet),
                        ("access", change.access),
                    )
                    if v and after.get(k) != v
                ]
                for k, flag in (("invitation_only", change.invitation_only), ("view_only", change.view_only)):
                    if flag in ("true", "false") and after.get(k) != (flag == "true"):
                        bad.append(k)
                if bad:
                    done.clear()
                    failed.append(
                        "Portal still reports the old value for: "
                        + ", ".join(bad)
                        + ". The change was not applied."
                    )
        elif change.op == "group_remove":
            if await run(
                f"Removed {len(users)} from the group",
                base + ("removeUsers",),
                "sharing/rest/community/groups/{groupId}/removeUsers",
                {"users": ",".join(users), "f": "json"},
            ):
                people = await self.group_people(gid)
                still = [u for u in users if u in people["admins"] + people["members"]]
                if still:
                    done.clear()
                    failed.append("Portal still lists: " + ", ".join(still) + " in the group.")
        elif change.op == "group_member_type":
            key = "admins" if change.member_type == "admin" else "users"
            if await run(
                "Member access changed",
                base + ("updateUsers",),
                "sharing/rest/community/groups/{groupId}/updateUsers",
                {key: ",".join(users), "f": "json"},
            ):
                people = await self.group_people(gid)
                want = people["admins"] if change.member_type == "admin" else people["members"]
                wrong = [u for u in users if u not in want]
                if wrong:
                    done.clear()
                    failed.append(
                        "Portal still shows a different access for: "
                        + ", ".join(wrong)
                        + ". The change was not applied."
                    )
        elif change.op == "group_owner":
            target = change.transfer_to.strip()
            if await run(
                "Group owner changed",
                base + ("reassign",),
                "sharing/rest/community/groups/{groupId}/reassign",
                {"targetUsername": target, "f": "json"},
            ):
                after = await self.group_state(gid)
                if after.get("owner", "").lower() != target.lower():
                    done.clear()
                    failed.append(
                        f"Portal still reports {after.get('owner')} as the owner. The change was not applied."
                    )
        elif change.op == "group_delete":
            if await run(
                "Group deleted",
                base + ("delete",),
                "sharing/rest/community/groups/{groupId}/delete",
                {"f": "json"},
            ):
                try:
                    await self.group_state(gid)
                except SharingError:
                    return
                done.clear()
                failed.append("Portal still returns the group after the delete. It was not deleted.")

    # ---- roles -------------------------------------------------------------------------
    @staticmethod
    def is_builtin(role_id: str) -> bool:
        return role_id in rules.DEFAULT_ROLES or role_id.startswith("org_")

    async def _role_record(self, role_id: str) -> dict | None:
        start = 1
        listed = None
        for _ in range(10):
            page = await self._directory.roles(start, 50)
            for r in page.roles:
                if r.id == role_id:
                    listed = r
            if listed or page.next_start < 1:
                break
            start = page.next_start
        if listed is not None and listed.privileges is not None:
            return {
                "id": listed.id,
                "name": listed.name,
                "description": listed.description or "",
                "privileges": sorted(listed.privileges),
                "builtin": self.is_builtin(listed.id),
                "privileges_reported": True,
                "source": "portal",
            }
        # Portal's role list leaves out the built-in roles (Publisher, User, Administrator, ...) and
        # its per-role privileges resource is for custom roles. Order of trust: the signed-in member's own
        # role as Portal reports it, the per-role read, then Esri's documented default set.
        known = (listed.name if listed else None) or rules.DEFAULT_ROLES.get(role_id)
        if known is None and listed is None:
            return None
        base = {
            "id": role_id,
            "name": known or role_id,
            "description": (listed.description if listed else "") or "",
            "builtin": self.is_builtin(role_id),
        }
        found = await self._privileges_from_portal(role_id)
        if found is not None:
            return {**base, "privileges": sorted(found), "privileges_reported": True, "source": "portal"}
        if role_id in default_privileges.DEFAULT_SETS:
            return {
                **base,
                "privileges": default_privileges.DEFAULT_SETS[role_id],
                "privileges_reported": True,
                "source": "esri_default",
            }
        return {**base, "privileges": [], "privileges_reported": False, "source": "none"}

    async def _privileges_from_portal(self, role_id: str) -> list[str] | None:
        client = self._directory._client
        try:  # the signed-in member's own role, with its privileges, comes with the organization record
            me = (await client.organization()).get("user") or {}
            mine = me.get("privileges")
            if (
                isinstance(mine, list)
                and me.get("roleId", me.get("role")) == role_id
                and all(isinstance(n, str) for n in mine)
            ):
                return mine
        except (SharingError, AttributeError):
            pass
        try:
            raw = await client.role_privileges(role_id)
            names = raw.get("privileges") if isinstance(raw, dict) else None
            if isinstance(names, list) and names and all(isinstance(n, str) for n in names):
                return names
        except SharingError:
            pass
        return None

    async def role_members(self, role_id: str) -> list[str]:
        found: list[str] = []
        start = 1
        for _ in range(40):
            try:
                body = await self._directory._client.org_users(start, 100)
            except SharingError:
                break
            for row in body.get("users", []) or []:
                if isinstance(row, dict) and (row.get("roleId") == role_id or row.get("role") == role_id):
                    found.append(str(row.get("username")))
            nxt = body.get("nextStart", -1)
            if not isinstance(nxt, int) or nxt < 1:
                break
            start = nxt
        return found

    async def role_detail(self, role_id: str, members: bool = True) -> dict:
        record = await self._role_record(role_id)
        if record is None:
            raise SharingError(
                "NOT_VISIBLE",
                "Portal does not list a role with this id, so its privileges cannot be copied.",
                404,
            )
        record["members"] = await self.role_members(role_id) if members else []
        return record

    async def portal_version(self) -> tuple[int, int] | None:
        try:
            raw = await self._directory._client.organization()
            match = re.match(r"(\d+)\.(\d+)", str(raw.get("currentVersion", "")))
            return (int(match.group(1)), int(match.group(2))) if match else None
        except (SharingError, AttributeError):
            return None

    @staticmethod
    def introduced_in(label: str) -> tuple[int, int] | None | Literal["online"]:
        """Version of Enterprise that introduced a privilege, from Esri's wording; "online" = ArcGIS Online only."""
        if not label.startswith("Introduced"):
            return None
        match = re.search(r"Enterprise (\d+)\.(\d+)", label) or re.match(r"Introduced at (\d+)\.(\d+)", label)
        if match:
            return (int(match.group(1)), int(match.group(2)))
        return "online"

    async def privilege_catalog(self) -> list[dict]:
        """Privileges this Portal has. Taken from the Administrator role when Portal reports it (authoritative);
        otherwise from Esri's list, cut to the Portal's own version (11.4 if Portal does not say)."""
        import pathlib

        labels = json.loads(
            (pathlib.Path(__file__).parent / "privilege_labels.json").read_text(encoding="utf-8")
        )
        admin = await self._role_record("org_admin")
        reported = bool(admin and admin["privileges"] and admin.get("source") == "portal")
        names = set(admin["privileges"]) if reported else set()
        if not names:
            version = await self.portal_version() or (11, 4)
            for n, meta in labels.items():
                since = self.introduced_in(meta.get("label", ""))
                if since == "online" or (isinstance(since, tuple) and since > version):
                    continue
                names.add(n)
        return [
            {
                "id": n,
                "group": labels.get(n, {}).get("group") or n.split(":")[1] if n.count(":") > 1 else "Other",
                "label": labels.get(n, {}).get("label", ""),
            }
            for n in sorted(names)
        ]

    async def _plan_role(
        self, change: Change, errors: list[str], notes: list[str], steps: list[Step]
    ) -> None:
        text = {"before": "", "after": ""}
        self._group_text = text
        name, rid = change.title.strip(), change.role_id.strip()
        wanted = sorted(set(change.privileges))
        if change.op == "role_create":
            if not name or len(name) > 128:
                errors.append("A name up to 128 characters is required.")
            if len(change.description) > 250:
                errors.append("The description can be up to 250 characters.")
            text["before"] = "The role does not exist yet"
            text["after"] = f'New role "{name}" with {len(wanted)} privileges.'
            steps.append(Step(label="Create the role", path="sharing/rest/portals/self/createRole"))
            if wanted:
                steps.append(
                    Step(
                        label="Set its privileges",
                        path="sharing/rest/portals/self/roles/{role}/setPrivileges",
                    )
                )
            return
        record = await self._role_record(rid)
        if record is None:
            errors.append("Portal did not report that role.")
            return
        if record["builtin"]:
            errors.append("Built-in roles are read-only.")
            return
        if change.op == "role_update":
            diffs = []
            if name and name != record["name"]:
                diffs.append(("Name", record["name"], name))
            if change.description != record["description"]:
                diffs.append(("Description", record["description"] or "empty", change.description or "empty"))
            if record["privileges_reported"] and wanted != record["privileges"]:
                add, drop = (
                    sorted(set(wanted) - set(record["privileges"])),
                    sorted(set(record["privileges"]) - set(wanted)),
                )
                diffs.append(
                    (
                        "Privileges",
                        f"{len(record['privileges'])}",
                        f"{len(wanted)} (+{len(add)} added, -{len(drop)} removed)",
                    )
                )
                notes += [
                    f"Added: {', '.join(add[:8])}" if add else "",
                    f"Removed: {', '.join(drop[:8])}" if drop else "",
                ]
                notes[:] = [n for n in notes if n]
                steps.append(
                    Step(
                        label="Set the privileges",
                        path="sharing/rest/portals/self/roles/{role}/setPrivileges",
                    )
                )
            if not diffs:
                errors.append("Nothing is different from what Portal has now.")
            if name == "" and change.title != "":
                errors.append("The name cannot be empty.")
            steps.insert(
                0,
                Step(
                    label="Update name and description", path="sharing/rest/portals/self/roles/{role}/update"
                ),
            ) if any(d[0] != "Privileges" for d in diffs) else None
            text["before"] = "; ".join(f"{a}: {b}" for a, b, _ in diffs) or record["name"]
            text["after"] = "; ".join(f"{a}: {c}" for a, _, c in diffs) or record["name"]
        elif change.op == "role_delete":
            members = await self.role_members(rid)
            if members:
                errors.append(
                    f"{len(members)} people still have this role ({', '.join(members[:5])}). Change their role first."
                )
            text["before"] = f'Role "{record["name"]}" exists'
            text["after"] = f'Role "{record["name"]}" is deleted. This cannot be undone.'
            steps.append(Step(label="Delete the role", path="sharing/rest/portals/self/roles/{role}/delete"))

    async def _apply_role(
        self, change: Change, run: RunStep, done: list[str], failed: list[str], last: dict
    ) -> None:
        base = ("sharing", "rest", "portals", "self")
        name, rid = change.title.strip(), change.role_id.strip()
        wanted = sorted(set(change.privileges))

        def priv_form() -> dict[str, str]:
            return {"privileges": json.dumps({"privileges": wanted}), "f": "json"}

        if change.op == "role_create":
            if not await run(
                f'Role "{name}" created',
                base + ("createRole",),
                "sharing/rest/portals/{id}/createRole",
                {"name": name, "description": change.description, "f": "json"},
            ):
                return
            rid = str(last.get("id") or "")
            if not rid:
                failed.append("Portal did not return the new role's id, so privileges were not set.")
                return
            if wanted and not await run(
                "Privileges set",
                base + ("roles", rid, "setPrivileges"),
                "sharing/rest/portals/{id}/roles/{roleId}/setPrivileges",
                priv_form(),
            ):
                failed.append("The role exists but its privileges were not set. Open it and set them again.")
                return
            rec = await self._role_record(rid)
            if (
                rec is None
                or rec["name"] != name
                or (wanted and rec["privileges_reported"] and rec["privileges"] != wanted)
            ):
                done.clear()
                failed.append("Portal does not show the role as requested after creating it.")
            return
        before = await self._role_record(rid)
        if before is None:
            failed.append("Portal did not report that role.")
            return
        if change.op == "role_update":
            if (name and name != before["name"]) or change.description != before["description"]:
                if not await run(
                    "Name and description updated",
                    base + ("roles", rid, "update"),
                    "sharing/rest/portals/{id}/roles/{roleId}/update",
                    {"name": name or before["name"], "description": change.description, "f": "json"},
                ):
                    return
            if before["privileges_reported"] and wanted != before["privileges"]:
                if not await run(
                    "Privileges set",
                    base + ("roles", rid, "setPrivileges"),
                    "sharing/rest/portals/{id}/roles/{roleId}/setPrivileges",
                    priv_form(),
                ):
                    return
            after = await self._role_record(rid)
            bad = []
            if after is None:
                bad.append("role")
            else:
                if name and after["name"] != name:
                    bad.append("name")
                if after["description"] != change.description:
                    bad.append("description")
                if (
                    before["privileges_reported"]
                    and after["privileges_reported"]
                    and after["privileges"] != wanted
                ):
                    bad.append("privileges")
            if bad:
                done.clear()
                failed.append(
                    "Portal still reports the old value for: "
                    + ", ".join(bad)
                    + ". The change was not applied."
                )
        elif change.op == "role_delete":
            if await run(
                "Role deleted",
                base + ("roles", rid, "delete"),
                "sharing/rest/portals/{id}/roles/{roleId}/delete",
                {"f": "json"},
            ):
                if await self._role_record(rid) is not None:
                    done.clear()
                    failed.append("Portal still lists the role after the delete. It was not deleted.")
