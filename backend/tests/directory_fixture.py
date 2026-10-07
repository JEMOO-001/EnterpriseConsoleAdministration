"""Synthetic directory observations for local UI checks; never contacts a real Portal."""

import httpx

PLANNING, PRIVATE, PUBLIC = (value * 32 for value in "123")
GROUPS = {
    PLANNING: {
        "id": PLANNING,
        "title": "Fixture planning team",
        "owner": "fixture-owner",
        "access": "org",
        "snippet": "Synthetic planning maps and shared review content.",
        "orgId": "fixture-org",
        "created": 1_750_000_000_000,
        "modified": 1_791_380_000_000,
        "isInvitationOnly": True,
        "isViewOnly": False,
    },
    PRIVATE: {
        "id": PRIVATE,
        "title": "Fixture restricted operations",
        "owner": "fixture-owner",
        "access": "private",
        "snippet": "Synthetic private group visible only in the fixture owner session.",
        "orgId": "fixture-org",
        "isInvitationOnly": True,
        "isViewOnly": True,
    },
    PUBLIC: {
        "id": PUBLIC,
        "title": "Fixture public maps",
        "owner": "fixture-owner",
        "access": "public",
        "snippet": "Synthetic public group with separately restricted member-list access.",
        "isInvitationOnly": False,
        "isViewOnly": True,
    },
}


def account(username: str, full_name: str, **extra) -> dict:
    return {
        "username": username,
        "fullName": full_name,
        "access": "org",
        "provider": "arcgis",
        "orgId": "fixture-org",
        "disabled": False,
        "created": 1_750_000_000_000,
        "lastLogin": 1_791_380_000_000,
        **extra,
    }


def membership(group_id: str, username: str, kind: str) -> dict:
    return {**GROUPS[group_id], "userMembership": {"username": username, "memberType": kind}}


USERS = {
    "fixture-owner": account(
        "fixture-owner",
        "Fixture Portal administrator",
        role="org_admin",
        groups=[membership(group_id, "fixture-owner", "owner") for group_id in GROUPS],
        privileges=["portal:admin:viewUsers", "portal:admin:viewGroups", "portal:admin:viewItems"],
    ),
    "fixture-reader": account(
        "fixture-reader",
        "Fixture content reader",
        role="org_user",
        groups=[membership(PLANNING, "fixture-reader", "member")],
        privileges=["portal:user:viewOrgItems", "portal:user:joinGroup"],
    ),
    "fixture-analyst": account(
        "fixture-analyst",
        "Fixture planning analyst",
        role="org_publisher",
        roleId="fixtureAnalysisRole",
        groups=[
            membership(PLANNING, "fixture-analyst", "admin"),
            membership(PUBLIC, "fixture-owner", "owner"),
        ],
        privileges=["portal:user:createItem", "portal:user:shareToGroup", "portal:publisher:publishFeatures"],
    ),
    "fixture-private": account(
        "fixture-private",
        "Fixture restricted account",
        access="private",
        disabled=True,
        lastLogin=-1,
        role="org_user",
        groups=[membership(PRIVATE, "fixture-private", "member")],
        privileges=[],
    ),
}
for number in range(1, 23):
    name = f"fixture-user-{number:02}"
    USERS[name] = account(name, f"Fixture survey user {number:02}", lastLogin=-1)

MEMBERS = {
    PLANNING: [
        {
            "username": name,
            "fullName": USERS[name]["fullName"],
            "memberType": "admin" if name == "fixture-analyst" else "member",
            "joined": 1_770_000_000_000,
        }
        for name in sorted(USERS)
        if name not in ("fixture-owner", "fixture-private")
    ],
    PRIVATE: [
        {
            "username": "fixture-private",
            "fullName": USERS["fixture-private"]["fullName"],
            "memberType": "member",
        }
    ],
    PUBLIC: [],
}
ROLES = [
    {
        "id": "fixtureViewerRole",
        "name": "Fixture viewer",
        "description": "Synthetic pre-built custom role example.",
        "privileges": ["portal:user:viewOrgItems", "portal:user:viewOrgGroups"],
    },
    {
        "id": "fixtureAnalysisRole",
        "name": "Fixture analysis publisher",
        "description": "Synthetic role for planning content publication.",
        "privileges": [
            "portal:user:createItem",
            "portal:user:shareToGroup",
            "portal:publisher:publishFeatures",
        ],
    },
    {
        "id": "fixtureUnknownRole",
        "name": "Fixture policy review",
        "description": "Synthetic role whose privileges are not returned.",
    },
]


ORGANIZATION = {"id": "fixture-org", "name": "Synthetic fixture organization"}


def member_type(caller: str, group_id: str) -> str | None:
    """The caller's own membership type in a group, as their synthetic profile reports it."""
    for row in USERS.get(caller, {}).get("groups", []):
        if row["id"] == group_id and row["userMembership"]["username"] == caller:
            return row["userMembership"]["memberType"]
    return None


def denied() -> httpx.Response:
    return httpx.Response(200, json={"error": {"code": 403}})


def paged(request: httpx.Request, key: str, rows: list[dict], **extra) -> httpx.Response:
    start = int(request.url.params.get("start", 1))
    num = int(request.url.params.get("num", 20))
    selected = rows[start - 1 : start - 1 + num]
    return httpx.Response(
        200,
        json={
            key: selected,
            "total": len(rows),
            "start": start,
            "nextStart": start + len(selected) if start - 1 + len(selected) < len(rows) else -1,
            **extra,
        },
    )


def search_text(request: httpx.Request) -> str:
    query = request.url.params.get("q", "*")
    if query == "*":
        return ""
    return query[1:-1].replace('\\"', '"').replace("\\\\", "\\").casefold()


def directory_response(request: httpx.Request, caller: str) -> httpx.Response | None:
    path = request.url.path.removeprefix("/portal/sharing/rest/")
    if path == "community/users":
        query = search_text(request)
        if query == "fixture-unavailable":
            return httpx.Response(503)
        rows = [
            value
            for name, value in sorted(USERS.items())
            if (value["access"] != "private" or caller == "fixture-owner")
            and (not query or query in name.casefold() or query in value["fullName"].casefold())
        ]
        return paged(request, "results", rows)
    if path.startswith("community/users/"):
        name = path.removeprefix("community/users/")
        if name not in USERS or (caller != "fixture-owner" and caller != name):
            return denied()
        return httpx.Response(200, json=USERS[name])
    if path == "community/groups":
        query = search_text(request)
        rows = [
            value
            for _, value in sorted(GROUPS.items())
            if (value["access"] != "private" or caller == "fixture-owner")
            and (not query or query in value["title"].casefold() or query in value["snippet"].casefold())
        ]
        return paged(request, "results", rows)
    if path.startswith("community/groups/"):
        parts = path.split("/")
        group_id = parts[2]
        if group_id not in GROUPS or (group_id == PRIVATE and caller != "fixture-owner"):
            return denied()
        if len(parts) == 3:
            return httpx.Response(200, json=GROUPS[group_id])
        if len(parts) == 4 and parts[3] == "userList":
            if caller != "fixture-owner" and group_id != PLANNING:
                return denied()
            return paged(
                request,
                "users",
                MEMBERS[group_id],
                owner={"username": "fixture-owner", "fullName": USERS["fixture-owner"]["fullName"]},
            )
        return denied()
    if path == "portals/self/roles":
        return paged(request, "roles", ROLES) if caller == "fixture-owner" else denied()
    if path == "portals/self":
        return httpx.Response(200, json=ORGANIZATION)
    return None
