"""Pure rules for adding and changing members (no network).

Sources (ArcGIS Enterprise 11.4): Portal Administrator API "Create User"
(portaladmin/security/users/createUser: username, password, firstname, lastname,
email, role, userLicenseTypeId) and the Portal help "Add members to your portal"
(CSV header: Email, Role, User Type, First Name, Last Name, Username, Password).
"""

import csv
import io
import re
from dataclasses import dataclass, field

# Display name -> user type id. Partner types were retired in 11.4 and are not offered.
USER_TYPES: dict[str, str] = {
    "Viewer": "viewerUT",
    "Contributor": "editorUT",
    "Mobile Worker": "fieldWorkerUT",
    "Creator": "creatorUT",
    "Professional": "GISProfessionalStdUT",
    "Professional Plus": "GISProfessionalAdvUT",
}
USER_TYPE_ALIASES = {
    "dataeditor": None,
    "editor": "editorUT",
    "fieldworker": "fieldWorkerUT",
    "mobileworker": "fieldWorkerUT",
}

DEFAULT_ROLES: dict[str, str] = {
    "org_admin": "Administrator",
    "org_publisher": "Publisher",
    "org_user": "User",
    "iBBBBBBBBBBBBBBB": "Data Editor",
    "iAAAAAAAAAAAAAAA": "Viewer",
}
# Default roles allowed per user type. Custom roles are not filtered here: Portal decides.
_ALL = set(DEFAULT_ROLES)
ALLOWED_DEFAULT_ROLES: dict[str, set[str]] = {
    "viewerUT": {"iAAAAAAAAAAAAAAA"},
    "editorUT": {"iAAAAAAAAAAAAAAA", "iBBBBBBBBBBBBBBB"},
    "fieldWorkerUT": {"iAAAAAAAAAAAAAAA", "iBBBBBBBBBBBBBBB"},
    "creatorUT": _ALL,
    "GISProfessionalStdUT": _ALL,
    "GISProfessionalAdvUT": _ALL,
}

USERNAME = re.compile(r"[A-Za-z0-9@._-]{6,24}")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
HEADER = ["Email", "Role", "User Type", "First Name", "Last Name", "Username", "Password"]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


@dataclass
class Row:
    first_name: str = ""
    last_name: str = ""
    email: str = ""
    username: str = ""
    password: str = ""
    role: str = ""  # role id
    user_type: str = ""  # user type id
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def resolve_role(value: str, roles: dict[str, str]) -> str | None:
    """Role id from an id or a name (case and spaces ignored). roles maps id -> name."""
    wanted = _norm(value)
    if not wanted:
        return None
    for role_id, name in roles.items():
        if wanted in (_norm(role_id), _norm(name)):
            return role_id
    return None


def resolve_user_type(value: str) -> str | None:
    wanted = _norm(value)
    for name, type_id in USER_TYPES.items():
        if wanted in (_norm(name), _norm(type_id)):
            return type_id
    alias = USER_TYPE_ALIASES.get(wanted)
    return alias


def validate_row(row: Row, roles: dict[str, str]) -> Row:
    row.errors = []
    for label, value in (
        ("First name", row.first_name),
        ("Last name", row.last_name),
        ("Email", row.email),
        ("Username", row.username),
        ("Password", row.password),
        ("Role", row.role),
        ("User type", row.user_type),
    ):
        if not str(value).strip():
            row.errors.append(f"{label} is required.")
    if row.email and not EMAIL.fullmatch(row.email.strip()):
        row.errors.append("Email is not valid.")
    if row.username and not USERNAME.fullmatch(row.username.strip()):
        row.errors.append("Username must be 6 to 24 characters: letters, digits, @ . _ -")
    if row.password and (
        len(row.password) < 8
        or not re.search(r"\d", row.password)
        or not re.search(r"[A-Za-z]", row.password)
    ):
        row.errors.append("Password needs 8 or more characters with a letter and a digit.")
    if row.role and row.role not in roles:
        row.errors.append("Role is not one of this Portal's roles.")
    if row.user_type and row.user_type not in USER_TYPES.values():
        row.errors.append("User type is not available.")
    if (
        row.role in DEFAULT_ROLES
        and row.user_type in ALLOWED_DEFAULT_ROLES
        and row.role not in ALLOWED_DEFAULT_ROLES[row.user_type]
    ):
        row.errors.append(f"{roles.get(row.role, row.role)} cannot be used with this user type.")
    return row


def allowed_roles(user_type: str, roles: dict[str, str]) -> list[str]:
    """Role ids offered for a user type: the default roles it allows plus every custom role."""
    allowed = ALLOWED_DEFAULT_ROLES.get(user_type, set())
    return [rid for rid in roles if rid not in DEFAULT_ROLES or rid in allowed]


def parse_csv(text: str, roles: dict[str, str]) -> list[Row]:
    """Parse Portal's CSV layout, then resolve names to ids. Never runs anything."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    lines = [line for line in reader if any(cell.strip() for cell in line)]
    if not lines:
        raise ValueError("The file is empty.")
    header = [cell.strip() for cell in lines[0]]
    if [_norm(h) for h in header] != [_norm(h) for h in HEADER]:
        raise ValueError("The first line must be: " + ",".join(HEADER))
    if len(lines) - 1 > 200:
        raise ValueError(
            "Up to 200 members per file here. Split the file, or use Portal's CreateUsers utility."
        )
    rows: list[Row] = []
    for line in lines[1:]:
        cells = [cell.strip() for cell in line] + [""] * (7 - len(line))
        email, role_text, type_text, first, last, username, password = cells[:7]
        row = Row(first_name=first, last_name=last, email=email, username=username, password=password)
        role_id, type_id = resolve_role(role_text, roles), resolve_user_type(type_text)
        swapped_role, swapped_type = resolve_role(type_text, roles), resolve_user_type(role_text)
        if (role_id is None or type_id is None) and swapped_role and swapped_type:
            # Esri: Creator/Viewer are user types, Data Editor/Publisher are roles. Columns look swapped.
            row.role, row.user_type = swapped_role, swapped_type
            row.notes.append(
                f'"{role_text}" is a user type and "{type_text}" is a role, so the two columns were read swapped.'
            )
        elif role_id is None and swapped_type is None and type_id is not None:
            row.user_type = type_id
            row.errors.append(f'Role "{role_text}" is not a role of this Portal.')
        else:
            row.role, row.user_type = role_id or "", type_id or ""
            if role_id is None:
                row.errors.append(f'Role "{role_text}" is not a role of this Portal.')
            if type_id is None:
                row.errors.append(f'User type "{type_text}" is not available.')
        rows.append(validate_row(row, roles))
        # keep earlier unresolved messages: validate_row reset errors, so re-add them
        if role_id is None and not row.role:
            row.errors.insert(0, f'Role "{role_text}" is not a role of this Portal.')
        if type_id is None and not row.user_type:
            row.errors.insert(0, f'User type "{type_text}" is not available.')
    seen: set[str] = set()
    for row in rows:
        key = row.username.casefold()
        if key and key in seen:
            row.errors.append("Username appears twice in the file.")
        seen.add(key)
    return rows
