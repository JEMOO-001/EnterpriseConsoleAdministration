"""Fixed backend collection selections; jobs never retain browser credentials or filters."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config_models import CollectionPlan as CollectionPlan
from app.core.config_models import LogCollectionPlan as LogCollectionPlan
from app.core.config_models import SourceKey
from app.core.config_models import UsageCollectionPlan as UsageCollectionPlan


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
