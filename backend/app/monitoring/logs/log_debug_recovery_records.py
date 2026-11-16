"""Private capabilities for one admitted recovery claim and irreversible native intent."""

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_records import HexId, LogDebugRecord
from app.operations.records import Actor

MAX_RECOVERY_CLAIMS = 3


def recovery_actor(actor: Actor) -> Actor:
    """Validate an already verified principal; this does not confer native authority."""
    try:
        portal = TrustedTarget(actor.portal).base_url
        if (
            portal != actor.portal
            or len(portal) > 512
            or not 1 <= len(actor.username) <= 128
            or not actor.username.isprintable()
            or actor.username != actor.username.strip()
        ):
            raise ValueError("Invalid recovery principal.")
        return actor
    except (AttributeError, TypeError, ValueError):
        raise ValueError("A verified exact recovery principal is required.") from None


class LogDebugRecoveryClaim(BaseModel):
    """An expiring pre-intent claim; all facts remain private and secret-free."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    record: LogDebugRecord = Field(repr=False, exclude=True)
    owner: HexId = Field(repr=False, exclude=True)
    generation: int = Field(ge=1, strict=True, repr=False, exclude=True)
    executor: Actor = Field(repr=False, exclude=True)
    lease_until: AwareDatetime = Field(repr=False, exclude=True)

    @model_validator(mode="after")
    def consistent_principals(self) -> "LogDebugRecoveryClaim":
        recovery_actor(self.executor)
        if self.executor.portal != self.record.portal:
            raise ValueError("Recovery must remain in the original Portal.")
        return self


class LogDebugRestoreReceipt(BaseModel):
    """Audit-only completion capability; it grants no retry or current native authority."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    actor: Actor = Field(repr=False, exclude=True)
    action_id: HexId = Field(repr=False, exclude=True)
    owner: HexId = Field(repr=False, exclude=True)
    generation: int = Field(ge=1, strict=True, repr=False, exclude=True)
    executor: Actor = Field(repr=False, exclude=True)
    dispatch_version: int = Field(ge=1, strict=True, repr=False, exclude=True)
    physical_key: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False, exclude=True)
    committed_at: AwareDatetime = Field(repr=False, exclude=True)
    lease_until: AwareDatetime = Field(repr=False, exclude=True)

    @model_validator(mode="after")
    def consistent_principals(self) -> "LogDebugRestoreReceipt":
        recovery_actor(self.actor)
        recovery_actor(self.executor)
        if self.actor.portal != self.executor.portal or self.lease_until <= self.committed_at:
            raise ValueError("Recovery receipt facts are inconsistent.")
        return self
