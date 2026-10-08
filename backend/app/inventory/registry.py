"""Explicit backend connection configuration; reported addresses never become targets."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.inventory.targets import TrustedTarget


class InventoryTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    key: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
    kind: Literal["server", "gateway"]
    label: Annotated[str, Field(min_length=1, max_length=80)]
    public_url: str
    admin_url: str | None = None

    @field_validator("public_url", "admin_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return TrustedTarget(value).base_url if value is not None else None

    @model_validator(mode="after")
    def server_requires_admin_base(self) -> "InventoryTarget":
        if (self.kind == "server") != (self.admin_url is not None):
            raise ValueError("Servers require an admin base; gateways must not have one.")
        return self

    @property
    def public(self) -> TrustedTarget:
        return TrustedTarget(self.public_url)

    @property
    def admin(self) -> TrustedTarget | None:
        return TrustedTarget(self.admin_url) if self.admin_url else None


class TargetRegistry:
    def __init__(self, targets: list[InventoryTarget]):
        if len(targets) > 50 or len({target.key for target in targets}) != len(targets):
            raise ValueError("Inventory requires at most 50 uniquely named configured targets.")
        servers = [target for target in targets if target.kind == "server"]
        if len({target.public_url for target in servers}) != len(servers):
            raise ValueError("Configured server public bases must be unique.")
        self._targets = tuple(targets)

    @property
    def gateways(self) -> tuple[InventoryTarget, ...]:
        return tuple(target for target in self._targets if target.kind == "gateway")

    @property
    def servers(self) -> tuple[InventoryTarget, ...]:
        return tuple(target for target in self._targets if target.kind == "server")

    def server(self, public_url: object, admin_url: object) -> InventoryTarget | None:
        if not isinstance(public_url, str) or not isinstance(admin_url, str):
            return None
        return next(
            (
                target
                for target in self._targets
                if target.kind == "server"
                and target.public.matches(public_url)
                and target.admin is not None
                and target.admin.matches(admin_url)
            ),
            None,
        )
