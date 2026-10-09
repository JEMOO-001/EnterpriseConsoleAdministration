"""Allowlisted templates for outbound Portal requests.

Operation records name one of these templates, never a URL. Only validated 32-hex item and group
identifiers are extracted as targets; usernames, search text, and parameters are not.
"""

import re

SEARCH = "sharing/rest/search"
ITEM = "sharing/rest/content/items/{itemId}"
ITEM_DATA = "sharing/rest/content/items/{itemId}/data"
ITEM_GROUPS = "sharing/rest/content/items/{itemId}/groups"
USERS = "sharing/rest/community/users"
USER = "sharing/rest/community/users/{username}"
GROUPS = "sharing/rest/community/groups"
GROUP = "sharing/rest/community/groups/{groupId}"
GROUP_MEMBERS = "sharing/rest/community/groups/{groupId}/userList"
ROLES = "sharing/rest/portals/self/roles"
ORGANIZATION = "sharing/rest/portals/self"
OTHER = "sharing/rest/{other}"
PORTAL_HEALTH = "portaladmin/healthCheck"
SHARING_INFO = "sharing/rest/info"
SHARING_ROOT = "sharing/rest"

_HEX = r"([0-9a-fA-F]{32})"
_SHARING_PATHS = (
    (re.compile(""), SHARING_ROOT),
    (re.compile("search"), SEARCH),
    (re.compile(f"content/items/{_HEX}"), ITEM),
    (re.compile(f"content/items/{_HEX}/data"), ITEM_DATA),
    (re.compile(f"content/items/{_HEX}/groups"), ITEM_GROUPS),
    (re.compile("community/users"), USERS),
    # No capture group: an investigated or searched subject is never recorded.
    (re.compile("community/users/[^/]+"), USER),
    (re.compile("community/groups"), GROUPS),
    (re.compile(f"community/groups/{_HEX}"), GROUP),
    (re.compile(f"community/groups/{_HEX}/userList"), GROUP_MEMBERS),
    (re.compile("portals/self/roles"), ROLES),
    (re.compile("portals/self"), ORGANIZATION),
)


def sharing_endpoint(path: str) -> tuple[str, str | None]:
    """The template and optional hex target of a Sharing API path relative to sharing/rest/."""
    for pattern, template in _SHARING_PATHS:
        match = pattern.fullmatch(path)
        if match:
            return template, match.group(1).lower() if match.groups() else None
    return OTHER, None
