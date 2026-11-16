"""One bounded owner/source query and a deliberately narrow public capture projection."""

import re
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import LargeBinary, and_, case, cast, func, select

from app.core.clock import Clock
from app.inventory.targets import TrustedTarget
from app.monitoring.hosts.database_models import DatabaseMetricResult
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_history_models import (
    MetricCaptureHistory,
    MetricCaptureHistoryRequest,
    MetricCaptureSnapshot,
    MetricCaptureWindows,
    completed_capture_hour,
)
from app.monitoring.metrics.metric_schema import metric_collections as collections
from app.monitoring.metrics.metric_storage import MetricCollectionRepository
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database

MAX_CAPTURE_BYTES = 8 * 1024 * 1024


def _invalid_evidence() -> OperationsError:
    return OperationsError(
        503,
        "METRIC_HISTORY_INVALID",
        "Retained metric capture evidence could not be validated and was withheld.",
    )


def _utc(value: datetime) -> bool:
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() == timedelta(0)


class MetricCaptureHistoryStorage:
    def __init__(self, database: Database, *, clock: Clock | None = None):
        self._database, self._clock = database, clock or Clock()

    def _admit(
        self,
        query: MetricCaptureHistoryRequest,
        previous: datetime,
        confirm: Callable[[], None],
    ) -> datetime:
        confirm()
        now = self._clock.now()
        try:
            if not _utc(previous) or not _utc(now) or now < previous:
                raise ValueError("The capture read clock changed.")
            completed_capture_hour(query, now)
        except ValueError:
            raise OperationsError(
                409,
                "METRIC_HISTORY_CLOCK_CHANGED",
                "The capture hour or UTC clock changed while reading. Choose a retained completed hour again.",
            ) from None
        return now

    @staticmethod
    def _project(row, query: MetricCaptureHistoryRequest, now: datetime) -> MetricCaptureSnapshot:
        try:
            if (
                not isinstance(row.report, str)
                or len(row.report.encode()) > MetricCollectionRepository.MAX_BYTES
            ):
                raise ValueError("Invalid bounded metric evidence.")
            saved = StoredMetricCollection.model_validate_json(row.report)
            if (
                saved.id != row.id
                or saved.kind != row.kind
                or saved.kind != query.kind
                or saved.source != row.source
                or saved.source != query.source
                or saved.collected_at != row.collected_at
                or not _utc(saved.collected_at)
                or not _utc(row.collected_at)
                or not _utc(saved.checked_at)
                or not _utc(saved.report.checked_at)
                or saved.checked_at != saved.report.checked_at
                or saved.checked_at > saved.collected_at + timedelta(seconds=60)
                or not query.hour_start <= saved.collected_at < query.hour_start + timedelta(hours=1)
                or saved.collected_at < now - timedelta(days=MetricCollectionRepository.DAYS)
            ):
                raise ValueError("Metric row and payload metadata differ.")
            saved = MetricCollectionRepository.retained(saved, now)
            report = saved.report
            database_metrics, windows, pools = [], None, None
            database_engine, database_scope, stats_reset_at = None, None, None
            if isinstance(report, DatabaseMetricResult):
                database_metrics = report.metrics
                database_engine, database_scope = report.engine, report.scope
                stats_reset_at = report.stats_reset_at
                if stats_reset_at is not None and (
                    not _utc(stats_reset_at)
                    or report.sampled_at is None
                    or stats_reset_at > report.sampled_at
                ):
                    stats_reset_at = None
            elif report.telemetry is not None:
                # Saved labels are projected as captured, never recomputed from configuration.
                pools = report.telemetry.iis_pools
                if report.telemetry.windows is not None:
                    native = report.telemetry.windows
                    windows = MetricCaptureWindows(
                        checked_at=native.checked_at,
                        cpu=native.cpu,
                        memory=native.memory,
                        network=native.network,
                        disk_latency=native.disk_latency,
                        handles=native.handles,
                        restart_indicators=native.restart_indicators,
                    )
            return MetricCaptureSnapshot(
                id=saved.id,
                collected_at=saved.collected_at,
                checked_at=saved.checked_at,
                sampled_at=report.sampled_at,
                availability=report.availability,
                source_complete=report.complete,
                database_metrics=database_metrics,
                database_engine=database_engine,
                database_scope=database_scope,
                stats_reset_at=stats_reset_at,
                windows=windows,
                # The stored host carrier was fully revalidated by retention above.
                clock=None if isinstance(report, DatabaseMetricResult) else report.clock,
                iis_pools=pools,
            )
        except (ValidationError, ValueError, TypeError, AttributeError, OverflowError):
            raise _invalid_evidence() from None

    async def read(
        self,
        actor: Actor,
        query: MetricCaptureHistoryRequest,
        *,
        source_fingerprint: str,
        confirm: Callable[[], None],
    ) -> MetricCaptureHistory:
        # Current grant/source confirmation must precede even opening storage.
        confirm()
        now = self._clock.now()
        query = completed_capture_hour(query, now)
        if (
            not isinstance(source_fingerprint, str)
            or re.fullmatch(r"[a-f0-9]{64}", source_fingerprint) is None
            or TrustedTarget(actor.portal).base_url != actor.portal
        ):
            raise ValueError("A canonical private owner and bounded backend source identity are required.")
        async with self._database.transaction() as session:
            now = self._admit(query, now, confirm)
            selected = (
                select(
                    collections.c.id,
                    collections.c.kind,
                    collections.c.source,
                    collections.c.collected_at,
                    collections.c.report,
                )
                .where(
                    collections.c.portal == actor.portal,
                    collections.c.actor_key == actor.key,
                    collections.c.kind == query.kind,
                    collections.c.source == query.source,
                    collections.c.source_fingerprint == source_fingerprint,
                    collections.c.collected_at >= now - timedelta(days=MetricCollectionRepository.DAYS),
                    collections.c.collected_at >= query.hour_start,
                    collections.c.collected_at < query.hour_start + timedelta(hours=1),
                )
                .order_by(collections.c.collected_at, collections.c.id)
                .limit(MetricCollectionRepository.ACTOR_CAP)
                .subquery()
            )
            # Count bytes in SQL before any report is returned to Python. Text
            # length undercounts Unicode and SQLite text containing a NUL.
            payload_bytes = (
                func.length(cast(selected.c.report, LargeBinary))
                if self._database.engine == "sqlite"
                else func.octet_length(func.convert_to(selected.c.report, "UTF8"))
            )
            scanned_bytes = func.sum(payload_bytes).over()
            rows = (
                await session.execute(
                    select(
                        selected.c.id,
                        selected.c.kind,
                        selected.c.source,
                        selected.c.collected_at,
                        payload_bytes.label("payload_bytes"),
                        scanned_bytes.label("scanned_bytes"),
                        case(
                            (
                                and_(
                                    scanned_bytes <= MAX_CAPTURE_BYTES,
                                    payload_bytes <= MetricCollectionRepository.MAX_BYTES,
                                ),
                                selected.c.report,
                            ),
                            else_=None,
                        ).label("report"),
                    ).order_by(selected.c.collected_at, selected.c.id)
                )
            ).all()
            now = self._admit(query, now, confirm)
            if any(row.scanned_bytes > MAX_CAPTURE_BYTES for row in rows):
                raise OperationsError(
                    503,
                    "METRIC_HISTORY_LIMIT",
                    "Retained metric captures exceeded the bounded history read size and were withheld.",
                )
        # Transaction entry, SQL and commit can each wait. Project only after the
        # last await, sanitizing native timestamps against that final clock.
        now = self._admit(query, now, confirm)
        snapshots = [self._project(row, query, now) for row in rows]
        final_now = self._admit(query, now, confirm)
        if final_now != now:
            snapshots = [self._project(row, query, final_now) for row in rows]
        result = MetricCaptureHistory(
            kind=query.kind,
            source=query.source,
            hour_start=query.hour_start,
            hour_end=query.hour_start + timedelta(hours=1),
            checked_at=final_now,
            snapshots=snapshots,
        )
        confirm()
        return result
