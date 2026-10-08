"""Fixed native metric selections and private snapshot contracts."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.monitoring.database_models import DatabaseMetricResult, DatabaseSourceRef
from app.monitoring.host_models import HostMetricResult

MetricCollectionKind = Literal["database", "host"]


class MetricCollectionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    kind: MetricCollectionKind
    source: DatabaseSourceRef


class LatestMetricRequest(MetricCollectionPlan):
    pass


class CollectedMetricSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: MetricCollectionKind
    source: DatabaseSourceRef
    collection_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    complete: bool


class MetricJobResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    checked_at: AwareDatetime
    planned: int = Field(ge=1, le=8)
    collections: list[CollectedMetricSource] = Field(default_factory=list, max_length=8)
    complete: bool = False
    interpretation: Literal[
        "Saved metric reads are bounded observations. Repeated counters and IIS windows must not be summed; no rates, rollups or health verdicts are inferred."
    ] = "Saved metric reads are bounded observations. Repeated counters and IIS windows must not be summed; no rates, rollups or health verdicts are inferred."


MetricReport = DatabaseMetricResult | HostMetricResult


class StoredMetricCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    kind: MetricCollectionKind
    source: DatabaseSourceRef
    checked_at: AwareDatetime
    collected_at: AwareDatetime
    report: MetricReport
    limitations: Annotated[list[str], Field(max_length=4)] = Field(default_factory=list)

    @model_validator(mode="after")
    def matching_source(self) -> "StoredMetricCollection":
        expected = "database" if isinstance(self.report, DatabaseMetricResult) else "host"
        if self.kind != expected or self.source != self.report.source_ref:
            raise ValueError("The retained metric report must match its fixed selection.")
        return self
