"""Private comparison of a fresh native read against one durable logging obligation."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.monitoring.logs.log_debug_identity import LogDebugInspection
from app.monitoring.logs.log_debug_records import LogDebugRecord
from app.monitoring.logs.log_settings_models import LogLevel


@dataclass(frozen=True)
class LogDebugComparison:
    state: Literal["needs_recheck", "active", "conflict", "restored"]
    stage: str
    current_level: LogLevel | None
    dispatch_settled: bool


@dataclass(frozen=True, repr=False)
class LogDebugRecheck:
    """Internal evidence at one read time; the full private record is never an API model."""

    record: LogDebugRecord
    comparison: LogDebugComparison
    checked_at: datetime


def compare_logging(
    record: LogDebugRecord, inspection: LogDebugInspection, *, dispatch_settled: bool
) -> LogDebugComparison:
    if inspection.identity != record.identity or inspection.baseline.source != record.source:
        # A read of a different registration/organization/target is no evidence about this duty.
        return LogDebugComparison("conflict", "source_conflict", None, dispatch_settled)
    baseline = inspection.baseline
    if baseline.matches(record.baseline, record.baseline.previous_level):
        # This proves the previous settings now, not who restored them or whether the POST applied.
        if not dispatch_settled:
            # Client timeout/cancellation is no proof that remote processing ended. Neither
            # elapsed window nor one baseline read may discharge that original uncertainty.
            return LogDebugComparison("needs_recheck", "baseline_unsettled", baseline.level, False)
        return LogDebugComparison("restored", "baseline_confirmed", baseline.level, True)
    if baseline.matches(record.baseline, "FINE"):
        return LogDebugComparison("active", "fine_confirmed", baseline.level, dispatch_settled)
    preserved = baseline.matches(record.baseline, baseline.level)
    return LogDebugComparison(
        "conflict", "level_conflict" if preserved else "settings_conflict", baseline.level, dispatch_settled
    )
