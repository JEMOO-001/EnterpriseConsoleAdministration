"""Transient same-Server/hour context, without a fabricated durable evidence join."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from app.monitoring.metrics.hour_statistics_models import UsageHourStatistics
from app.monitoring.models import LogInspection
from app.monitoring.usage.comparison_models import (
    ComparisonModel,
    UsageComparisonReport,
    UsageComparisonRequest,
)


class UsageLogContextRequest(UsageComparisonRequest):
    source: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]


class UsageLogContextReport(ComparisonModel):
    hour_statistics: UsageHourStatistics | None = None
    comparison: UsageComparisonReport
    logs: LogInspection
    checked_at: AwareDatetime
    source_association: Literal["unknown"] = "unknown"
    interpretation: list[str] = Field(
        default_factory=lambda: [
            "These fresh warning and severe logs are same-Server/time context for one completed UTC hour; they do not establish a cause of response time.",
            "Selected service association, physical machine identity, historical continuity, resets and clock synchronization remain unknown.",
            "Current configured endpoints, Portal organization and registration were matched at admission and final checks; intermediate changes were not continuously observed.",
            "The log window is half-open [hour_start, hour_end). The three-page/600-row scan bound and retained omissions remain visible; empty or partial logs do not establish health.",
            "Usage resource and log service references use different private namespaces and are not joined. No host or database mapping was inferred or contacted.",
            "This combined view is transient. Separately committed private usage/log snapshots may remain after a later refusal or cancellation and do not retain this combined admission witness.",
        ]
    )
