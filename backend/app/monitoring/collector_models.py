"""Fixed backend collection selections; jobs never retain browser credentials or filters."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.monitoring.models import SourceKey, UsageRequest


class LogCollectionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    kind: Literal["logs"] = "logs"
    source: SourceKey
    window_seconds: int = Field(default=120, strict=True, ge=60, le=3600)
    level: Literal["SEVERE", "WARNING"] = "WARNING"


class UsageCollectionPlan(UsageRequest):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    kind: Literal["usage"] = "usage"

    @model_validator(mode="after")
    def server_source(self) -> "UsageCollectionPlan":
        if self.source == "Portal":
            raise ValueError("Existing usage reports require a configured Server source.")
        return self


CollectionPlan = Annotated[LogCollectionPlan | UsageCollectionPlan, Field(discriminator="kind")]


class CollectedSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["logs", "usage"]
    source: SourceKey
    collection_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    complete: bool


class MonitoringJobResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    checked_at: datetime
    planned: int = Field(ge=1, le=8)
    collections: list[CollectedSource] = Field(default_factory=list, max_length=8)
    complete: bool = False


class MonitoringCollectorStatus(BaseModel):
    available: bool
    message: str
