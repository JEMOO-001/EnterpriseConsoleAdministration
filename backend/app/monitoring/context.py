"""One bounded context request binds fresh native reads to private admission facts."""

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError

from app.core.clock import Clock
from app.monitoring.context_models import UsageLogContextReport, UsageLogContextRequest
from app.monitoring.logs.log_projection import group_logs
from app.monitoring.metrics.hour_statistics import mask_hour_statistics
from app.monitoring.metrics.hour_statistics_models import STATISTIC_UNITS
from app.monitoring.metrics.hour_statistics_storage import UsageHourStatisticsStorage
from app.monitoring.models import LogInspection, LogRequest, UsageRequest
from app.monitoring.service import MonitoringService
from app.monitoring.sources import ServerAdmissionWitness, context_source_refusal
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.comparison import completed_request
from app.monitoring.usage.comparison_storage import UsageComparisonStorage
from app.monitoring.usage.usage_models import UsageReportResult
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database


def completed_context_request(query: UsageLogContextRequest, now: datetime) -> UsageLogContextRequest:
    try:
        if not isinstance(query, UsageLogContextRequest):
            raise ValueError("A typed Server usage hour is required.")
        query = UsageLogContextRequest.model_validate(query.model_dump(warnings=False))
        completed_request(query, now)
        if query.hour_start < now - timedelta(days=90):
            raise ValueError("The completed hour must remain within the supported log window.")
        return query
    except (ValidationError, ValueError, TypeError, OverflowError):
        raise ValueError(
            "Choose a completed aligned UTC Server usage hour within the last 90 days."
        ) from None


def hour_logs(report: LogInspection, query: UsageLogContextRequest) -> LogInspection:
    """Native inclusive end boundaries cannot leak into this typed half-open hour."""
    result = report.model_copy(deep=True)
    end = query.hour_start + timedelta(hours=1)
    original = len(result.result.logs)
    result.result.logs = [log for log in result.result.logs if query.hour_start <= log.time < end]
    if len(result.result.logs) != original:
        result.result.complete = False
        result.result.limitations.append(
            "Typed events outside the half-open selected UTC hour were omitted; scanned counts and source coverage limits remain unchanged."
        )
    result.patterns = group_logs(result.result.logs)
    result.interpretation.append(
        "This is a fresh bounded WARNING/SEVERE Server read for [hour_start, hour_end); native request references are not Console trace IDs."
    )
    return result


class UsageLogContextService:
    DEADLINE_SECONDS = 90.0

    def __init__(
        self,
        monitoring: MonitoringService,
        database: Database,
        actor: Actor,
        confirm: Callable[[], None],
        *,
        clock: Clock | None = None,
    ):
        self._monitoring, self._database, self._actor, self._confirm = monitoring, database, actor, confirm
        self._clock = clock or Clock()

    def _confirm_source(self, witness: ServerAdmissionWitness) -> None:
        self._confirm()
        self._monitoring.confirm_source_configuration(witness.source, witness)
        self._confirm()

    @staticmethod
    def _visible(report: UsageReportResult, query: UsageLogContextRequest) -> None:
        if (
            report.report is None
            or report.report.report_ref != query.report_ref
            or not report.series
            or report.history_source_ref is None
        ):
            raise OperationsError(
                503,
                "HISTORY_SOURCE_NOT_VISIBLE",
                "The current native report could not establish visible series. Retained context was not returned.",
            )

    @staticmethod
    def _resource(report: UsageReportResult, query: UsageLogContextRequest) -> None:
        if not any(
            item.resource_ref == query.resource_ref
            and item.metric == "RequestAvgResponseTime"
            and item.unit == "seconds"
            for item in report.series
        ):
            raise OperationsError(
                404,
                "HISTORY_SERIES_NOT_VISIBLE",
                "The selected average-response series is not currently visible in the native report.",
            )

    @staticmethod
    def _statistic_metrics(report: UsageReportResult, query: UsageLogContextRequest) -> frozenset[str]:
        """Only unique, currently reported metric/unit pairs admit retained values."""
        visible: set[str] = set()
        for metric, unit in STATISTIC_UNITS.items():
            matches = [
                item
                for item in report.series
                if item.resource_ref == query.resource_ref and item.metric == metric
            ]
            if len(matches) == 1 and matches[0].unit == unit:
                visible.add(metric)
        return frozenset(visible)

    async def read(self, query: UsageLogContextRequest) -> UsageLogContextReport:
        self._confirm()
        query = completed_context_request(query, self._clock.now())
        native_query = UsageRequest(source=query.source, report_ref=query.report_ref)
        storage = CollectionStorage(self._database, clock=self._clock)
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                report, witness = await self._monitoring.report_with_witness(native_query)
                self._confirm_source(witness)
                self._visible(report, query)
                # Preserve the existing visible_report's independent early capture behavior.
                await storage.save(self._actor, report, confirm=lambda: self._confirm_source(witness))
                self._resource(report, query)
                comparison = await UsageComparisonStorage(
                    self._database, history_source_ref=report.history_source_ref, clock=self._clock
                ).compare(
                    self._actor,
                    query,
                    source_checked_at=report.checked_at,
                    confirm=lambda: self._confirm_source(witness),
                )
                statistics = await UsageHourStatisticsStorage(
                    self._database, history_source_ref=report.history_source_ref, clock=self._clock
                ).read(
                    self._actor,
                    query,
                    visible_metrics=self._statistic_metrics(report, query),
                    source_checked_at=report.checked_at,
                    confirm=lambda: self._confirm_source(witness),
                )
                self._confirm_source(witness)
                logs, log_witness = await self._monitoring.logs_with_witness(
                    LogRequest(
                        source=query.source,
                        level="WARNING",
                        from_time=query.hour_start,
                        to_time=query.hour_start + timedelta(hours=1),
                    ),
                    expected_witness=witness,
                )
                if log_witness != witness:
                    raise context_source_refusal()
                self._confirm_source(witness)
                logs = hour_logs(logs, query)
                saved = await storage.save(self._actor, logs, confirm=lambda: self._confirm_source(witness))
                self._confirm_source(witness)
                final_report, final_witness = await self._monitoring.report_with_witness(
                    native_query, expected_witness=witness
                )
                if final_witness != witness:
                    raise context_source_refusal()
                self._visible(final_report, query)
                self._resource(final_report, query)
                await self._monitoring.revalidate_source(witness)
                self._confirm_source(witness)
                checked_at = self._clock.now()
                statistics = mask_hour_statistics(
                    statistics,
                    self._statistic_metrics(final_report, query),
                    now=checked_at,
                )
                return UsageLogContextReport(
                    hour_statistics=statistics,
                    comparison=comparison,
                    logs=saved.report.model_copy(update={"retained_id": saved.id}),
                    checked_at=checked_at,
                )
        except TimeoutError:
            self._confirm()
            raise OperationsError(
                504,
                "LOG_CONTEXT_TIMEOUT",
                "The overall Server hour context deadline expired; the combined result was withheld.",
            ) from None
