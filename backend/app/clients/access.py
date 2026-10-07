from app.clients.sharing import SharingClient, SharingError
from app.content.extractor import ITEM_ID


class AccessEvidenceClient:
    """Documented read-only sharing evidence for the configured Portal (ArcGIS Enterprise 11.4).

    Paths are fixed and the only variable segment is a validated item ID. Identity, TLS, size
    limit, request gate, error parsing, and session handling stay in the shared Sharing boundary.
    """

    def __init__(self, sharing: SharingClient):
        self._sharing = sharing

    async def item_groups(self, item_id: str) -> dict:
        # Lists only groups the caller can see; admin/member/other classify the caller, not a subject.
        if not ITEM_ID.fullmatch(item_id):
            raise SharingError("INVALID_INPUT", "The item identifier is not valid.", 422)
        return await self._sharing.read(f"content/items/{item_id.lower()}/groups")

    async def organization(self) -> dict:
        """The organization of the connected Portal, never another organization's."""
        return await self._sharing.read("portals/self")

    def confirm_session(self) -> None:
        self._sharing.confirm_session()
