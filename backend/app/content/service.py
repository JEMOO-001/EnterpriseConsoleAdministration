from datetime import UTC, datetime

from app.clients.sharing import SharingClient, SharingError, safe_url
from app.content.extractor import CONFIG_TYPES, ITEM_ID, SERVICE_TYPES, ReferenceExtractor
from app.content.models import ContentPage, ItemDetail, PortalItem

# Inclusive Unix-millisecond range: 1970-01-01 through 2100-01-01 UTC.
# Esri documents created ranges for item search; native index/identity visibility still applies.
# https://developers.arcgis.com/rest/users-groups-and-items/search-reference/
BROWSE_QUERY = "created:[0 TO 4102444800000]"


class ContentService:
    def __init__(self, client: SharingClient, extractor: ReferenceExtractor):
        self._client = client
        self._extractor = extractor

    @property
    def scope(self) -> str:
        return self._client.scope

    def _item(self, body: dict) -> PortalItem:
        if not isinstance(body.get("id"), str) or not ITEM_ID.fullmatch(body["id"]):
            raise SharingError("INVALID_RESPONSE", "Portal returned an invalid item identifier.")
        for field in ("title", "type", "owner"):
            if not isinstance(body.get(field), str):
                raise SharingError("INVALID_RESPONSE", "Portal returned incomplete item metadata.")
        modified = body.get("modified")
        return PortalItem(
            id=body["id"].lower(),
            title=body["title"],
            item_type=body["type"],
            owner=body["owner"],
            sharing=body.get("access")
            if body.get("access") in ("public", "org", "private", "shared")
            else "unknown",
            modified_ms=modified if type(modified) is int and modified >= 0 else None,
            tags=[tag for tag in body.get("tags", []) if isinstance(tag, str)][:50]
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

        clauses = [f"({query.strip()})"] if query.strip() else []
        for field, value in (("owner", owner), ("type", item_type), ("access", sharing)):
            if value:
                clauses.append(f"{field}:{quoted(value)}")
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

    async def detail(self, item_id: str) -> ItemDetail:
        item = self._item(await self._client.item(item_id))
        if item.id != item_id.lower():
            raise SharingError("INVALID_RESPONSE", "Portal returned metadata for a different item.")
        notes = [
            "Common item-data references only; resources, custom code, relatedItems, and reverse dependencies are not inspected."
        ]
        references = []
        data_status = "not_applicable"
        metadata_url = item.url if item.item_type in SERVICE_TYPES else None
        if item.item_type in CONFIG_TYPES:
            try:
                data = await self._client.data(item.id)
                if data is None:
                    raise SharingError("INVALID_RESPONSE", "The item has no inspectable JSON configuration.")
                references, warnings = self._extractor.extract(data)
                notes.extend(warnings)
                data_status = "parsed"
            except SharingError as error:
                data_status = "unavailable"
                notes.append(error.message)
        elif metadata_url:
            references, warnings = self._extractor.extract({}, metadata_url)
            notes.extend(warnings)
        elif item.item_type not in SERVICE_TYPES:
            data_status = "unsupported"
            notes.append("This item type is not supported by the configuration extractor.")
        return ItemDetail(
            item=item,
            references=references,
            data_status=data_status,
            notes=notes,
            checked_at=datetime.now(UTC),
            scope=self.scope,
        )
