"""Operator-declared comparison boundaries through real private comparison/context routes."""

import asyncio
from datetime import timedelta
from urllib.parse import parse_qs

import pytest

from app.monitoring.usage.comparison_storage import UsageComparisonRepository
from app.operations.records import Actor
from tests.operations_support import PORTAL, browser, console, sign_in, sign_out
from tests.test_monitoring_api import SERVER
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_log_context_api import LOGS, completed_hour, contacts, native_event, serve_logs
from tests.test_monitoring_usage_comparison import parameters, seed

COMPARISON = "/api/monitoring/history/comparison"
CONTEXT = "/api/monitoring/history/log-context"
ENDPOINTS = (COMPARISON, CONTEXT)
PRIVATE = "PRIVATE_BASELINE_BOUNDARY_URL_CREDENTIAL_SENTINEL"


def comparison_body(response, endpoint):
    body = response.json()
    return body["comparison"] if endpoint == CONTEXT else body


def assert_private_response(response):
    assert response.headers["cache-control"] == "no-store"
    for private in (PRIVATE, "private-report-name", "private.MapServer", SERVER.public_url, SERVER.admin_url):
        assert private not in response.text


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("boundary_weeks,expected", [(6, 5), (5, 4)])
def test_declared_subhour_boundary_excludes_straddling_prior_hours_but_keeps_selected_and_logs(
    portal, endpoint, boundary_weeks, expected
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            end = start + timedelta(hours=1)
            boundary = start - timedelta(weeks=boundary_weeks) + timedelta(minutes=20, microseconds=1)
            serve_logs(portal, start, [native_event(start, code=100), native_event(end, code=200)])
            await seed(app.state.operations.database, Actor.of(PORTAL, "alice"), start)
            response = await client.get(
                endpoint, params=parameters(start) | {"baseline_since": boundary.isoformat()}
            )
            assert response.status_code == 200, response.text
            comparison = comparison_body(response, endpoint)
            assert comparison["baseline_since"] == boundary.isoformat().replace("+00:00", "Z")
            assert comparison["boundary_basis"] == "operator_declared"
            assert comparison["continuity"] == "unknown"
            assert comparison["selected"]["eligible"]
            assert comparison["selected"]["value_seconds"] == pytest.approx(2.1)
            assert comparison["baseline"]["sample_count"] == expected
            assert comparison["baseline"]["minimum_samples"] == 5
            assert comparison["baseline"]["candidate_count"] == len(comparison["prior_hours"]) == 12
            assert comparison["baseline"]["excluded_count"] == 12 - expected
            assert comparison["baseline"]["availability"] == (
                "available" if expected >= 5 else "insufficient_history"
            )
            for index, hour in enumerate(comparison["prior_hours"], 1):
                if index >= boundary_weeks:
                    assert hour["reason"] == "before_declared_boundary" and not hour["eligible"]
                    assert hour["value_seconds"] is hour["observed_at"] is None
                else:
                    assert hour["eligible"] and hour["reason"] == "eligible"
            assert "retrospective" in " ".join(comparison["interpretation"])
            if endpoint == CONTEXT:
                logs = response.json()["logs"]
                assert logs["from_time"] == start.isoformat().replace("+00:00", "Z")
                assert logs["to_time"] == end.isoformat().replace("+00:00", "Z")
                assert [log["code"] for log in logs["result"]["logs"]] == [100]
                assert logs["result"]["scanned"] == 2 and not logs["result"]["complete"]
                native = parse_qs(contacts(portal, LOGS)[-1].url.query.decode())
                assert int(native["endTime"][0]) == int(start.timestamp() * 1000)
                assert int(native["startTime"][0]) == int(end.timestamp() * 1000)
            else:
                assert not contacts(portal, LOGS)
            assert_private_response(response)

    asyncio.run(run())


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_optional_boundary_preserves_default_baseline_and_exact_owner_relogin(portal, endpoint):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            await seed(app.state.operations.database, Actor.of(PORTAL, "alice"), start)
            default = await client.get(endpoint, params=parameters(start))
            assert default.status_code == 200, default.text
            original = comparison_body(default, endpoint)
            assert original["baseline_since"] is None and original["boundary_basis"] == "not_supplied"
            assert original["baseline"]["sample_count"] == 12
            boundary = start - timedelta(weeks=5)
            for username, count in (("Alice", 0), ("alice", 5)):
                await sign_out(client)
                await sign_in(client, username)
                response = await client.get(
                    endpoint, params=parameters(start) | {"baseline_since": boundary.isoformat()}
                )
                assert response.status_code == 200, response.text
                comparison = comparison_body(response, endpoint)
                assert comparison["baseline"]["sample_count"] == count
                assert comparison["boundary_basis"] == "operator_declared"
                assert comparison["continuity"] == "unknown"
                assert_private_response(response)

    asyncio.run(run())


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize(
    "invalid",
    [
        "empty",
        "numeric",
        "naive",
        "long",
        "after_selected",
        "unknown",
        "duplicate_hour",
        "duplicate_boundary",
    ],
)
def test_invalid_or_repeated_boundary_queries_refuse_before_remote_or_retained_reads(
    portal, monkeypatch, endpoint, invalid
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            boundary = start - timedelta(weeks=5)
            params = parameters(start) | {"baseline_since": boundary.isoformat()}
            if invalid == "empty":
                params["baseline_since"] = ""
            elif invalid == "numeric":
                params["baseline_since"] = "0"
            elif invalid == "naive":
                params["baseline_since"] = boundary.replace(tzinfo=None).isoformat()
            elif invalid == "long":
                params["baseline_since"] = PRIVATE * 2
            elif invalid == "after_selected":
                params["baseline_since"] = (start + timedelta(microseconds=1)).isoformat()
            elif invalid == "unknown":
                params["destination"] = "https://private.invalid/" + PRIVATE
            else:
                field = "hour_start" if invalid == "duplicate_hour" else "baseline_since"
                params = [*params.items(), (field, params[field])]

            async def forbidden(*_args, **_kwargs):
                raise AssertionError("An invalid or ambiguous comparison request reached retained evidence.")

            monkeypatch.setattr(UsageComparisonRepository, "read", forbidden)
            before = len(portal.calls)
            response = await client.get(endpoint, params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT", response.text
            assert len(portal.calls) == before
            assert set(response.json()) == {"detail", "code"}
            assert_private_response(response)

    asyncio.run(run())


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_boundary_does_not_bypass_signed_in_admission(portal, endpoint):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            start = completed_hour()
            before = len(portal.calls)
            response = await client.get(
                endpoint,
                params=parameters(start) | {"baseline_since": (start - timedelta(weeks=5)).isoformat()},
            )
            assert response.status_code == 403 and len(portal.calls) == before
            assert "prior_hours" not in response.text
            assert_private_response(response)

    asyncio.run(run())


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_signout_during_cutoff_comparison_withholds_private_history(portal, monkeypatch, endpoint):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = completed_hour()
            serve_logs(portal, start)
            await seed(app.state.operations.database, Actor.of(PORTAL, "alice"), start)
            reached, release = asyncio.Event(), asyncio.Event()
            original = UsageComparisonRepository.read

            async def held(repository, *args, **kwargs):
                result = await original(repository, *args, **kwargs)
                reached.set()
                await release.wait()
                return result

            monkeypatch.setattr(UsageComparisonRepository, "read", held)
            task = asyncio.create_task(
                client.get(
                    endpoint,
                    params=parameters(start) | {"baseline_since": (start - timedelta(weeks=5)).isoformat()},
                )
            )
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    await sign_out(client)
                    release.set()
                    response = await task
                assert response.status_code == 401 and "prior_hours" not in response.text
                assert_private_response(response)
                assert app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
