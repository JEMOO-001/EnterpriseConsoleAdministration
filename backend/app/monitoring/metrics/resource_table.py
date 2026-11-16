"""One bounded current report admits a private completed-hour resource table."""

import asyncio
import math
import re
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError

from app.core.clock import Clock
from app.monitoring.metrics.hour_statistics import mask_hour_statistics
from app.monitoring.metrics.resource_table_models import (
    MAX_RESOURCE_PAIRS,
    RESOURCE_METRIC_UNITS,
    UsageResourceHourReport,
    UsageResourceHourRequest,
    UsageResourceHourRow,
    completed_resource_hour_request,
    validate_resource_pairs,
)
from app.monitoring.metrics.resource_table_storage import UsageResourceHourStorage
from app.monitoring.models import UsageRequest
from app.monitoring.service import MonitoringService
from app.monitoring.sources import ServerAdmissionWitness, context_source_refusal
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.usage_models import UsageReportResult
from app.monitoring.usage.usage_projection import MAX_POINTS
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database


def _source_not_visible() -> OperationsError:
    return OperationsError(
        503,
        "RESOURCE_HOUR_SOURCE_NOT_VISIBLE",
        "The current native report could not establish a bounded resource selection; the table was withheld.",
    )


class UsageResourceHourService:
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
        self._monitoring, self._database = monitoring, database
        self._actor, self._confirm, self._clock = actor, confirm, clock or Clock()

    def _confirm_source(self, witness: ServerAdmissionWitness) -> None:
        self._confirm()
        self._monitoring.confirm_source_configuration(witness.source, witness)
        self._confirm()

    @staticmethod
    def _native(
        report: UsageReportResult, query: UsageResourceHourRequest, now: datetime
    ) -> UsageReportResult:
        try:
            # Check collection sizes before deep reconstruction of possibly copied models.
            if (
                not isinstance(report, UsageReportResult)
                or type(report.complete) is not bool
                or len(report.series) > MAX_RESOURCE_PAIRS
                or any(len(series.points) > MAX_POINTS for series in report.series)
                or not isinstance(report.history_source_ref, str)
                or re.fullmatch(r"[a-f0-9]{64}", report.history_source_ref) is None
            ):
                raise ValueError("Unbounded native selection.")
            data = report.model_dump(warnings=False)
            data["history_source_ref"] = report.history_source_ref
            result = UsageReportResult.model_validate(data)
            if (
                result.target != query.source
                or result.report is None
                or result.report.report_ref != query.report_ref
                or result.checked_at.tzinfo is None
                or result.checked_at.utcoffset() != timedelta(0)
                or not query.hour_start + timedelta(hours=1) <= result.checked_at <= now
                or any(
                    re.fullmatch(r"resource-[a-f0-9]{16}", series.resource_ref) is None
                    for series in result.series
                )
            ):
                raise ValueError("Native identity or time changed.")
            return result
        except (ValidationError, ValueError, TypeError, AttributeError, OverflowError):
            raise _source_not_visible() from None

    @staticmethod
    def _pairs(report: UsageReportResult) -> frozenset[tuple[str, str]]:
        counts = Counter((item.resource_ref, item.metric) for item in report.series)
        pairs = frozenset(
            (item.resource_ref, item.metric)
            for item in report.series
            if item.metric in RESOURCE_METRIC_UNITS
            and item.unit == RESOURCE_METRIC_UNITS[item.metric]
            and counts[item.resource_ref, item.metric] == 1
        )
        validate_resource_pairs(pairs)
        return pairs

    async def read(self, query: UsageResourceHourRequest) -> UsageResourceHourReport:
        self._confirm()
        previous_now: datetime | None = None
        previous_tick: float | None = None
        started: float | None = None

        def fence(witness: ServerAdmissionWitness | None = None) -> datetime:
            nonlocal previous_now, previous_tick, started
            if witness is None:
                self._confirm()
            else:
                self._confirm_source(witness)
            now, tick = self._clock.now(), self._clock.monotonic()
            if (
                not isinstance(now, datetime)
                or now.tzinfo is None
                or now.utcoffset() != timedelta(0)
                or previous_now is not None
                and now < previous_now
                or type(tick) not in (int, float)
                or not math.isfinite(tick)
                or previous_tick is not None
                and tick < previous_tick
            ):
                raise OperationsError(
                    409,
                    "RESOURCE_HOUR_CLOCK_CHANGED",
                    "The UTC read clock could not be confirmed; the table was withheld.",
                )
            previous_now, previous_tick = now, tick
            if started is None:
                started = tick
            elif tick - started >= self.DEADLINE_SECONDS:
                raise TimeoutError
            completed_resource_hour_request(query, now)
            return now

        query = completed_resource_hour_request(query, fence())
        native_query = UsageRequest(source=query.source, report_ref=query.report_ref)
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                initial, witness = await self._monitoring.report_with_witness(native_query)
                if not isinstance(witness, ServerAdmissionWitness) or witness.source != query.source:
                    raise context_source_refusal()
                initial = self._native(initial, query, fence(witness))
                initial_pairs = self._pairs(initial)

                def confirm() -> None:
                    fence(witness)

                await CollectionStorage(self._database, clock=self._clock).save(
                    self._actor, initial, confirm=confirm
                )
                fence(witness)
                retained = await UsageResourceHourStorage(
                    self._database, history_source_ref=initial.history_source_ref, clock=self._clock
                ).read(
                    self._actor,
                    query,
                    visible_pairs=initial_pairs,
                    source_checked_at=initial.checked_at,
                    confirm=confirm,
                )
                fence(witness)
                final, final_witness = await self._monitoring.report_with_witness(
                    native_query, expected_witness=witness
                )
                if final_witness != witness:
                    raise context_source_refusal()
                final = self._native(final, query, fence(witness))
                if (
                    final.history_source_ref != initial.history_source_ref
                    or final.checked_at < initial.checked_at
                ):
                    raise context_source_refusal()
                final_pairs = self._pairs(final)
                await self._monitoring.revalidate_source(witness)
                checked_at = fence(witness)
                rows = []
                for retained_row in retained:
                    statistics = retained_row.statistics
                    visible = frozenset(
                        metric
                        for resource, metric in initial_pairs & final_pairs
                        if resource == statistics.resource_ref
                    )
                    if visible:
                        rows.append(
                            UsageResourceHourRow(
                                resource_ref=statistics.resource_ref,
                                statistics=mask_hour_statistics(statistics, visible, now=checked_at),
                                average_visible="RequestAvgResponseTime" in visible,
                                average=retained_row.average if "RequestAvgResponseTime" in visible else None,
                            )
                        )
                result = UsageResourceHourReport(
                    source=query.source,
                    report_ref=query.report_ref,
                    hour_start=query.hour_start,
                    hour_end=query.hour_start + timedelta(hours=1),
                    source_checked_at=initial.checked_at,
                    checked_at=checked_at,
                    rows=rows,
                    native_report_complete=initial.complete and final.complete,
                    visibility_changed=initial_pairs != final_pairs,
                )
                fence(witness)
                return result
        except TimeoutError:
            self._confirm()
            raise OperationsError(
                504,
                "RESOURCE_HOUR_TIMEOUT",
                "The overall resource hour read reached its deadline; the table was withheld.",
            ) from None
