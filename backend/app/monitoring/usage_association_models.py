"""Current configured relations, without a historical or verified dependency claim."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.monitoring.metric_collector_models import MetricCollectionPlan

ServerSource = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
ReportRef = Annotated[str, Field(strict=True, pattern=r"^report-[a-f0-9]{16}$")]
ResourceRef = Annotated[str, Field(strict=True, pattern=r"^resource-[a-f0-9]{16}$")]

ASSOCIATION_BASIS_NOTE = (
    "These relations come from current backend configuration for the selected visible native resource; "
    "they are not discovered or verified service dependencies."
)
ASSOCIATION_VISIBILITY_NOTE = (
    "Only currently permitted metric source aliases are shown. An empty list does not establish "
    "that the resource has no host or database dependencies."
)
ASSOCIATION_TIME_NOTE = (
    "Current relations do not establish the sources used in an earlier hour. Physical identity, "
    "deployment continuity, historical association and clock synchronization remain unverified."
)
ASSOCIATION_READ_NOTE = (
    "No host or database was sampled and no retained captures were read by this request. "
    "Configured relations do not establish coverage, health, a correlation or a cause."
)


class AssociationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True, strict=True)


class UsageAssociationRequest(AssociationModel):
    source: ServerSource
    report_ref: ReportRef
    resource_ref: ResourceRef


class UsageAssociationReport(AssociationModel):
    source: ServerSource
    report_ref: ReportRef
    resource_ref: ResourceRef
    source_checked_at: AwareDatetime
    checked_at: AwareDatetime
    destinations: Annotated[list[MetricCollectionPlan], Field(max_length=16)] = Field(default_factory=list)
    basis: Literal["current_backend_configuration"] = "current_backend_configuration"
    dependency_status: Literal["not_established"] = "not_established"
    historical_association: Literal["not_established"] = "not_established"
    interpretation: tuple[
        Literal[ASSOCIATION_BASIS_NOTE],
        Literal[ASSOCIATION_VISIBILITY_NOTE],
        Literal[ASSOCIATION_TIME_NOTE],
        Literal[ASSOCIATION_READ_NOTE],
    ] = (
        ASSOCIATION_BASIS_NOTE,
        ASSOCIATION_VISIBILITY_NOTE,
        ASSOCIATION_TIME_NOTE,
        ASSOCIATION_READ_NOTE,
    )
