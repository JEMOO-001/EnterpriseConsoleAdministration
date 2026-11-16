"""Synthetic native hourly evidence for local comparison verification only.

Seeding uses the real reader's configured source namespace and the production
collection/history projection. Existing retained hours are never reseeded.
The UI fixture enables this only with CONSOLE_FIXTURE_USAGE_COMPARISON=true;
the preview uses its own fixture-usage-comparison.sqlite3, never production data.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select

from app.auth.connections import ConnectionFactory
from app.auth.limiter import LoginRateLimiter
from app.auth.models import LoginCredentials
from app.auth.service import AuthService
from app.auth.store import SessionStore
from app.clients.portal_auth import PortalAuthClient
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.models import UsageRequest
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.usage_models import UsagePoint, UsageReportResult
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series
from app.storage.schema import usage_native_slices as native
from tests.inventory_fixture import SERVER

COMPARISON_REPORT_NAME = "synthetic-hourly-comparison-report"
COMPARISON_RESOURCE = "services/Synthetic/HourlyComparison.MapServer"
COMPARISON_FIXTURE_LABEL = "Synthetic hourly average comparison — private retained fixture evidence"
COMPARISON_REPORT_REF = opaque_reference(COMPARISON_REPORT_NAME, SERVER["key"], "report")
COMPARISON_RESOURCE_REF = opaque_reference(COMPARISON_RESOURCE, SERVER["key"], "resource")


def completed_hour_start(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(
        hours=1
    )


def comparison_definition() -> dict:
    return {
        "reportname": COMPARISON_REPORT_NAME,
        "since": "LAST_DAY",
        "aggregationInterval": 30,
        "queries": [
            {
                "resourceURIs": [COMPARISON_RESOURCE],
                "metrics": ["RequestCount", "RequestAvgResponseTime"],
            }
        ],
    }


def comparison_data(now: datetime | None = None) -> dict:
    start = completed_hour_start(now)
    return {
        "report": {
            "reportname": COMPARISON_REPORT_NAME,
            "time-slices": [
                int((start + timedelta(minutes=offset)).timestamp() * 1000) for offset in (0, 30, 60)
            ],
            "report-data": [
                [
                    {"resourceURI": COMPARISON_RESOURCE, "metric-type": metric, "data": values}
                    for metric, values in (
                        ("RequestCount", [0, 10, 30]),
                        ("RequestAvgResponseTime", [None, 1.8, 2.2]),
                    )
                ]
            ],
        }
    }


class FixtureUsageComparison:
    """Populate only absent synthetic account/source/report/resource hours."""

    def __init__(self, portal_url: str, origin: str):
        self._portal_url, self._origin = portal_url, origin

    async def seed(self, database: Database, connections: ConnectionFactory, http: httpx.AsyncClient) -> None:
        # A separate short-lived test-only session obtains the exact production namespace.
        # No browser cookie, production identity or real external endpoint is involved.
        auth = AuthService(
            PortalAuthClient(http, self._portal_url, self._origin),
            SessionStore(),
            LoginRateLimiter(),
            self._portal_url,
        )
        status, cookie = auth.status(None)
        record = auth.verify(cookie, status.csrf_token)
        _, signed_in = await auth.login(
            record,
            "synthetic-comparison-seed",
            LoginCredentials.parse({"username": "fixture-owner", "password": "fixture-password"}),
        )
        lease = auth.operator(signed_in, activity=False)
        try:
            report = await connections.for_session(lease).monitoring.report(
                UsageRequest(source=SERVER["key"], report_ref=COMPARISON_REPORT_REF)
            )
            lease.confirm()
            if report.history_source_ref is None or not report.complete or len(report.series) != 2:
                raise RuntimeError("The synthetic comparison report could not establish its native source.")
            start = report.series[0].points[0].end_at
            actor = Actor.of(self._portal_url, lease.username)
            storage = CollectionStorage(database)
            for week in range(1, 13):
                hour = start - timedelta(weeks=week)
                if await self._retained_hour_exists(database, actor, report, hour, confirm=lease.confirm):
                    continue
                historical = report.model_copy(deep=True)
                historical.complete = week != 9
                for item in historical.series:
                    values = (
                        [0, 10, 30]
                        if item.metric == "RequestCount"
                        else [None, 0.2 + week * 0.02, None if week == 3 else 0.4 + week * 0.02]
                    )
                    item.points = [
                        UsagePoint(
                            end_at=hour + timedelta(minutes=offset),
                            value=value,
                            missing="not_reported" if value is None else None,
                        )
                        for offset, value in zip((0, 30, 60), values, strict=True)
                    ]
                await storage.save(actor, historical, confirm=lease.confirm)
                lease.confirm()
            if not await self._retained_hour_exists(database, actor, report, start, confirm=lease.confirm):
                await storage.save(actor, report, confirm=lease.confirm)
                lease.confirm()
        finally:
            # End only the dedicated seed session; the application's browser store is separate.
            lease.reject()

    @staticmethod
    async def _retained_hour_exists(
        database: Database,
        actor: Actor,
        report: UsageReportResult,
        hour: datetime,
        *,
        confirm: Callable[[], None],
    ) -> bool:
        confirm()
        async with database.transaction() as session:
            confirm()
            owned = select(series.c.id).where(
                series.c.portal == actor.portal,
                series.c.actor_key == actor.key,
                series.c.source == report.target,
                series.c.source_ref == report.history_source_ref,
                series.c.report_ref == COMPARISON_REPORT_REF,
                series.c.resource_ref == COMPARISON_RESOURCE_REF,
            )
            # Include the predecessor ending: seeding must not replace a prior correction
            # with the deliberately unknown first native slice in this fixture report.
            exists = False
            for table in (buckets, native):
                found = (
                    await session.execute(
                        select(table.c.series_id)
                        .where(
                            table.c.series_id.in_(owned),
                            table.c.end_at >= hour,
                            table.c.end_at <= hour + timedelta(hours=1),
                        )
                        .limit(1)
                    )
                ).first()
                confirm()
                if found is not None:
                    exists = True
                    break
            confirm()
        confirm()
        return exists
