"""Current visible item-group sharing for browsing, never an effective-user access verdict."""

import asyncio
import logging
from datetime import UTC, datetime

from app.access.evidence import item_sharing_groups
from app.clients.access import AccessEvidenceClient
from app.clients.sharing import SharingError
from app.content.models import ItemSharingReport, VisibleItemGroup
from app.content.service import ContentService

log = logging.getLogger("enterprise_console.content")

LIMITATIONS = (
    "Only groups visible to your signed-in account are reported; absent groups may be hidden. This is not a complete sharing ACL.",
    "The sharing level is the highest observed access level, not independent public and organization settings.",
    "These observations do not test another user's membership or effective item, service, query, edit or export access.",
    "Metadata and group sharing are separate observations and may change between reads.",
)


class ItemSharingService:
    # Cooperative budget: it cancels request-slot, native and trace-step waits, but shielded
    # trace writes drain and the trace is finalized after it, so responses may end later.
    READ_SECONDS = 15

    def __init__(self, content: ContentService, client: AccessEvidenceClient):
        self._content, self._client = content, client

    async def read(self, item_id: str) -> ItemSharingReport:
        item = None
        groups: dict[str, str] | None = None
        truncated = False
        group_failure = None
        deadline = asyncio.timeout(self.READ_SECONDS)
        try:
            async with deadline:
                # Deliberately sequential, not gathered: the item must be
                # observed first, because a hidden target yields no group
                # request at all, and an item timeout must send none either.
                # A speculative concurrent group read would break both
                # guarantees (see test_content_sharing.py).
                item = await self._content.item(item_id)
                try:
                    groups, truncated = item_sharing_groups(await self._client.item_groups(item_id))
                except SharingError as error:
                    group_failure = f"Portal group sharing could not be observed ({error.code})."
                    log.warning("Item group sharing read failed: %s", error.code)
        except TimeoutError:
            if not deadline.expired():
                raise
            if item is None:
                raise SharingError(
                    "ITEM_SHARING_TIMEOUT", "The item sharing observation exceeded its time budget.", 504
                ) from None
            group_failure = "Portal group sharing exceeded the observation time budget."
            log.warning("Item group sharing observation exceeded its time budget")
        self._client.confirm_session()
        return ItemSharingReport(
            item_id=item.id,
            title=item.title,
            sharing=item.sharing,
            groups=[
                VisibleItemGroup(id=key, title=value)
                for key, value in sorted(
                    (groups or {}).items(), key=lambda pair: (pair[1].casefold(), pair[0])
                )
            ],
            group_evidence="observed" if groups is not None else "unavailable",
            groups_truncated=truncated,
            scope=self._content.scope,
            checked_at=datetime.now(UTC),
            limitations=(*LIMITATIONS, group_failure) if group_failure else LIMITATIONS,
        )
