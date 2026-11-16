"""Selected-hour statistics through real ASGI, private migrated storage and native reads."""

import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.inventory.registry import TargetRegistry
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.usage_models import ReportDescriptor, UsagePoint, UsageReportResult, UsageSeries
from app.operations.records import Actor
from app.storage.schema import monitoring_collections
from tests.operations_support import ManualClock, browser, console, ok, sign_in
from tests.test_monitoring_api import SERVER
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_log_context_api import completed_hour, pool_clear, serve_logs
from tests.test_monitoring_usage_comparison import REF, RESOURCE, SOURCE, parameters

pytestmark = pytest.mark.usefixtures("portal")
ENDPOINT = "/api/monitoring/history/log-context"
CATALOG = "/server/admin/usagereports"
DEFINITION = CATALOG + "/private-report-name"
DATA = DEFINITION + "/data"
LOGS = "/server/admin/logs/query"
PRIVATE = "PRIVATE_HOUR_STATISTICS_RAW_RESOURCE_MACHINE_SENTINEL"
UNITS = {
    "RequestCount": "requests",
    "RequestsFailed": "requests",
    "RequestsTimedOut": "requests",
    "RequestMaxResponseTime": "seconds",
    "ServiceRunningInstancesMax": "instances",
}
ALL_METRICS = (*UNITS, "RequestAvgResponseTime")
UNKNOWN_FIELDS = (
    "value",
    "covered_seconds",
    "native_slices",
    "missing_slices",
    "excluded_slices",
    "observed_at",
)


def serve_statistics(peer, start, *, metrics=ALL_METRICS, other_metrics=()):
    """Current samples establish visibility, separately from the selected retained hour."""
    queries = [{"resourceURIs": ["services/private.MapServer"], "metrics": list(metrics)}]
    if other_metrics:
        queries.append({"resourceURIs": ["services/other.MapServer"], "metrics": list(other_metrics)})
    definition = {
        "reportname": "private-report-name",
        "since": "LAST_DAY",
        "aggregationInterval": 30,
        "queries": queries,
        "private": PRIVATE,
    }
    rows = [
        {
            "resourceURI": resource,
            "metric-type": metric,
            "data": [987654321],
            "machine": PRIVATE,
        }
        for resource, supported in (
            ("services/private.MapServer", metrics),
            ("services/other.MapServer", other_metrics),
        )
        for metric in supported
    ]
    peer.overrides[CATALOG] = lambda _: ok({"metrics": [definition]})
    peer.overrides[DEFINITION] = lambda _: ok(definition)
    peer.overrides[DATA] = lambda _: ok(
        {
            "report": {
                "reportname": "private-report-name",
                "time-slices": [int((start + timedelta(hours=2)).timestamp() * 1000)],
                "report-data": [rows],
                "private": PRIVATE,
            }
        }
    )


async def seed_statistics(app, start, samples=None):
    samples = samples or {
        "RequestCount": (0, 4, 6),
        "RequestsFailed": (0, 7, 8),
        "RequestsTimedOut": (0, 9, 10),
        "RequestMaxResponseTime": (0, 1.5, 2.5),
        "ServiceRunningInstancesMax": (0, 3, 4),
    }
    clock = ManualClock(datetime.now(UTC) - timedelta(seconds=1))
    report = UsageReportResult(
        target="gis",
        history_source_ref=SOURCE,
        checked_at=clock.now(),
        complete=True,
        report=ReportDescriptor(report_ref=REF, period="LAST_DAY", metrics=list(samples)),
        series=[
            UsageSeries(
                resource_ref=RESOURCE,
                metric=metric,
                unit=UNITS[metric],
                points=[
                    UsagePoint(
                        end_at=start + timedelta(minutes=30 * index),
                        value=value,
                        missing="not_reported" if value is None else None,
                    )
                    for index, value in enumerate(values)
                ],
            )
            for metric, values in samples.items()
        ],
    )
    await CollectionStorage(app.state.operations.database, clock=clock).save(
        Actor.of(app.state.operations.portal_url, "alice"), report, confirm=lambda: None
    )


def statistics_items(response):
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    statistics = response.json()["hour_statistics"]
    assert [item["metric"] for item in statistics["items"]] == list(UNITS)
    assert [item["unit"] for item in statistics["items"]] == list(UNITS.values())
    assert [item["aggregation"] for item in statistics["items"]] == [
        "sum",
        "sum",
        "sum",
        "maximum",
        "maximum",
    ]
    return statistics, {item["metric"]: item for item in statistics["items"]}


def assert_unknown(item, state):
    assert item["state"] == state
    assert all(item[field] is None for field in UNKNOWN_FIELDS)
    assert item["limitations"] == []


def assert_native_budget(peer, before):
    """The existing context has two report reads, one log page and final registration."""
    calls = peer.calls[before:]
    assert Counter(peer.path(request) for request in calls) == {
        "sharing/rest/portals/self": 4,
        "sharing/rest/portals/org1/servers": 4,
        "sharing/rest/generateToken": 3,
        CATALOG: 2,
        DEFINITION: 2,
        DATA: 2,
        LOGS: 1,
    }
    assert all(
        request.method == ("POST" if peer.path(request) == "sharing/rest/generateToken" else "GET")
        for request in calls
    )


async def collection_kinds(app):
    async with app.state.operations.database.transaction() as session:
        return Counter((await session.execute(select(monitoring_collections.c.kind))).scalars())


def test_context_returns_zero_partial_and_missing_hour_statistics_without_additional_native_work(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_statistics(portal, start)
            serve_logs(portal, start)
            await seed_statistics(
                app,
                start,
                {
                    "RequestCount": (0, 0, 0),
                    "RequestsFailed": (0, 3, None),
                    "RequestMaxResponseTime": (0, 4.5, 1),
                    "ServiceRunningInstancesMax": (0, None, 3),
                },
            )
            before = len(portal.calls)
            offset = start.astimezone(datetime.fromisoformat("2026-10-10T00:00:00+03:00").tzinfo)
            response = await client.get(ENDPOINT, params=parameters(offset))
            statistics, items = statistics_items(response)
            assert statistics["source"] == "gis" and statistics["report_ref"] == REF
            assert statistics["resource_ref"] == RESOURCE and statistics["continuity"] == "unknown"
            assert datetime.fromisoformat(statistics["hour_start"]) == start
            assert datetime.fromisoformat(statistics["hour_end"]) == start + timedelta(hours=1)
            assert (
                datetime.fromisoformat(statistics["source_checked_at"])
                <= datetime.fromisoformat(statistics["checked_at"])
                == datetime.fromisoformat(response.json()["checked_at"])
            )
            zero = items["RequestCount"]
            assert zero["state"] == "complete" and zero["value"] == 0
            assert zero["covered_seconds"] == 3600 and zero["native_slices"] == 2
            assert zero["missing_slices"] == zero["excluded_slices"] == 0
            assert zero["limitations"] == [] and zero["observed_at"] is not None
            for metric, value in (("RequestsFailed", 3), ("ServiceRunningInstancesMax", 3)):
                item = items[metric]
                assert item["state"] == "partial" and item["value"] == value
                assert item["covered_seconds"] == 1800 and item["native_slices"] == 2
                assert item["missing_slices"] == 1 and item["excluded_slices"] == 0
                assert {"missing_native_value", "uncovered_bucket_time"} <= set(item["limitations"])
            assert items["RequestMaxResponseTime"]["state"] == "complete"
            assert items["RequestMaxResponseTime"]["value"] == 4.5
            assert_unknown(items["RequestsTimedOut"], "not_retained")
            assert all(
                hidden not in response.text
                for hidden in (
                    PRIVATE,
                    SOURCE,
                    "private-report-name",
                    "private.MapServer",
                    SERVER.public_url,
                    SERVER.admin_url,
                    "987654321",
                    "separate-server-credential",
                )
            )
            assert_native_budget(portal, before)
            assert await collection_kinds(app) == {"usage": 2, "logs": 1}
            pool_clear(app)

    asyncio.run(run())


def test_case_distinct_account_and_retargeted_alias_cannot_inherit_selected_hour_statistics(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as alice, browser(app) as other:
            await sign_in(alice)
            await sign_in(other, "Alice")
            start = completed_hour()
            serve_statistics(portal, start)
            serve_logs(portal, start)
            await seed_statistics(app, start)
            before = len(portal.calls)
            _, owned = statistics_items(await alice.get(ENDPOINT, params=parameters(start)))
            assert owned["RequestCount"]["value"] == 10
            assert_native_budget(portal, before)
            before = len(portal.calls)
            _, foreign = statistics_items(await other.get(ENDPOINT, params=parameters(start)))
            assert all(item["state"] == "not_retained" for item in foreign.values())
            for item in foreign.values():
                assert_unknown(item, "not_retained")
            assert_native_budget(portal, before)

            replacement = SERVER.model_copy(
                update={
                    "public_url": "https://replacement.example/server",
                    "admin_url": "https://replacement.example/server/admin",
                }
            )
            app.state.connections._inventory_registry = TargetRegistry([replacement])
            portal.overrides["sharing/rest/portals/org1/servers"] = lambda _: ok(
                {
                    "servers": [
                        {
                            "id": "replacement",
                            "url": replacement.public_url,
                            "adminUrl": replacement.admin_url,
                        }
                    ]
                }
            )
            original_credentials = portal.overrides["sharing/rest/generateToken"]

            def credentials(request):
                form = parse_qs(request.content.decode())
                if "serverUrl" not in form:
                    return original_credentials(request)
                assert form["serverUrl"] == [replacement.public_url]
                return ok(
                    {
                        "token": "synthetic-replacement-token",
                        "ssl": True,
                        "expires": int((datetime.now(UTC) + timedelta(hours=1)).timestamp() * 1000),
                    }
                )

            portal.overrides["sharing/rest/generateToken"] = credentials
            before = len(portal.calls)
            response = await alice.get(ENDPOINT, params=parameters(start))
            _, retargeted = statistics_items(response)
            for item in retargeted.values():
                assert_unknown(item, "not_retained")
            assert replacement.public_url not in response.text and SOURCE not in response.text
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


def test_currently_hidden_metrics_cannot_expose_retained_values_from_another_resource(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_statistics(
                portal,
                start,
                metrics=tuple(
                    metric for metric in ALL_METRICS if metric not in ("RequestsFailed", "RequestsTimedOut")
                ),
                other_metrics=("RequestsFailed",),
            )
            serve_logs(portal, start)
            await seed_statistics(app, start)
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters(start))
            _, items = statistics_items(response)
            assert_unknown(items["RequestsFailed"], "not_currently_visible")
            assert_unknown(items["RequestsTimedOut"], "not_currently_visible")
            assert items["RequestCount"]["value"] == 10
            assert items["RequestMaxResponseTime"]["value"] == 2.5
            assert items["ServiceRunningInstancesMax"]["value"] == 4
            assert "987654321" not in response.text and PRIVATE not in response.text
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


def test_final_metric_disappearance_masks_only_that_metric_without_another_report_read(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_statistics(portal, start)
            serve_logs(portal, start)
            await seed_statistics(app, start)
            original_logs = portal.overrides[LOGS]

            def hide_metric(request):
                response = original_logs(request)
                serve_statistics(
                    portal,
                    start,
                    metrics=tuple(metric for metric in ALL_METRICS if metric != "RequestsFailed"),
                    other_metrics=("RequestsFailed",),
                )
                return response

            portal.overrides[LOGS] = hide_metric
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters(start))
            _, items = statistics_items(response)
            assert_unknown(items["RequestsFailed"], "not_currently_visible")
            assert {
                metric: item["value"] for metric, item in items.items() if metric != "RequestsFailed"
            } == {
                "RequestCount": 10,
                "RequestsTimedOut": 19,
                "RequestMaxResponseTime": 2.5,
                "ServiceRunningInstancesMax": 4,
            }
            assert all(
                item["state"] == "complete" for metric, item in items.items() if metric != "RequestsFailed"
            )
            assert_native_budget(portal, before)
            assert await collection_kinds(app) == {"usage": 2, "logs": 1}
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["initial", "final"])
def test_statistics_do_not_bypass_required_current_average_series_admission(portal, stage):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_statistics(portal, start)
            serve_logs(portal, start)
            await seed_statistics(app, start)
            if stage == "initial":
                serve_statistics(portal, start, metrics=tuple(UNITS))
            else:
                original_logs = portal.overrides[LOGS]

                def hide_average(request):
                    response = original_logs(request)
                    serve_statistics(portal, start, metrics=tuple(UNITS))
                    return response

                portal.overrides[LOGS] = hide_average
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters(start))
            assert response.status_code == 404 and response.json()["code"] == "HISTORY_SERIES_NOT_VISIBLE"
            assert all(field not in response.json() for field in ("hour_statistics", "comparison", "logs"))
            calls = portal.calls[before:]
            assert sum(portal.path(request) == DATA for request in calls) == (1 if stage == "initial" else 2)
            assert sum(portal.path(request) == LOGS for request in calls) == (0 if stage == "initial" else 1)
            assert all(
                request.method == "GET" for request in calls if portal.path(request).startswith(CATALOG)
            )
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["retarget", "cancel"])
def test_source_change_or_cancellation_after_real_statistics_sql_withholds_payload_and_releases_pool(
    portal, monkeypatch, ending
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_statistics(portal, start)
            serve_logs(portal, start)
            await seed_statistics(app, start)
            reached, release = asyncio.Event(), asyncio.Event()
            original = AsyncSession.execute

            async def hold(session, statement, *args, **kwargs):
                result = await original(session, statement, *args, **kwargs)
                if "GROUP BY usage_history_buckets.series_id" in str(statement):
                    reached.set()
                    await release.wait()
                return result

            monkeypatch.setattr(AsyncSession, "execute", hold)
            before = len(portal.calls)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(start)))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    if ending == "cancel":
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                    else:
                        replacement = SERVER.model_copy(
                            update={
                                "public_url": "https://replacement.example/server",
                                "admin_url": "https://replacement.example/server/admin",
                            }
                        )
                        app.state.connections._inventory_registry = TargetRegistry([replacement])
                        release.set()
                        response = await task
                        assert response.status_code == 503
                        assert response.json()["code"] == "LOG_CONTEXT_SOURCE_NOT_VERIFIED"
                        assert (
                            "hour_statistics" not in response.json() and "comparison" not in response.json()
                        )
                calls = portal.calls[before:]
                assert sum(portal.path(request) == DATA for request in calls) == 1
                assert not any(portal.path(request) == LOGS for request in calls)
                pool_clear(app)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
