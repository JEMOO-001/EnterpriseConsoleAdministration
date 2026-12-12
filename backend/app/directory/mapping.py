"""Strict translation of Portal directory JSON into allowlisted contracts.

Required fields that are missing or malformed fail the response; optional facts that are
absent or of an unexpected type stay None (unknown) and are never replaced by invented values.
"""

import re

from app.clients.sharing import SharingError, scalar_text
from app.directory.models import GroupMember, GroupOwner, PortalGroup, PortalRole, PortalUser, Visibility
from app.directory.query import MAX_USERNAME

MAX_GROUPS = 100
MAX_PRIVILEGES = 256
MAX_LABEL = 1024
MAX_IDENTIFIER = 128
MAX_PRIVILEGE_NAME = 256
MAX_DISPLAY = 256
MAX_TEXT = 2048
JS_DATE_LIMIT_MS = 8_640_000_000_000_000
MAX_SAFE_INTEGER = 2**53 - 1  # JavaScript Number.MAX_SAFE_INTEGER; larger values lose exactness.
GROUP_ID = re.compile(r"[a-fA-F0-9]{32}")


def malformed(subject: str) -> SharingError:
    return SharingError("INVALID_RESPONSE", f"Portal returned malformed {subject}.")


def _required(raw: dict, field: str, limit: int, subject: str) -> str:
    value = raw.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not scalar_text(value):
        raise malformed(subject)
    return value


def _identifier(value: object, limit: int = MAX_IDENTIFIER) -> str | None:
    """Optional identifiers are exact or unknown; they are never shortened."""
    return value if isinstance(value, str) and 0 < len(value) <= limit and scalar_text(value) else None


def _display(value: object, limit: int) -> str | None:
    """Optional display text; overlong text is visibly cut rather than dropped."""
    if not isinstance(value, str) or not value.strip() or not scalar_text(value):
        return None
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _timestamp(value: object) -> int | None:
    """Epoch milliseconds a JavaScript Date can hold; -1 and other sentinels mean not reported."""
    return value if type(value) is int and 0 <= value <= JS_DATE_LIMIT_MS else None


def _flag(value: object) -> bool | None:
    return value if type(value) is bool else None


def _visibility(value: object) -> Visibility:
    return value if value in ("private", "org", "public") else "unknown"


def page_rows(body: dict, key: str, start: int, num: int, subject: str) -> tuple[list[dict], int, int]:
    """Validate one documented page; a malformed page is never reported as an empty result.

    Counts are exact integers a browser can hold (floats, booleans, and non-finite values fail).
    A nextStart beyond the Console's start limit stays valid; the UI treats it as the end of paging.
    """
    rows, total, next_start = body.get(key), body.get("total"), body.get("nextStart")
    if not isinstance(rows, list) or type(total) is not int or type(next_start) is not int:
        raise malformed(subject)
    reported_start = body.get("start", start)
    if (
        not 0 <= total <= MAX_SAFE_INTEGER
        or total < len(rows)
        or len(rows) > num
        or (next_start != -1 and not start < next_start <= MAX_SAFE_INTEGER)
        or (not rows and next_start != -1)
        or type(reported_start) is not int
        or reported_start != start
        or any(not isinstance(row, dict) for row in rows)
    ):
        raise malformed(subject)
    return rows, total, next_start


def bounded_list(raw: dict, field: str, limit: int, subject: str) -> tuple[list | None, bool]:
    """Omitted or null means not reported (None); an explicit [] stays an empty list."""
    values = raw.get(field)
    if values is None:
        return None, False
    if not isinstance(values, list):
        raise malformed(subject)
    return values[:limit], len(values) > limit


def privilege_list(raw: dict, subject: str) -> tuple[list[str] | None, bool]:
    privileges, truncated = bounded_list(raw, "privileges", MAX_PRIVILEGES, subject)
    if privileges is not None and any(
        not isinstance(name, str) or not 0 < len(name) <= MAX_PRIVILEGE_NAME or not scalar_text(name)
        for name in privileges
    ):
        raise malformed(subject)
    return privileges, truncated


def parse_user(raw: dict) -> PortalUser:
    return PortalUser(
        username=_required(raw, "username", MAX_USERNAME, "user metadata"),
        full_name=_display(raw.get("fullName"), MAX_DISPLAY),
        role=_identifier(raw.get("role")),
        role_id=_identifier(raw.get("roleId")),
        access=_visibility(raw.get("access")),
        provider=_identifier(raw.get("provider")),
        disabled=_flag(raw.get("disabled")),
        last_login_ms=_timestamp(raw.get("lastLogin")),
        created_ms=_timestamp(raw.get("created")),
        org_id=_identifier(raw.get("orgId")),
        user_type=_identifier(raw.get("userLicenseTypeId")),
    )


def parse_group(raw: object) -> PortalGroup:
    if not isinstance(raw, dict):
        raise malformed("group metadata")
    group_id = raw.get("id")
    if not isinstance(group_id, str) or not GROUP_ID.fullmatch(group_id):
        raise malformed("group metadata")
    member_count = raw.get("memberCount")
    return PortalGroup(
        id=group_id.lower(),
        title=_required(raw, "title", MAX_LABEL, "group metadata"),
        owner=_required(raw, "owner", MAX_USERNAME, "group metadata"),
        access=_visibility(raw.get("access")),
        snippet=_display(raw.get("snippet"), MAX_TEXT),
        org_id=_identifier(raw.get("orgId")),
        created_ms=_timestamp(raw.get("created")),
        modified_ms=_timestamp(raw.get("modified")),
        is_invitation_only=_flag(raw.get("isInvitationOnly")),
        is_view_only=_flag(raw.get("isViewOnly")),
        member_count=member_count if type(member_count) is int and member_count >= 0 else None,
    )


def membership_type(raw: dict, username: str) -> str:
    """A profile's group userMembership may describe the caller rather than the inspected user,
    so a membership type is used only when it names the inspected username."""
    membership = raw.get("userMembership")
    if not isinstance(membership, dict):
        return "unknown"
    subject, kind = membership.get("username"), membership.get("memberType")
    if (
        isinstance(subject, str)
        and subject.casefold() == username.casefold()
        and kind in ("owner", "admin", "member", "none")
    ):
        return kind
    return "unknown"


def parse_member(raw: dict) -> GroupMember:
    kind = raw.get("memberType")
    return GroupMember(
        username=_required(raw, "username", MAX_USERNAME, "group members"),
        full_name=_display(raw.get("fullName"), MAX_DISPLAY),
        member_type=kind if kind in ("admin", "member") else "unknown",
        joined_ms=_timestamp(raw.get("joined")),
    )


def parse_owner(body: dict) -> GroupOwner | None:
    owner = body.get("owner")
    if owner is None:
        return None
    if not isinstance(owner, dict):
        raise malformed("group owner")
    return GroupOwner(
        username=_required(owner, "username", MAX_USERNAME, "group owner"),
        full_name=_display(owner.get("fullName"), MAX_DISPLAY),
    )


def parse_role(raw: dict) -> PortalRole:
    privileges, truncated = privilege_list(raw, "role privileges")
    return PortalRole(
        id=_required(raw, "id", MAX_IDENTIFIER, "role metadata"),
        name=_required(raw, "name", MAX_LABEL, "role metadata"),
        description=_display(raw.get("description"), MAX_TEXT),
        privileges=privileges,
        privileges_truncated=truncated,
        created_ms=_timestamp(raw.get("created")),
        modified_ms=_timestamp(raw.get("modified")),
    )
