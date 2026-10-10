"""Exact backend Console grants for the single temporary FINE logging action."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.inventory.targets import TrustedTarget

LogDebugSource = Literal["Portal"] | Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]


class ConfiguredLogDebugGrant(BaseModel):
    """A Console permission only; native authority and restoration are separate checks."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: LogDebugSource
    portal_url: str = Field(min_length=1, max_length=2048, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)

    @field_validator("portal_url")
    @classmethod
    def canonical_portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("An exact printable temporary-logging operator account is required.")
        return value
