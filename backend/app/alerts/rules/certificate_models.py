"""Small historical gateway leaf-certificate DTOs; no upstream report bodies."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

PAGE_SIZE = 20
LAST_START = 280
MAX_RESOURCES = 300
Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Target = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]


class CertificateEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    target: Target
    observed_at: AwareDatetime | None
    valid_from: AwareDatetime | None
    valid_until: AwareDatetime | None
    band: Literal["normal", "warning", "critical", "unknown"]


class CertificateEvidencePage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    job_id: Identifier
    snapshot_id: Identifier | None = None
    collected_at: AwareDatetime | None = None
    verified_snapshot: bool = False
    records: list[CertificateEvidence] = Field(default_factory=list, max_length=PAGE_SIZE)
    start: int = Field(ge=0, le=LAST_START)
    next_start: int = -1
    examined: int = Field(default=0, ge=0, le=PAGE_SIZE)
    limited: bool = True
    checked_at: AwareDatetime
