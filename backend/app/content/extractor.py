import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from app.clients.sharing import safe_url, scalar_text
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
MAX_REFERENCES = 200
# Traversal caps for one extracted document: at most 10,000 visited nodes and
# 50 levels of nesting; a longer document is reported limited, not walked.
MAX_TRAVERSAL_NODES = 10_000
MAX_TRAVERSAL_DEPTH = 50
# Closed address fields only; arbitrary custom keys and code are not scanned.
URL_KEYS = frozenset(("url", "serviceurl", "layerurl"))
# Documented web-map picture marker/fill symbols carry a relative image-resource name in `url`
# (for example esriPMS "471E7E31", esriPFS "866880A0"); it is neither a service nor an item link.
# Only this exact closed type set and a bounded simple name are exempt: no path, query, scheme,
# credential, template, control or whitespace character, so service/item text stays unknown.
PICTURE_SYMBOL_TYPES = frozenset(("esriPMS", "esriPFS"))
PICTURE_RESOURCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}")
# Resolved Portal scope: this value for the configured Portal, another Portal's safe base URL,
# or None when the declared base is unusable. safe_url never returns an empty string.
LOCAL_PORTAL = ""
SENSITIVE_KEYS = {
    "token",
    "access_token",
    "refresh_token",
    "password",
    "secret",
    "client_secret",
    "credentials",
}


@dataclass(frozen=True)
class Extraction:
    """Typed extraction evidence; `limited` is set by the walk itself, never parsed from notes."""

    references: list[Reference]
    notes: list[str]
    limited: bool
    # Non-service assets are outside URL comparison, without changing item-ID completeness.
    url_comparison_limited: bool = False


class ReferenceExtractor:
    """Extract common ArcGIS config references, without executing code or fetching URLs."""

    def __init__(self, portal_url: str):
        self._portal_url = portal_url

    def extract(
        self, data: dict | list, metadata_url: str | None = None
    ) -> tuple[list[Reference], list[str]]:
        extraction = self.inspect(data, metadata_url)
        return extraction.references, extraction.notes

    @staticmethod
    def _picture_resource(node: dict, value: object) -> bool:
        """A picture symbol's own relative image name; the rest of its subtree is still walked."""
        symbol_type = node.get("type")
        return (
            isinstance(symbol_type, str)
            and symbol_type in PICTURE_SYMBOL_TYPES
            and isinstance(value, str)
            and PICTURE_RESOURCE.fullmatch(value) is not None
        )

    def _portal_scope(self, value: object) -> str | None:
        if not isinstance(value, str):
            return None
        if value.rstrip("/").lower() == self._portal_url.lower():
            return LOCAL_PORTAL
        return safe_url(value)

    def inspect(self, data: dict | list, metadata_url: str | None = None) -> Extraction:
        references: list[Reference] = []
        notes: list[str] = []
        limited = False
        malformed_text = False
        url_comparison_limited = False
        seen: set[tuple[str, str, str]] = set()
        stack = [(data, "$", 0, "", self._portal_scope(self._portal_url))]
        visited = 0

        capped = False

        def add(kind: str, target: str, path: str):
            nonlocal limited, capped, malformed_text
            if not scalar_text(target) or not scalar_text(path):
                limited = malformed_text = True
                return
            key = (kind, target, path)
            if key in seen:
                return
            if len(references) >= MAX_REFERENCES:
                # The bound holds inside one wide object too; the withheld reference is typed evidence.
                notes.append("Configuration extraction reached its size limit.")
                limited = capped = True
                return
            seen.add(key)
            references.append(Reference(kind=kind, target=target, path=path))

        if metadata_url:
            add("url", metadata_url, "item.url")
        while stack and not capped:
            node, path, depth, context, inherited_portal = stack.pop()
            visited += 1
            if visited > MAX_TRAVERSAL_NODES or len(references) >= MAX_REFERENCES:
                notes.append("Configuration extraction reached its size limit.")
                limited = True
                break
            if depth > MAX_TRAVERSAL_DEPTH:
                notes.append("Configuration extraction reached its nesting limit.")
                limited = True
                continue
            if isinstance(node, list):
                if len(node) > MAX_TRAVERSAL_NODES:
                    notes.append("Configuration extraction reached its size limit.")
                    limited = True
                stack.extend(
                    (child, f"{path}[{index}]", depth + 1, context, inherited_portal)
                    for index, child in enumerate(node[:MAX_TRAVERSAL_NODES])
                )
                continue
            if not isinstance(node, dict):
                continue
            portal = inherited_portal
            if "portalUrl" in node:
                # Only declared text is inspected, once; descendants inherit its resolved scope, so
                # a long base is never rescanned or compared again per dict or item key.
                declared = node["portalUrl"]
                if isinstance(declared, str) and not scalar_text(declared):
                    limited = malformed_text = True
                portal = self._portal_scope(declared)
            for key, value in node.items():
                if not isinstance(key, str) or not scalar_text(key):
                    limited = malformed_text = True
                    continue
                if key.lower() in SENSITIVE_KEYS:
                    continue
                item_key = key in ITEM_KEYS or (key == "id" and context == "portalItem")
                if (
                    isinstance(value, str)
                    and (item_key or key.lower() in URL_KEYS)
                    and not scalar_text(value)
                ):
                    limited = malformed_text = True
                    continue
                child_path = f"{path}.{key[:64]}"
                if item_key and isinstance(value, str):
                    if ITEM_ID.fullmatch(value):
                        if portal == LOCAL_PORTAL:
                            add("item", value.lower(), child_path)
                        elif portal:
                            add("url", f"{portal}/home/item.html?id={value.lower()}", child_path)
                            notes.append("A reference belongs to another Portal and was not followed.")
                        else:
                            # An unresolved base cannot prove that an earlier local edge disappeared.
                            limited = True
                            notes.append("A reference has an invalid Portal address and was not followed.")
                    elif value:
                        notes.append(f"An item reference at {child_path} has an invalid identifier.")
                if key.lower() in URL_KEYS:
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
                        else:
                            url_comparison_limited = True
                    elif (
                        value is not None
                        and value != ""
                        and not (key.lower() == "url" and self._picture_resource(node, value))
                    ):
                        # Unsupported text or a wrong native type is unknown, not a missing edge.
                        limited = True
                        notes.append("A URL reference has an unsupported address and could not be inspected.")
                if isinstance(value, (dict, list)):
                    stack.append((value, child_path, depth + 1, key, portal))
        if malformed_text:
            notes.append(
                "Some configuration references could not be inspected because their text was malformed."
            )
        return Extraction(references, list(dict.fromkeys(notes)), limited, url_comparison_limited)
