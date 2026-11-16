"""Current native visibility fences one private completed-hour table on migrated storage."""

import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.metrics.resource_table_storage import UsageResourceHourStorage
from app.monitoring.storage import CollectionStorage
from app.monitoring.usage.usage_models import ReportDescriptor, UsagePoint, UsageReportResult, UsageSeries
from app.operations.records import Actor
from tests.operations_support import (
    ManualClock,
    browser,
    console,
    ok,
    persisted_text,
    sign_in,
    sign_out,
)
from tests.test_hour_statistics_context_api import (
    ALL_METRICS,
    CATALOG,
    DATA,
    DEFINITION,
    UNITS,
    assert_unknown,
    collection_kinds,
    seed_statistics,
    serve_statistics,
)
from tests.test_monitoring_api import SERVER
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_log_context_api import completed_hour, pool_clear
from tests.test_monitoring_usage_comparison import REF, RESOURCE, SOURCE

pytestmark = pytest.mark.usefixtures("portal")
ENDPOINT = "/api/monitoring/history/resource-hour"
PRIVATE = "PRIVATE_RESOURCE_HOUR_RAW_MACHINE_PATH_SENTINEL"
OTHER = opaque_reference("services/other.MapServer", "gis", "resource")


def parameters(start, **changes):
    return {"source": "gis", "report_ref": REF, "hour_start": start.isoformat(), **changes}


def resource_ref(path):
    return opaque_reference(path, "gis", "resource")


def serve_resources(peer, start, resources):
    """Expose only current native pairs; current samples cannot supply the selected past hour."""
    definition = {
        "reportname": "private-report-name",
        "since": "LAST_DAY",
        "aggregationInterval": 30,
        "queries": [
            {"resourceURIs": [resource], "metrics": list(metrics)} for resource, metrics in resources.items()
        ],
        "private": PRIVATE,
    }
    rows = [
        {
            "resourceURI": resource,
            "metric-type": metric,
            "data": [987654321],
            "machine": PRIVATE,
        }
        for resource, metrics in resources.items()
        for metric in metrics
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


async def seed_counts(app, start, resources):
    clock = ManualClock(datetime.now(UTC) - timedelta(seconds=1))
    report = UsageReportResult(
        target="gis",
        history_source_ref=SOURCE,
        checked_at=clock.now(),
        complete=True,
        report=ReportDescriptor(report_ref=REF, period="LAST_DAY", metrics=["RequestCount"]),
        series=[
            UsageSeries(
                resource_ref=resource_ref(resource),
                metric="RequestCount",
                unit="requests",
                points=[
                    UsagePoint(end_at=start + timedelta(minutes=30 * index), value=value)
                    for index, value in enumerate((0, count, count))
                ],
            )
            for resource, count in resources.items()
        ],
    )
    await CollectionStorage(app.state.operations.database, clock=clock).save(
        Actor.of(app.state.operations.portal_url, "alice"), report, confirm=lambda: None
    )


async def seed_average(app, start, *, averages=(0, 2, 20), counts=(0, 9, 1), count_minutes=30):
    """Materialize weighted hours from real native intervals, separately from current visibility."""
    clock = ManualClock(datetime.now(UTC) - timedelta(seconds=1))
    samples = {"RequestAvgResponseTime": ("seconds", averages, 30)}
    if counts is not None:
        samples["RequestCount"] = ("requests", counts, count_minutes)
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
                unit=unit,
                points=[
                    UsagePoint(
                        end_at=start + timedelta(minutes=minutes * index),
                        value=value,
                        missing="not_reported" if value is None else None,
                    )
                    for index, value in enumerate(values)
                ],
            )
            for metric, (unit, values, minutes) in samples.items()
        ],
    )
    await CollectionStorage(app.state.operations.database, clock=clock).save(
        Actor.of(app.state.operations.portal_url, "alice"), report, confirm=lambda: None
    )


def table_rows(response):
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["source"] == "gis" and body["report_ref"] == REF
    assert body["coverage"] == "not_established"
    assert body["ranking_scope"] == "returned_currently_visible_resources"
    assert body["continuity"] == "unknown"
    refs = [row["resource_ref"] for row in body["rows"]]
    assert refs == sorted(set(refs)) and len(refs) <= 40
    for row in body["rows"]:
        statistics = row["statistics"]
        assert statistics["resource_ref"] == row["resource_ref"]
        assert statistics["continuity"] == "unknown"
        assert [item["metric"] for item in statistics["items"]] == list(UNITS)
        for field in (
            "source",
            "report_ref",
            "hour_start",
            "hour_end",
            "source_checked_at",
            "checked_at",
        ):
            assert statistics[field] == body[field]
        assert type(row["average_visible"]) is bool
        average = row["average"]
        if row["average_visible"]:
            assert average["metric"] == "RequestAvgResponseTime"
            assert average["unit"] == "seconds"
            assert average["aggregation"] == "request_weighted_mean"
            assert average["start_at"] == body["hour_start"]
            assert average["end_at"] == body["hour_end"]
            assert type(average["eligible"]) is bool
            if average["eligible"]:
                assert average["reason"] == "eligible" and average["value_seconds"] >= 0
            else:
                assert average["reason"] != "eligible" and average["value_seconds"] is None
        else:
            assert average is None
    return body, {row["resource_ref"]: row for row in body["rows"]}


def items(row):
    return {item["metric"]: item for item in row["statistics"]["items"]}


def assert_native_budget(peer, before):
    """Two report reads and final registration have constant contacts regardless of row count."""
    calls = peer.calls[before:]
    assert Counter(peer.path(request) for request in calls) == {
        "sharing/rest/portals/self": 3,
        "sharing/rest/portals/org1/servers": 3,
        "sharing/rest/generateToken": 2,
        CATALOG: 2,
        DEFINITION: 2,
        DATA: 2,
    }
    assert all(
        request.method == ("POST" if peer.path(request) == "sharing/rest/generateToken" else "GET")
        for request in calls
    )


def test_table_preserves_zero_partial_unknown_and_scrubs_native_private_fields(
    portal, isolated_operation_storage
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_resources(
                portal,
                start,
                {
                    "services/private.MapServer": ALL_METRICS,
                    "services/other.MapServer": ("RequestCount",),
                },
            )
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
            response = await client.get(ENDPOINT, params=parameters(start))
            body, rows = table_rows(response)
            assert datetime.fromisoformat(body["hour_start"]) == start
            assert datetime.fromisoformat(body["hour_end"]) == start + timedelta(hours=1)
            assert body["native_report_complete"] and not body["visibility_changed"]
            assert set(rows) == {RESOURCE, OTHER}
            owned = items(rows[RESOURCE])
            assert rows[RESOURCE]["average_visible"] and not rows[OTHER]["average_visible"]
            average = rows[RESOURCE]["average"]
            assert not average["eligible"] and average["reason"] == "not_retained"
            assert average["value_seconds"] is None and average["observed_at"] is None
            assert rows[OTHER]["average"] is None
            zero = owned["RequestCount"]
            assert zero["state"] == "complete" and zero["value"] == 0
            assert zero["covered_seconds"] == 3600 and zero["native_slices"] == 2
            for metric in ("RequestsFailed", "ServiceRunningInstancesMax"):
                partial = owned[metric]
                assert partial["state"] == "partial" and partial["value"] == 3
                assert partial["covered_seconds"] == 1800 and partial["missing_slices"] == 1
            assert owned["RequestMaxResponseTime"]["value"] == 4.5
            assert_unknown(owned["RequestsTimedOut"], "not_retained")
            other = items(rows[OTHER])
            assert_unknown(other["RequestCount"], "not_retained")
            for metric in tuple(UNITS)[1:]:
                assert_unknown(other[metric], "not_currently_visible")
            assert all(
                hidden not in response.text
                for hidden in (
                    PRIVATE,
                    SOURCE,
                    "private-report-name",
                    "private.MapServer",
                    "other.MapServer",
                    SERVER.public_url,
                    SERVER.admin_url,
                    "987654321",
                    "separate-server-credential",
                )
            )
            assert_native_budget(portal, before)
            assert await collection_kinds(app) == {"usage": 2}
            stored = persisted_text(isolated_operation_storage)
            assert PRIVATE not in stored and "separate-server-credential" not in stored
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("count", [1, 40])
def test_one_or_forty_current_resource_pairs_keep_fixed_native_budget_and_exact_rows(portal, count):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            resources = {f"services/table-{index:02}.MapServer": index for index in range(count)}
            serve_resources(portal, start, {resource: ("RequestCount",) for resource in resources})
            await seed_counts(app, start, resources)
            before = len(portal.calls)
            body, rows = table_rows(await client.get(ENDPOINT, params=parameters(start)))
            assert len(rows) == count and body["native_report_complete"]
            for resource, value in resources.items():
                row = rows[resource_ref(resource)]
                assert not row["average_visible"]
                count_item = items(row)["RequestCount"]
                assert count_item["state"] == "complete" and count_item["value"] == value * 2
                for metric in tuple(UNITS)[1:]:
                    assert_unknown(items(row)[metric], "not_currently_visible")
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize(
    "case",
    ["anonymous", "extra", "duplicate", "resource", "naive", "offset", "unaligned", "unfinished", "too_old"],
)
def test_invalid_or_anonymous_table_selection_is_safe_before_any_native_contact(portal, case):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            if case != "anonymous":
                await sign_in(client)
            start = completed_hour()
            params = parameters(start)
            if case == "extra":
                params["url"] = "https://unconfigured.example/" + PRIVATE
            elif case == "resource":
                params["resource_ref"] = RESOURCE
            elif case == "naive":
                params["hour_start"] = start.replace(tzinfo=None).isoformat()
            elif case == "offset":
                params["hour_start"] = start.astimezone(
                    datetime.fromisoformat("2026-10-10T00:00:00+03:00").tzinfo
                ).isoformat()
            elif case == "unaligned":
                params["hour_start"] = (start + timedelta(minutes=1)).isoformat()
            elif case == "unfinished":
                params["hour_start"] = (
                    datetime.now(UTC).replace(minute=0, second=0, microsecond=0).isoformat()
                )
            elif case == "too_old":
                params["hour_start"] = (start - timedelta(days=91)).isoformat()
            if case == "duplicate":
                params = [*params.items(), ("source", "gis")]
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == (403 if case == "anonymous" else 422), response.text
            assert len(portal.calls) == before
            assert "rows" not in response.json() and PRIVATE not in response.text
            pool_clear(app)

    asyncio.run(run())


def test_case_distinct_owner_and_retargeted_endpoint_cannot_inherit_private_retained_hour(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as alice, browser(app) as other:
            await sign_in(alice)
            await sign_in(other, "Alice")
            start = completed_hour()
            serve_statistics(portal, start)
            await seed_statistics(app, start)
            await seed_average(app, start)
            _, owned = table_rows(await alice.get(ENDPOINT, params=parameters(start)))
            assert items(owned[RESOURCE])["RequestCount"]["value"] == 10
            assert owned[RESOURCE]["average"]["value_seconds"] == pytest.approx(3.8)
            _, foreign = table_rows(await other.get(ENDPOINT, params=parameters(start)))
            for item in items(foreign[RESOURCE]).values():
                assert_unknown(item, "not_retained")
            assert foreign[RESOURCE]["average"]["reason"] == "not_retained"
            assert foreign[RESOURCE]["average"]["value_seconds"] is None
            assert foreign[RESOURCE]["average"]["observed_at"] is None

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
            _, retargeted = table_rows(response)
            for item in items(retargeted[RESOURCE]).values():
                assert_unknown(item, "not_retained")
            assert retargeted[RESOURCE]["average"]["reason"] == "not_retained"
            assert retargeted[RESOURCE]["average"]["value_seconds"] is None
            assert retargeted[RESOURCE]["average"]["observed_at"] is None
            assert replacement.public_url not in response.text and SOURCE not in response.text
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


def test_final_pair_intersection_masks_lost_metric_drops_resource_and_never_acquires_new_history(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_resources(
                portal,
                start,
                {
                    "services/private.MapServer": ("RequestCount", "RequestsFailed"),
                    "services/other.MapServer": ("RequestCount",),
                },
            )
            await seed_statistics(app, start)
            await seed_average(app, start)
            await seed_counts(app, start, {"services/other.MapServer": 11, "services/new.MapServer": 22})
            first_data = portal.overrides[DATA]

            def change_visibility(request):
                response = first_data(request)
                serve_resources(
                    portal,
                    start,
                    {
                        "services/private.MapServer": ("RequestCount", "RequestAvgResponseTime"),
                        "services/new.MapServer": ("RequestCount",),
                    },
                )
                return response

            portal.overrides[DATA] = change_visibility
            before = len(portal.calls)
            body, rows = table_rows(await client.get(ENDPOINT, params=parameters(start)))
            assert body["visibility_changed"] and set(rows) == {RESOURCE}
            assert not rows[RESOURCE]["average_visible"] and rows[RESOURCE]["average"] is None
            kept = items(rows[RESOURCE])
            assert kept["RequestCount"]["value"] == 10
            assert_unknown(kept["RequestsFailed"], "not_currently_visible")
            assert resource_ref("services/new.MapServer") not in rows
            assert_native_budget(portal, before)
            before = len(portal.calls)
            refreshed, rows = table_rows(await client.get(ENDPOINT, params=parameters(start)))
            assert not refreshed["visibility_changed"] and rows[RESOURCE]["average_visible"]
            assert rows[RESOURCE]["average"]["value_seconds"] == pytest.approx(3.8)
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


def test_final_new_metric_on_existing_row_cannot_read_its_previously_hidden_retained_value(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_resources(portal, start, {"services/private.MapServer": ("RequestCount",)})
            await seed_statistics(app, start)
            first_data = portal.overrides[DATA]

            def reveal_metric(request):
                response = first_data(request)
                serve_resources(
                    portal,
                    start,
                    {"services/private.MapServer": ("RequestCount", "RequestsFailed")},
                )
                return response

            portal.overrides[DATA] = reveal_metric
            body, rows = table_rows(await client.get(ENDPOINT, params=parameters(start)))
            assert body["visibility_changed"]
            assert items(rows[RESOURCE])["RequestCount"]["value"] == 10
            assert_unknown(items(rows[RESOURCE])["RequestsFailed"], "not_currently_visible")
            pool_clear(app)

    asyncio.run(run())


def test_average_only_report_preserves_current_row_without_inventing_retained_average(portal):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_resources(portal, start, {"services/private.MapServer": ("RequestAvgResponseTime",)})
            await seed_statistics(app, start)
            before = len(portal.calls)
            body, rows = table_rows(await client.get(ENDPOINT, params=parameters(start)))
            assert set(rows) == {RESOURCE} and body["native_report_complete"]
            assert not body["visibility_changed"]
            assert rows[RESOURCE]["average_visible"]
            average = rows[RESOURCE]["average"]
            assert not average["eligible"] and average["reason"] == "not_retained"
            assert average["value_seconds"] is None and average["observed_at"] is None
            for item in items(rows[RESOURCE]).values():
                assert_unknown(item, "not_currently_visible")
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize(
    "averages,counts,count_minutes,expected",
    [
        ((0, 2, 20), (0, 9, 1), 30, 3.8),
        ((0, 0, 0), (0, 9, 1), 30, 0),
        ((0, 2, 20), (0, 0, 0), 30, None),
        ((0, 2, 20), (0, 9, None), 30, None),
        ((0, 2, 20), None, 30, None),
        ((0, 2, 20), (0, 9, 1), 15, None),
    ],
    ids=["unequal_weights", "genuine_zero", "zero_weights", "missing_weight", "no_weights", "mismatch"],
)
def test_average_only_visibility_returns_materialized_request_weighted_hour_without_count_disclosure(
    portal, averages, counts, count_minutes, expected
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            await seed_average(app, start, averages=averages, counts=counts, count_minutes=count_minutes)
            serve_resources(portal, start, {"services/private.MapServer": ("RequestAvgResponseTime",)})
            before = len(portal.calls)
            body, rows = table_rows(await client.get(ENDPOINT, params=parameters(start)))
            assert set(rows) == {RESOURCE} and body["native_report_complete"]
            assert not body["visibility_changed"] and rows[RESOURCE]["average_visible"]
            average = rows[RESOURCE]["average"]
            if expected is None:
                assert not average["eligible"] and average["value_seconds"] is None
                assert average["reason"] in ("incomplete_hour", "invalid_value")
            else:
                assert average["eligible"] and average["reason"] == "eligible"
                assert average["value_seconds"] == pytest.approx(expected)
                assert average["observed_at"] is not None
                if expected == 3.8:
                    assert average["value_seconds"] != 11
            for item in items(rows[RESOURCE]).values():
                assert_unknown(item, "not_currently_visible")
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("retain_count", [False, True], ids=["drop_average_only_row", "keep_count_only"])
def test_final_average_loss_withholds_weighted_value_and_capture_time(portal, retain_count):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            await seed_average(app, start)
            initial_metrics = (
                ("RequestAvgResponseTime", "RequestCount") if retain_count else ("RequestAvgResponseTime",)
            )
            serve_resources(portal, start, {"services/private.MapServer": initial_metrics})
            first_data = portal.overrides[DATA]

            def remove_average(request):
                response = first_data(request)
                final_resource = "services/private.MapServer" if retain_count else "services/other.MapServer"
                serve_resources(portal, start, {final_resource: ("RequestCount",)})
                return response

            portal.overrides[DATA] = remove_average
            before = len(portal.calls)
            body, rows = table_rows(await client.get(ENDPOINT, params=parameters(start)))
            assert body["visibility_changed"] and body["native_report_complete"]
            if retain_count:
                assert set(rows) == {RESOURCE}
                assert not rows[RESOURCE]["average_visible"] and rows[RESOURCE]["average"] is None
                assert items(rows[RESOURCE])["RequestCount"]["value"] == 10
            else:
                assert rows == {}
            assert_native_budget(portal, before)
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("case", ["report", "registration", "unconfigured"])
def test_current_native_admission_precedes_private_retained_resource_read(portal, monkeypatch, case):
    async def forbidden(*args, **kwargs):
        raise AssertionError("Private retained values cannot be acquired before native admission.")

    monkeypatch.setattr(UsageResourceHourStorage, "read", forbidden)

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            params = parameters(start)
            if case == "report":
                portal.overrides[CATALOG] = lambda _: ok({"error": {"code": 403}})
            elif case == "registration":
                portal.overrides["sharing/rest/portals/org1/servers"] = lambda _: ok({"servers": []})
            else:
                params["source"] = "unconfigured"
            before = len(portal.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 503, response.text
            assert "rows" not in response.json()
            assert not any(portal.path(request) == DATA for request in portal.calls[before:])
            if case == "unconfigured":
                assert len(portal.calls) == before
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["retarget", "cancel", "sign_out", "clock"])
def test_late_sql_source_session_clock_and_cancellation_fences_withhold_table_and_release_pool(
    portal, monkeypatch, ending
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_statistics(portal, start)
            await seed_statistics(app, start)
            await seed_average(app, start)
            clock = ManualClock(datetime.now(UTC) + timedelta(seconds=1))
            if ending == "clock":
                monkeypatch.setattr("app.monitoring.metrics.resource_table.Clock", lambda: clock)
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
                        if ending == "retarget":
                            replacement = SERVER.model_copy(
                                update={
                                    "public_url": "https://replacement.example/server",
                                    "admin_url": "https://replacement.example/server/admin",
                                }
                            )
                            app.state.connections._inventory_registry = TargetRegistry([replacement])
                        elif ending == "sign_out":
                            await sign_out(client)
                        else:
                            clock.advance(-2)
                        release.set()
                        response = await task
                        assert (
                            response.status_code
                            == {
                                "retarget": 503,
                                "sign_out": 401,
                                "clock": 409,
                            }[ending]
                        ), response.text
                        assert "rows" not in response.json()
                assert sum(portal.path(request) == DATA for request in portal.calls[before:]) == 1
                pool_clear(app)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
