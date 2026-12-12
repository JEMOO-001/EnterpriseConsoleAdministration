"""Typed private diagnostics; arbitrary upstream log messages are not a public contract."""

from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.inventory.models import Observation
from app.monitoring.logs.log_codes import parse_log_codes

LogLevel = Literal["SEVERE", "WARNING", "INFO", "FINE", "VERBOSE", "DEBUG"]


class LogFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    level: LogLevel = "WARNING"
    machine: Annotated[str, Field(max_length=128)] = ""
    service: Annotated[str, Field(max_length=256)] = ""
    user: Annotated[str, Field(max_length=128)] = ""
    request_id: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{0,64}$")] = ""
    text: Annotated[str, Field(max_length=120)] = ""
    component: Literal[
        "", "SHARING", "PORTAL ADMIN", "PORTAL", "ADMIN", "REST", "SERVER", "SOAP", "DATA STORE"
    ] = ""

    @field_validator("machine", "service", "user", "text")
    @classmethod
    def printable_filter(cls, value: str) -> str:
        if not value.isprintable() and value:
            raise ValueError("Log filters require printable text.")
        return value.strip()


class LogQuery(LogFilters):
    codes: Annotated[str, Field(strict=True, max_length=256)] = ""
    from_time: datetime
    to_time: datetime

    @field_validator("codes", mode="before")
    @classmethod
    def canonical_codes(cls, value: object) -> str:
        return parse_log_codes(value).canonical

    @model_validator(mode="after")
    def bounded_window(self) -> "LogQuery":
        if self.from_time.tzinfo is None or self.to_time.tzinfo is None:
            raise ValueError("Log query times require a timezone.")
        if not timedelta(0) < self.to_time - self.from_time <= timedelta(hours=24):
            raise ValueError("Log queries require an increasing window of at most 24 hours.")
        return self


class DiagnosticLog(BaseModel):
    key: str
    target: str
    time: datetime
    level: LogLevel
    code: int | None
    source: str
    machine_ref: str | None
    request_ref: str | None
    service_ref: str | None = None
    pattern: str
    message: str
    pattern_inferred: bool = True
    # Never inferred to be an actual user's complete network trace.
    elapsed_value: float | None
    elapsed_unit: Literal["ms", "unverified"] = "unverified"


class LogSourceResult(BaseModel):
    target: str
    complete: bool = False
    scanned: int = 0
    logs: list[DiagnosticLog] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class LogPattern(BaseModel):
    target: str
    source: str
    level: LogLevel
    code: int | None
    pattern: str
    message: str
    count: int
    first_at: datetime
    last_at: datetime
