import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import quote

from app.clients.sharing import SharingClient, SharingError, safe_url, scalar_text
from app.content.concurrent_detail_reads import ReadItemDetail
from app.content.extractor import CONFIG_TYPES, ITEM_ID, SERVICE_TYPES, ReferenceExtractor
from app.content.metadata import review_metadata
from app.content.models import ContentPage, ItemDetail, PortalItem, Reference

# Inclusive Unix-millisecond range: 1970-01-01 through 2100-01-01 UTC.
# Esri documents created ranges for item search; native index/identity visibility still applies.
# https://developers.arcgis.com/rest/users-groups-and-items/search-reference/
BROWSE_QUERY = "created:[0 TO 4102444800000]"
# Preserve exact browser integers; an unusable modification time remains unknown, never rounded.
MAX_BROWSER_INTEGER = 2**53 - 1
log = logging.getLogger("enterprise_console.content")


@dataclass(frozen=True)
class SourceConfiguration:
    """One current item observation; `limited` is typed extractor evidence, not note text."""

    item: PortalItem
    references: list[Reference]
    data_status: Literal["parsed", "not_applicable", "unsupported", "unavailable"]
    notes: list[str]
    limited: bool
    # The safe SharingError code of a failed configuration read, so callers can tell transient failures.
    data_failure: str | None = None
    # Rejected item URL text stays typed unknown without exposing the raw value.
    metadata_url_limited: bool = False
    url_comparison_limited: bool = False


class ContentService:
    def __init__(
        self,
        client: SharingClient,
        extractor: ReferenceExtractor,
        detail_reads: ReadItemDetail | None = None,
    ):
        self._client = client
        self._extractor = extractor
        self._detail_reads = detail_reads

    @property
    def scope(self) -> str:
        return self._client.scope

    def _item(self, body: dict) -> PortalItem:
        if not isinstance(body.get("id"), str) or not ITEM_ID.fullmatch(body["id"]):
            raise SharingError("INVALID_RESPONSE", "Portal returned an invalid item identifier.")
        for field in ("title", "type", "owner"):
            if not isinstance(body.get(field), str) or not scalar_text(body[field]):
                raise SharingError("INVALID_RESPONSE", "Portal returned incomplete item metadata.")
        modified = body.get("modified")
        created = body.get("created")
        return PortalItem(
            id=body["id"].lower(),
            title=body["title"],
            item_type=body["type"],
            owner=body["owner"],
            sharing=body.get("access")
            if body.get("access") in ("public", "org", "private", "shared")
            else "unknown",
            modified_ms=modified if type(modified) is int and 0 <= modified <= MAX_BROWSER_INTEGER else None,
            created_ms=created if type(created) is int and 0 <= created <= MAX_BROWSER_INTEGER else None,
            tags=[tag for tag in body.get("tags", []) if isinstance(tag, str) and scalar_text(tag)][:50]
            if isinstance(body.get("tags"), list)
            else [],
            url=safe_url(body.get("url")),
            portal_item_url=f"{self._client.portal_url}/home/item.html?id={body['id'].lower()}",
        )

    async def search(
        self, query: str, start: int, num: int, owner: str, item_type: str, sharing: str
    ) -> ContentPage:
        def quoted(value: str) -> str:
            return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

        # One type, or several separated by commas (a category such as Feature Service + Map Service).
        # A single type stays a plain clause; only several are grouped with OR. Clause
        # order stays owner, type, access so a filter keeps its exact native expression.
        types = [t.strip() for t in item_type.split(",") if t.strip()][:8]
        type_clause = " OR ".join(f"type:{quoted(t)}" for t in types)
        if len(types) > 1:
            type_clause = f"({type_clause})"
        clauses = [f"({query.strip()})"] if query.strip() else []
        clauses += [f"owner:{quoted(owner)}"] if owner else []
        clauses += [type_clause] if type_clause else []
        clauses += [f"access:{quoted(sharing)}"] if sharing else []
        body = await self._client.search(" AND ".join(clauses) if clauses else BROWSE_QUERY, start, num)
        if (
            not isinstance(body.get("results"), list)
            or type(body.get("total")) is not int
            or type(body.get("nextStart")) is not int
        ):
            raise SharingError("INVALID_RESPONSE", "Portal returned an unexpected search page.")
        if (
            body["total"] < 0
            or (body["nextStart"] != -1 and body["nextStart"] <= start)
            or len(body["results"]) > num
        ):
            raise SharingError("INVALID_RESPONSE", "Portal returned invalid pagination metadata.")
        if any(not isinstance(item, dict) for item in body["results"]):
            raise SharingError("INVALID_RESPONSE", "Portal returned an unexpected search result.")
        return ContentPage(
            items=[self._item(item) for item in body["results"]],
            total=body["total"],
            next_start=body["nextStart"],
            start=start,
            scope=self.scope,
            checked_at=datetime.now(UTC),
        )

    async def item(self, item_id: str) -> PortalItem:
        """Current metadata of one item through this identity; no configuration read."""
        body = await self._client.item(item_id)
        item = self._item(body)
        if item.id != item_id.lower():
            raise SharingError("INVALID_RESPONSE", "Portal returned metadata for a different item.")
        return item

    async def source(self, item_id: str) -> SourceConfiguration:
        """Current metadata and configuration evidence, with typed completeness, for reverse lookup."""
        return (await self._observe(item_id))[2]

    async def detail(self, item_id: str) -> ItemDetail:
        if self._detail_reads is not None:
            return await self._detail_reads(item_id.lower(), self._read_detail)
        return await self._read_detail(item_id)

    async def _read_detail(self, item_id: str) -> ItemDetail:
        body, item, configuration = await self._observe(item_id)
        folder = await self._folder_name(body)
        return ItemDetail(
            item=item.model_copy(update={"folder": folder}),
            references=configuration.references,
            data_status=configuration.data_status,
            notes=configuration.notes,
            checked_at=datetime.now(UTC),
            scope=self.scope,
            metadata_checks=review_metadata(body),
        )

    async def _folder_name(self, body: dict) -> str | None:
        """Owner-folder title for one item.

        Portal's item payload names the folder only by id (`ownerFolder`);
        the title comes from the owner's folder list. An empty id means the
        root folder, which has no title — that is "" (not None). Any failed
        or malformed folder read stays None, so the detail page can say the
        folder could not be loaded instead of showing it as "no folder".
        A failed folder read never fails the detail read itself: the folder
        is one secondary fact, and the item is still shown without it.
        """
        folder_id = body.get("ownerFolder")
        if not isinstance(folder_id, str):
            return None
        if not folder_id:
            return ""
        owner = body.get("owner")
        if not isinstance(owner, str) or not owner:
            return None
        try:
            user_body = await self._client.read(f"content/users/{quote(owner, safe='')}")
        except SharingError as error:
            log.warning("Owner folder could not be observed: %s", error.code)
            return None
        folders = user_body.get("folders") if isinstance(user_body, dict) else None
        if not isinstance(folders, list):
            return None
        for folder in folders:
            if isinstance(folder, dict) and folder.get("id") == folder_id:
                title = folder.get("title")
                return title if isinstance(title, str) and scalar_text(title) else None
        return None

    async def _observe(self, item_id: str) -> tuple[dict, PortalItem, SourceConfiguration]:
        body = await self._client.item(item_id)
        item = self._item(body)
        if item.id != item_id.lower():
            raise SharingError("INVALID_RESPONSE", "Portal returned metadata for a different item.")
        notes = [
            "Common item-data references only; resources, custom code, relatedItems, and reverse dependencies are not inspected."
        ]
        references = []
        data_status = "not_applicable"
        limited = False
        url_comparison_limited = False
        data_failure = None
        metadata_url = item.url if item.item_type in SERVICE_TYPES else None
        if item.item_type in CONFIG_TYPES:
            try:
                data = await self._client.data(item.id)
                if data is None:
                    raise SharingError("INVALID_RESPONSE", "The item has no inspectable JSON configuration.")
                extraction = self._extractor.inspect(data)
                references, limited = extraction.references, extraction.limited
                url_comparison_limited = extraction.url_comparison_limited
                notes.extend(extraction.notes)
                data_status = "parsed"
            except SharingError as error:
                data_status, data_failure = "unavailable", error.code
                notes.append(error.message)
        elif metadata_url:
            references, warnings = self._extractor.extract({}, metadata_url)
            notes.extend(warnings)
        elif item.item_type not in SERVICE_TYPES:
            data_status = "unsupported"
            notes.append("This item type is not supported by the configuration extractor.")
        return (
            body,
            item,
            SourceConfiguration(
                item,
                references,
                data_status,
                notes,
                limited,
                data_failure,
                metadata_url_limited=body.get("url") not in (None, "") and item.url is None,
                url_comparison_limited=url_comparison_limited,
            ),
        )
