"""Separate expiring backend collection identity shared by unattended readers."""

from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.core.config import Settings
from app.inventory.client import InventoryClient
from app.operations.policy import OperationsError
from app.operations.records import Actor


class CollectorCredential:
    def __init__(self, token: SecretStr, expiry: datetime):
        self._token, self._expiry, self._active = token, expiry, True

    def confirm(self) -> None:
        if not self._active or datetime.now(UTC) >= self._expiry - timedelta(seconds=30):
            raise PortalAuthenticationError()

    def token(self) -> SecretStr:
        self.confirm()
        return self._token

    def reject(self) -> None:
        self._active = False


class BackendCollectorIdentity:
    def __init__(self, settings: Settings):
        self._settings = settings

    def require(self, actor: Actor) -> None:
        settings = self._settings
        if settings.collector_token is None or settings.collector_token_expires_at is None:
            raise OperationsError(
                409,
                "COLLECTOR_NOT_CONFIGURED",
                "Configure a separate backend collector token, verified username and expiry before scheduling collection.",
            )
        if actor != Actor.of(settings.portal_url, settings.collector_username):
            raise OperationsError(
                403,
                "COLLECTOR_IDENTITY",
                "Collection jobs must belong to the account configured for backend collection.",
            )
        if datetime.now(UTC) >= settings.collector_token_expires_at - timedelta(seconds=30):
            raise OperationsError(
                409,
                "COLLECTOR_CREDENTIAL_EXPIRED",
                "The backend collector credential is expired or expiring. Replace it before scheduling collection.",
            )

    def credential(self, actor: Actor) -> CollectorCredential:
        self.require(actor)
        return CollectorCredential(self._settings.collector_token, self._settings.collector_token_expires_at)

    @staticmethod
    async def verify(client: InventoryClient, actor: Actor) -> None:
        def identity(body: dict) -> None:
            if body.get("username") != actor.username or body.get("disabled") is not False:
                raise SharingError("NOT_VISIBLE", "Backend collector identity could not be verified.")

        await client.portal_read(
            ("sharing", "rest", "community", "self"), "sharing/rest/community/self", validate=identity
        )
