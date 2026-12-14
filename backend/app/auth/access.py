"""What a signed-in person may use in the Console: their own Portal role and privileges.

Nothing here is a Console-side role list. Portal's answer at sign-in is the ceiling, so a
Publisher never gets user management and an Administrator does. Portal still enforces its own
rules on every call (each request runs with the person's own token); this only decides which
pages and actions the Console offers and refuses, so a person never sees a page that Portal
would turn away.

Rules:
* ``admin``: the built-in Administrator role, or any custom role holding an administrative
  (``portal:admin:*``) privilege. Servers, Logs, Monitoring and the activity record need it.
* People: ``portal:admin:viewUsers`` opens the page; each change needs its own privilege below.
  The built-in Administrator role holds them all, so it is accepted without listing them.
"""

from dataclasses import dataclass

ADMIN_ROLE = "org_admin"

# One privilege per kind of People change (ArcGIS Enterprise "Administrative privileges").
PEOPLE_VIEW = "portal:admin:viewUsers"
PEOPLE_CHANGES: dict[str, str] = {
    "create_user": "portal:admin:inviteUsers",
    "import_users": "portal:admin:inviteUsers",
    "change_role": "portal:admin:changeUserRoles",
    "change_type": "portal:admin:changeUserRoles",
    "add_to_group": "portal:admin:assignToGroups",
    "reset_password": "portal:admin:updateUsers",
    "disable": "portal:admin:disableUsers",
    "enable": "portal:admin:disableUsers",
    "delete_user": "portal:admin:deleteUsers",
    "group_create": "portal:admin:updateGroups",
    "group_update": "portal:admin:updateGroups",
    "group_remove": "portal:admin:assignToGroups",
    "group_member_type": "portal:admin:assignToGroups",
    "group_owner": "portal:admin:reassignGroups",
    "group_delete": "portal:admin:deleteGroups",
    "role_create": "portal:admin:manageRoles",
    "role_update": "portal:admin:manageRoles",
    "role_delete": "portal:admin:manageRoles",
}
NOT_PERMITTED = "Your Portal role does not include this. Ask a Portal administrator if you need it."


@dataclass(frozen=True, slots=True)
class Access:
    """A person's Portal role and privileges as Portal reported them at sign-in."""

    role: str = ""
    privileges: frozenset[str] = frozenset()

    @property
    def admin(self) -> bool:
        return self.role == ADMIN_ROLE or any(name.startswith("portal:admin:") for name in self.privileges)

    def has(self, privilege: str) -> bool:
        return self.role == ADMIN_ROLE or privilege in self.privileges

    def can_view_people(self) -> bool:
        return self.has(PEOPLE_VIEW)

    def can_change_people(self, op: str) -> bool:
        needed = PEOPLE_CHANGES.get(op)
        return needed is not None and self.has(needed)

    def capabilities(self) -> list[str]:
        """What the pages use to decide what to show: 'admin', 'people', and 'people:<change>'."""
        found = []
        if self.admin:
            found.append("admin")
        if self.can_view_people():
            found.append("people")
        found.extend(f"people:{op}" for op in PEOPLE_CHANGES if self.can_change_people(op))
        return found
