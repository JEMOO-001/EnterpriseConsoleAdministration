"""Shared safe performance contracts, independent of diagnosis and probe models."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _bounded_duration(value: str) -> str:
    if int(value) > 2**63 - 1:
        raise ValueError("A performance duration requires bounded integer milliseconds.")
    return value


PrivateId = Annotated[str, Field(pattern=r"^[a-fA-F0-9]{32}$")]
DurationMs = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,18})$"), AfterValidator(_bounded_duration)]
HttpStatus = Annotated[int, Field(strict=True, ge=100, le=599)]
ArcgisCode = Annotated[int, Field(strict=True, ge=0, le=2**31 - 1)]


class PerformanceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
