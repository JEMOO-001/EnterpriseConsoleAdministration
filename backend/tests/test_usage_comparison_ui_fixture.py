"""Local UI comparison fixture uses real private storage and current report admission."""

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.auth.browser import BrowserBoundary
from app.monitoring.models import UsageRequest
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.comparison_storage import UsageComparisonRepository
from app.monitoring.usage.usage_models import UsagePoint
from app.operations.records import Actor
from app.storage.schema import usage_history_buckets as buckets
from app.storage.schema import usage_history_series as series
from tests import fixture_usage_comparison, ui_fixture
from tests.fixture_usage_comparison import (
    COMPARISON_FIXTURE_LABEL,
    COMPARISON_REPORT_NAME,
    COMPARISON_REPORT_REF,
    COMPARISON_RESOURCE,
    COMPARISON_RESOURCE_REF,
    FixtureUsageComparison,
    completed_hour_start,
)
from tests.inventory_fixture import SERVER
from tests.operations_support import browser, mutation, persisted_text, table

ENDPOINT = "/api/monitoring/history/comparison"


@pytest.fixture
def synthetic_comparison(monkeypatch):
    start = completed_hour_start()
    monkeypatch.setattr(fixture_usage_comparison, "completed_hour_start", lambda now=None: start)
    monkeypatch.setenv("CONSOLE_FIXTURE_USAGE_COMPARISON", "true")
    calls = []
    original = ui_fixture.handler

    def record(request):
        calls.append(request)
        return original(request)

    monkeypatch.setattr(ui_fixture, "handler", record)
    return start, calls


def selection(hour: datetime, **changes):
    return {
        "source": SERVER["key"],
        "report_ref": COMPARISON_REPORT_REF,
        "resource_ref": COMPARISON_RESOURCE_REF,
        "hour_start": hour.isoformat(),
        **changes,
    }


async def sign_in(client, username="fixture-owner"):
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    response = await client.post(
        "/api/auth/login",
        json={"username": username, "password": "fixture-password"},
        headers=mutation(csrf, ui_fixture.ORIGIN),
    )
    assert response.status_code == 200


def test_seeded_fixture_comparison_uses_weighted_native_hours_and_private_prior_evidence(
    synthetic_comparison, isolated_operation_storage
):
    start, calls = synthetic_comparison
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as reader:
            calls.clear()
            assert (await owner.get(ENDPOINT, params=selection(start))).status_code == 403
            assert calls == []
            await sign_in(owner)
            await sign_in(reader, "fixture-reader")
            catalog = await owner.get("/api/monitoring/reports", params={"source": SERVER["key"]})
            assert catalog.status_code == 200
            reports = catalog.json()["reports"]
            assert len(reports) == 2
            assert any(row["report_ref"] == COMPARISON_REPORT_REF for row in reports)
            original_report = next(row for row in reports if row["report_ref"] != COMPARISON_REPORT_REF)
            assert set(original_report["metrics"]) == {
                "RequestCount",
                "RequestAvgResponseTime",
                "ServiceRunningInstancesMax",
            }
            calls.clear()
            response = await owner.get(ENDPOINT, params=selection(start))
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            body = response.json()
            assert body["metric"] == "RequestAvgResponseTime" and body["unit"] == "seconds"
            assert body["resolution"] == "hourly" and body["continuity"] == "unknown"
            assert body["comparison_availability"] == "available"
            assert body["selected"]["eligible"] and body["selected"]["value_seconds"] == pytest.approx(2.1)
            assert body["baseline"]["sample_count"] == 10 and body["baseline"]["excluded_count"] == 2
            assert body["baseline"]["minimum_samples"] == 5
            assert body["baseline"]["median_seconds"] == pytest.approx(0.48)
            assert len(body["prior_hours"]) == 12
            assert [row["eligible"] for row in body["prior_hours"]] == [
                week not in (3, 9) for week in range(1, 13)
            ]
            for week, row in enumerate(body["prior_hours"], 1):
                assert datetime.fromisoformat(row["start_at"]) == start - timedelta(weeks=week)
                assert datetime.fromisoformat(row["end_at"]) <= start
            assert body["percent_difference"] == pytest.approx(337.5)
            assert body["absolute_difference_seconds"] == pytest.approx(1.62)
            assert body["percent_unavailable_reason"] is None
            assert calls and all(call.url.host in {"fixture.test", "admin.fixture.test"} for call in calls)
            report_calls = [call for call in calls if "/usagereports" in call.url.path]
            assert len(report_calls) == 3 and all(call.method == "GET" for call in report_calls)
            assert app.state.performance_probe_fixture.requests == ()
            for hidden in (
                COMPARISON_REPORT_NAME,
                COMPARISON_RESOURCE,
                SERVER["admin_url"],
                "fixture-password",
            ):
                assert hidden not in response.text
            trace_id = response.headers["x-console-trace-id"]
            assert (await reader.get(f"/api/traces/{trace_id}")).status_code == 404
            private = await reader.get(ENDPOINT, params=selection(start))
            assert private.status_code == 200
            result = private.json()
            assert result["selected"]["eligible"]
            assert result["comparison_availability"] == "insufficient_history"
            assert result["baseline"]["sample_count"] == 0
            assert result["baseline"]["median_seconds"] is None
            assert all(
                not hour["eligible"] and hour["value_seconds"] is None for hour in result["prior_hours"]
            )
            source_ref = hashlib.sha256(f"{SERVER['public_url']}\0{SERVER['admin_url']}".encode()).hexdigest()
            assert source_ref not in response.text + private.text
            async with app.state.operations.database.transaction() as session:
                identities = (
                    (
                        await session.execute(
                            select(series.c.source_ref)
                            .where(series.c.report_ref == COMPARISON_REPORT_REF)
                            .distinct()
                        )
                    )
                    .scalars()
                    .all()
                )
                assert identities == [source_ref]

    asyncio.run(run())
    persisted = persisted_text(isolated_operation_storage)
    assert COMPARISON_FIXTURE_LABEL in persisted
    assert COMPARISON_REPORT_NAME not in persisted and COMPARISON_RESOURCE not in persisted
    assert "fixture-password" not in persisted


def test_fixture_seeding_is_idempotent_and_preserves_a_real_captured_correction(
    synthetic_comparison, isolated_operation_storage
):
    start, _ = synthetic_comparison
    app = ui_fixture.app
    corrected_hour = start - timedelta(weeks=1)

    async def payload(database):
        async with database.transaction() as session:
            owned = select(series.c.id).where(
                series.c.actor_key == "fixture-owner",
                series.c.report_ref == COMPARISON_REPORT_REF,
                series.c.resource_ref == COMPARISON_RESOURCE_REF,
                series.c.metric == "RequestAvgResponseTime",
            )
            return (
                await session.execute(
                    select(buckets.c.payload).where(
                        buckets.c.series_id.in_(owned),
                        buckets.c.resolution == "hourly",
                        buckets.c.end_at == corrected_hour + timedelta(hours=1),
                    )
                )
            ).scalar_one()

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            # Resolve the browser lease through the actual boundary and current store.
            cookie = owner.cookies[BrowserBoundary(ui_fixture.ORIGIN).cookie_name]
            lease = app.state.auth_service.operator(cookie, activity=False)
            report = await app.state.connections.for_session(lease).monitoring.report(
                UsageRequest(source=SERVER["key"], report_ref=COMPARISON_REPORT_REF)
            )
            report.checked_at = datetime.now(UTC)
            for item in report.series:
                item.points = [
                    UsagePoint(
                        end_at=corrected_hour + timedelta(minutes=offset),
                        value=value,
                        missing="not_reported" if value is None else None,
                    )
                    for offset, value in zip(
                        (0, 30, 60),
                        [0, 10, 30] if item.metric == "RequestCount" else [None, 9.9, 9.9],
                        strict=True,
                    )
                ]
            await CollectionStorage(app.state.operations.database).save(
                Actor.of(ui_fixture.PORTAL, lease.username), report, confirm=lease.confirm
            )
            before = await payload(app.state.operations.database)
            count = table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections")
            # Every previously populated hour is skipped, including this newer native correction.
            await FixtureUsageComparison(ui_fixture.PORTAL, ui_fixture.ORIGIN).seed(
                app.state.operations.database,
                app.state.connections,
                app.state.connections._http,
            )
            assert await payload(app.state.operations.database) == before
            assert table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections") == count
        async with app.router.lifespan_context(app):
            assert await payload(app.state.operations.database) == before
            assert table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections") == count

    asyncio.run(run())


def test_selected_unknown_and_unconfigured_source_are_honest_without_external_contact(synthetic_comparison):
    start, calls = synthetic_comparison
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            # Week three has unknown native values while eight earlier eligible
            # same-weekday/hour slots still establish the minimum comparison cohort.
            missing = await owner.get(ENDPOINT, params=selection(start - timedelta(weeks=3)))
            assert missing.status_code == 200
            result = missing.json()
            assert result["comparison_availability"] == "selected_hour_unavailable"
            assert result["baseline"]["sample_count"] == 8
            assert not result["selected"]["eligible"] and result["selected"]["value_seconds"] is None
            assert result["absolute_difference_seconds"] is None and result["percent_difference"] is None
            calls.clear()
            unknown = await owner.get(ENDPOINT, params=selection(start, source="unconfigured-fixture"))
            assert unknown.status_code == 503
            assert unknown.json()["code"] == "HISTORY_SOURCE_NOT_VISIBLE"
            assert calls == []
            assert app.state.performance_probe_fixture.requests == ()

    asyncio.run(run())


def test_comparison_fixture_seeding_is_disabled_without_explicit_test_flag(
    monkeypatch, isolated_operation_storage
):
    monkeypatch.delenv("CONSOLE_FIXTURE_USAGE_COMPARISON", raising=False)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            assert table(isolated_operation_storage, "SELECT count(*) FROM usage_history_series") == [(0,)]
            assert table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections") == [(0,)]
            await sign_in(owner)
            response = await owner.get(ENDPOINT, params=selection(completed_hour_start()))
            assert response.status_code == 200
            body = response.json()
            assert body["comparison_availability"] == "insufficient_history"
            assert body["baseline"]["sample_count"] == 0
            assert body["selected"]["eligible"] and body["selected"]["value_seconds"] == pytest.approx(2.1)

    asyncio.run(run())


def test_fixture_current_visibility_failure_precedes_retained_lookup(
    synthetic_comparison, monkeypatch, isolated_operation_storage
):
    start, calls = synthetic_comparison
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            before = table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections")
            native_reader = ui_fixture.monitoring_response

            def missing_report(request, username):
                if request.url.path.endswith("/usagereports"):
                    # The current catalog no longer exposes the seeded report.
                    return httpx.Response(200, json={"metrics": []})
                return native_reader(request, username)

            async def forbidden_lookup(*args, **kwargs):
                raise AssertionError(
                    "Retained private comparison was read without current report visibility."
                )

            monkeypatch.setattr(ui_fixture, "monitoring_response", missing_report)
            monkeypatch.setattr(UsageComparisonRepository, "read", forbidden_lookup)
            calls.clear()
            response = await owner.get(ENDPOINT, params=selection(start))
            assert response.status_code == 503
            assert response.json()["code"] == "HISTORY_SOURCE_NOT_VISIBLE"
            assert table(isolated_operation_storage, "SELECT count(*) FROM monitoring_collections") == before
            assert any(call.url.path.endswith("/usagereports") for call in calls)
            assert not any(call.url.path.endswith(f"/{COMPARISON_REPORT_NAME}/data") for call in calls)
            assert app.state.performance_probe_fixture.requests == ()

    asyncio.run(run())
