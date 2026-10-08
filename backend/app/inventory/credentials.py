"""The live-credential boundary shared by interactive sessions and configured collector jobs."""

from typing import Protocol

from pydantic import SecretStr


class InventoryCredential(Protocol):
    def token(self) -> SecretStr: ...
    def confirm(self) -> None: ...
    def reject(self) -> None: ...
