"""Allowlisted inventory observations; raw administrative JSON is never a response DTO."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Health = Literal["healthy", "degraded", "down", "unknown"]
Category = Literal[
    "servers",
    "services",
    "data_stores",
    "machines",
    "certificates",
    "gateways",
    "indexes",
    "licenses",
    "federation_validation",
]
Availability = Literal["observed", "unavailable", "not_configured", "limited"]


class Observation(BaseModel):
    source: str
    checked_at: datetime
    duration_ms: int | None = None
    health: Health = "unknown"
    availability: Availability = "observed"
    http_status: int | None = None
    arcgis_code: int | None = None
    failure: str | None = None
    message: str


class InventoryResource(BaseModel):
    key: str
    category: Category
    name: str
    target: str
    # String values are individually projected and bounded; no arbitrary upstream JSON.
    facts: dict[str, str] = Field(default_factory=dict)
    observations: list[Observation] = Field(default_factory=list)


class CatalogResult(BaseModel):
    category: Category
    target: str
    complete: bool
    count: int
    observation: Observation


class InventoryReport(BaseModel):
    id: str | None = None
    actor: str
    portal_url: str
    checked_at: datetime
    duration_ms: int
    resources: list[InventoryResource]
    catalogs: list[CatalogResult]
    limited: bool
    request_count: int
    scope: str
    limitations: list[str]


class InventoryJobResult(BaseModel):
    snapshot_id: str
    checked_at: datetime
    resources: int
    limited: bool
    request_count: int


class InventoryCollectorStatus(BaseModel):
    available: bool
    message: str
