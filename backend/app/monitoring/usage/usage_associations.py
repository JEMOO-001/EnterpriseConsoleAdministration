"""Current visible usage resource to explicitly permitted configured metric aliases."""

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from pydantic import ValidationError

from app.core.clock import Clock
from app.monitoring.metrics.metric_collector import MetricSourceAccess
from app.monitoring.metrics.metric_collector_models import MetricCollectionPlan
from app.monitoring.models import UsageRequest
from app.monitoring.service import MonitoringService
from app.monitoring.sources import ServerAdmissionWitness, context_source_refusal
from app.monitoring.usage.usage_association_config import UsageAssociationRegistry
from app.monitoring.usage.usage_association_models import UsageAssociationReport, UsageAssociationRequest
from app.monitoring.usage.usage_models import UsageReportResult
from app.operations.policy import OperationsError
from app.operations.records import Actor

if TYPE_CHECKING:
    from app.core.config import Settings


def _configuration_changed() -> OperationsError:
    return OperationsError(
        409,
        "USAGE_ASSOCIATION_CONFIGURATION_CHANGED",
        "Current source relation configuration could not be confirmed; the result was withheld.",
    )


class UsageAssociationService:
    DEADLINE_SECONDS = 90.0

    def __init__(
        self,
        settings: "Settings",
        monitoring: MonitoringService,
        metric_sources: MetricSourceAccess,
        actor: Actor,
        confirm: Callable[[], None],
        *,
        clock: Clock | None = None,
    ):
        self._settings, self._monitoring, self._metric_sources = settings, monitoring, metric_sources
        self._actor, self._confirm, self._clock = actor, confirm, clock or Clock()

    def _registry(self) -> UsageAssociationRegistry:
        try:
            return UsageAssociationRegistry(
                self._settings.usage_resource_associations,
                server_sources={
                    target.key for target in self._settings.inventory_targets if target.kind == "server"
                },
                host_sources={source.key for source in self._settings.host_metric_sources},
                database_sources={source.key for source in self._settings.database_metric_sources},
            )
        except (ValidationError, ValueError, TypeError, AttributeError):
            raise _configuration_changed() from None

    def _guard(self, snapshot: UsageAssociationRegistry, witness: ServerAdmissionWitness | None) -> None:
        self._confirm()
        if self._registry().signature != snapshot.signature:
            raise _configuration_changed()
        if witness is not None:
            try:
                current = [
                    target for target in self._settings.inventory_targets if target.key == witness.source
                ]
                if (
                    len(current) != 1
                    or current[0].kind != "server"
                    or (current[0].public_url, current[0].admin_url)
                    != (witness.public_url, witness.admin_url)
                ):
                    raise ValueError("Current configured Server endpoints changed.")
            except (ValueError, TypeError, AttributeError):
                raise _configuration_changed() from None
            self._monitoring.confirm_source_configuration(witness.source, witness)
        self._confirm()

    def _now(self, previous: datetime | None = None) -> datetime:
        now = self._clock.now()
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timedelta(0)
            or previous is not None
            and now < previous
        ):
            raise OperationsError(
                409,
                "USAGE_ASSOCIATION_CLOCK_CHANGED",
                "The UTC read clock could not be confirmed; the result was withheld.",
            )
        return now

    def _fence(
        self,
        snapshot: UsageAssociationRegistry,
        previous: datetime,
        witness: ServerAdmissionWitness | None = None,
        selected: tuple[tuple[MetricCollectionPlan, str], ...] = (),
    ) -> datetime:
        self._guard(snapshot, witness)
        now = self._now(previous)
        for plan, fingerprint in selected:
            current = self._metric_sources.fingerprint(
                self._actor, plan, confirm=lambda: self._guard(snapshot, witness)
            )
            if current != fingerprint:
                raise OperationsError(
                    403,
                    "METRIC_SOURCE_CHANGED",
                    "The configured metric source changed during the source relation read.",
                )
        self._guard(snapshot, witness)
        return self._now(now)

    @staticmethod
    def _visible(report: UsageReportResult, query: UsageAssociationRequest, now: datetime) -> None:
        if (
            report.target != query.source
            or not isinstance(report.checked_at, datetime)
            or report.checked_at.tzinfo is None
            or report.checked_at.utcoffset() != timedelta(0)
            or report.checked_at > now
            or report.report is None
            or report.report.report_ref != query.report_ref
            or not report.series
            or report.history_source_ref is None
        ):
            raise OperationsError(
                503,
                "USAGE_ASSOCIATION_SOURCE_NOT_VISIBLE",
                "The current native report could not establish visible usage series; relations were withheld.",
            )
        if not any(
            item.resource_ref == query.resource_ref
            and item.metric == "RequestAvgResponseTime"
            and item.unit == "seconds"
            for item in report.series
        ):
            raise OperationsError(
                404,
                "USAGE_ASSOCIATION_RESOURCE_NOT_VISIBLE",
                "The selected average-response resource is not currently visible in the native report.",
            )

    async def read(self, query: UsageAssociationRequest) -> UsageAssociationReport:
        self._confirm()
        try:
            if not isinstance(query, UsageAssociationRequest):
                raise ValueError("A typed native resource selection is required.")
            query = UsageAssociationRequest.model_validate(query.model_dump(warnings=False))
        except (ValidationError, ValueError, TypeError, AttributeError):
            raise ValueError("Choose a current visible Server report and native resource.") from None
        snapshot, now = self._registry(), self._now()
        native_query = UsageRequest(source=query.source, report_ref=query.report_ref)
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                now = self._fence(snapshot, now)
                report, witness = await self._monitoring.report_with_witness(native_query)
                if not isinstance(witness, ServerAdmissionWitness) or witness.source != query.source:
                    raise context_source_refusal()
                now = self._fence(snapshot, now, witness)
                self._visible(report, query, now)
                relation = snapshot.resolve(query.source, query.resource_ref)
                selected = []
                for plan in relation.metrics if relation is not None else ():
                    # No await separates the initial selections; their full grant
                    # and fingerprint set is fenced together before the next read.
                    now = self._fence(snapshot, now, witness)
                    try:
                        fingerprint = self._metric_sources.fingerprint(
                            self._actor, plan, confirm=lambda: self._guard(snapshot, witness)
                        )
                    except OperationsError as error:
                        if (error.status, error.code) not in (
                            (403, "METRIC_COLLECTION_GRANT"),
                            (409, "METRIC_RUNTIME_NOT_CONFIGURED"),
                        ):
                            raise
                    else:
                        selected.append((plan, fingerprint))
                selections = tuple(selected)
                now = self._fence(snapshot, now, witness, selections)
                final_report, final_witness = await self._monitoring.report_with_witness(
                    native_query, expected_witness=witness
                )
                if final_witness != witness:
                    raise context_source_refusal()
                now = self._fence(snapshot, now, witness, selections)
                self._visible(final_report, query, now)
                await self._monitoring.revalidate_source(witness)
                now = self._fence(snapshot, now, witness, selections)
                result = UsageAssociationReport(
                    source=query.source,
                    report_ref=query.report_ref,
                    resource_ref=query.resource_ref,
                    source_checked_at=final_report.checked_at,
                    checked_at=now,
                    destinations=[plan for plan, _ in selections],
                )
                self._fence(snapshot, now, witness, selections)
                return result
        except TimeoutError:
            self._confirm()
            raise OperationsError(
                504,
                "USAGE_ASSOCIATION_TIMEOUT",
                "The overall source relation read reached its deadline; the result was withheld.",
            ) from None
