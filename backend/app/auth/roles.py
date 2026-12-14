"""Console roles: who may change things through this Console, kept on this machine.

Two roles, matched to the signed-in Portal username:

* ``operator`` can do everything the Console's own switches and grants allow.
* ``viewer`` can look at everything but cannot start any change, not even a preview.

A username that is not listed gets the ``default`` role. The default is ``operator`` so an
install that never opens this page behaves as before. The file is only ever written from the
machine running the Console (see app.api.roles), so a colleague cannot promote themselves.
This is not a substitute for Portal's own roles: a Portal action still runs as the signed-in
person and Portal decides what that person may do.
"""

import json
from pathlib import Path
from typing import Literal

from app.core.app_settings_file import APP_SETTINGS_FILE

Role = Literal["viewer", "operator"]
ROLES: tuple[str, ...] = ("viewer", "operator")
ROLES_FILE: Path = APP_SETTINGS_FILE.with_name("console-roles.json")
MAX_LISTED = 200


def _clean(raw: object) -> tuple[str, dict[str, str]]:
    if not isinstance(raw, dict):
        return "operator", {}
    default = raw.get("default") if raw.get("default") in ROLES else "operator"
    users = raw.get("users")
    listed: dict[str, str] = {}
    if isinstance(users, dict):
        for name, role in users.items():
            if isinstance(name, str) and 0 < len(name) <= 128 and role in ROLES and len(listed) < MAX_LISTED:
                listed[name] = role
    return default, listed


def read(path: Path | None = None) -> tuple[str, dict[str, str]]:
    """(default role, listed users). A missing or damaged file means everyone is an operator."""
    try:
        return _clean(json.loads((path or ROLES_FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return "operator", {}


def role_of(username: str, path: Path | None = None) -> Role:
    default, users = read(path)
    return users.get(username, default)  # type: ignore[return-value]


def write(default: str, users: dict[str, str], path: Path | None = None) -> None:
    clean_default, clean_users = _clean({"default": default, "users": users})
    target = path or ROLES_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"default": clean_default, "users": clean_users}), encoding="utf-8")
    temporary.replace(target)
