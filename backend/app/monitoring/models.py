"""Browser-facing monitoring selection and bounded, private inspection results."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.monitoring.log_models import LogPattern, LogQuery, LogSourceResult
from app.monitoring.usage_models import UsageQuery

SourceKey = Annotated[str, Field(pattern=r"^(Portal|Console|IIS:[a-f0-9]{40}|[a-z][a-z0-9_-]{0,47})$")]


class MonitoringSource(BaseModel):
    key: str
    label: str
    kind: Literal["portal", "server", "console", "iis"]
    logs: bool = True
    live_tail: bool = True
    usage_reports: bool
    trust: Literal["configured", "registration_unverified"]


class LogRequest(LogQuery):
    source: SourceKey = "Portal"


class UsageRequest(UsageQuery):
    source: SourceKey


class SourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source: SourceKey


class LogInspection(BaseModel):
    retained_id: str | None = None
    checked_at: datetime
    from_time: datetime
    to_time: datetime
    scope: str
    result: LogSourceResult
    patterns: list[LogPattern]
    interpretation: list[str] = Field(
        default_factory=lambda: [
            "Messages are fixed diagnostic summaries inferred from source text; they do not establish a cause.",
            "Opaque machine, service and request references are private aliases, not end-to-end request traces.",
            "A complete result means the bounded source response finished; it does not establish system health.",
            "No logging settings or existing usage reports were changed.",
        ]
    )
