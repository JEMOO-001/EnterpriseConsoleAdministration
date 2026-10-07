import re
from urllib.parse import parse_qs, urlsplit

from app.clients.sharing import safe_url
from app.content.models import Reference

ITEM_ID = re.compile(r"^[a-fA-F0-9]{32}$")
ITEM_KEYS = {
    "itemId",
    "itemID",
    "webmap",
    "webMap",
    "webMapId",
    "webmapId",
    "webscene",
    "webSceneId",
    "mapId",
}
CONFIG_TYPES = {"Web Map", "Web Scene", "Web Mapping Application", "Web Experience", "Dashboard", "StoryMap"}
SERVICE_TYPES = {
    "Feature Service",
    "Map Service",
    "Image Service",
    "Scene Service",
    "Vector Tile Service",
    "WMS",
    "WFS",
}
SENSITIVE_KEYS = {
    "token",
    "access_token",
    "refresh_token",
    "password",
    "secret",
    "client_secret",
    "credentials",
}


class ReferenceExtractor:
    """Extract common ArcGIS config references, without executing code or fetching URLs."""

    def __init__(self, portal_url: str):
        self._portal_url = portal_url

    def extract(
        self, data: dict | list, metadata_url: str | None = None
    ) -> tuple[list[Reference], list[str]]:
        references: list[Reference] = []
        notes: list[str] = []
        seen: set[tuple[str, str, str]] = set()
        stack = [(data, "$", 0, "", self._portal_url)]
        visited = 0

        def add(kind: str, target: str, path: str):
            key = (kind, target, path)
            if key not in seen:
                seen.add(key)
                references.append(Reference(kind=kind, target=target, path=path))

        if metadata_url:
            add("url", metadata_url, "item.url")
        while stack:
            node, path, depth, context, inherited_portal = stack.pop()
            visited += 1
            if visited > 10000 or len(references) >= 200:
                notes.append("Configuration extraction reached its size limit.")
                break
            if depth > 50:
                notes.append("Configuration extraction reached its nesting limit.")
                continue
            if isinstance(node, list):
                if len(node) > 10000:
                    notes.append("Configuration extraction reached its size limit.")
                stack.extend(
                    (child, f"{path}[{index}]", depth + 1, context, inherited_portal)
                    for index, child in enumerate(node[:10000])
                )
                continue
            if not isinstance(node, dict):
                continue
            local_portal = node.get("portalUrl", inherited_portal)
            for key, value in node.items():
                if key.lower() in SENSITIVE_KEYS:
                    continue
                child_path = f"{path}.{key[:64]}"
                if (key in ITEM_KEYS or (key == "id" and context == "portalItem")) and isinstance(value, str):
                    if ITEM_ID.fullmatch(value):
                        if (
                            isinstance(local_portal, str)
                            and local_portal.rstrip("/").lower() == self._portal_url.lower()
                        ):
                            add("item", value.lower(), child_path)
                        elif safe_url(local_portal):
                            add(
                                "url",
                                f"{safe_url(local_portal)}/home/item.html?id={value.lower()}",
                                child_path,
                            )
                            notes.append("A reference belongs to another Portal and was not followed.")
                        else:
                            notes.append("A reference has an invalid Portal address and was not followed.")
                    elif value:
                        notes.append(f"An item reference at {child_path} has an invalid identifier.")
                if key.lower() == "url" and isinstance(value, str):
                    url = safe_url(value)
                    if url:
                        parsed = urlsplit(value)
                        item_id = parse_qs(parsed.query).get("id", [""])[0]
                        if url.startswith(f"{self._portal_url}/") and ITEM_ID.fullmatch(item_id):
                            add("item", item_id.lower(), child_path)
                        elif (
                            re.search(
                                r"/(?:FeatureServer|MapServer|ImageServer|SceneServer|VectorTileServer)(?:/|$)",
                                url,
                                re.I,
                            )
                            or "wms" in str(node.get("type", "")).lower()
                        ):
                            add("url", url, child_path)
                if isinstance(value, (dict, list)):
                    stack.append((value, child_path, depth + 1, key, local_portal))
        return references, list(dict.fromkeys(notes))
