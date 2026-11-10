"""Observed query workflow through real sessions, trace sealing and retained owner checks."""

import asyncio

import pytest

from tests.operations_support import browser, ok, persisted_text, sign_in
from tests.test_performance_service_api import MAP, PRIVATE, SERVER_TOKEN, query_calls
from tests.test_performance_service_api import peer as peer
from tests.test_service_lifecycle_api import assert_private, lifecycle_console, native_lifecycle, probe_count

RUN = "/api/performance/cohort-probes/run"
READ = "/api/performance/cohort-probes/"


def test_capture_is_provisional_until_owned_trace_seal_and_read_does_not_contact_native_source(
    peer, isolated_operation_storage
):
    admin, lifecycle = native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client, browser(env.app) as other:
            await sign_in(client)
            await sign_in(other, "bob")
            before = len(peer.calls)
            response = await client.get(RUN, params={"probe": MAP["key"]})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["recording"] == "provisional"
            assert body["query"]["status"] == "completed" and body["query"]["returned_count"] == 0
            assert body["query"]["version"] == "service-query-observed-v1"
            assert 0 <= int(body["query"]["duration_ms"]) <= 90000
            attempted = peer.calls[before:]
            query = query_calls(peer)[-1].url.path
            layer = query.removesuffix("/query")
            assert [request.url.path for request in attempted] == [
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
                "/portal/sharing/rest/generateToken",
                admin,
                layer,
                lifecycle,
                query,
                lifecycle,
                layer,
                admin,
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
            ]
            trace_id = response.headers["x-console-trace-id"]
            contacts = len(peer.calls)
            retained = await client.get(READ + trace_id)
            assert retained.status_code == 200, retained.text
            report = retained.json()
            assert report["trace_id"] == trace_id and report["query"] == body["query"]
            assert report["eligibility"] == "eligible" and report["reason"] == "admitted"
            assert report["baseline"]["status"] == "unavailable"
            assert report["baseline"]["sample_count"] == 0
            assert report["physical_continuity"] == "not_established"
            trace = await client.get("/api/traces/" + trace_id)
            assert trace.json()["trace"]["status"] == "succeeded"
            assert len(trace.json()["steps"]) == 12
            assert (await other.get(READ + trace_id)).status_code == 404
            assert len(peer.calls) == contacts
            assert await probe_count(env.app) == 0
            assert_private(response)
            assert_private(retained)
            assert all(
                key not in report for key in ("before_digest", "after_digest", "segment_id", "predecessor")
            )
            assert all(
                value not in persisted_text(isolated_operation_storage)
                for value in (PRIVATE, SERVER_TOKEN, "PrivateRoads")
            )

    asyncio.run(run())


def test_six_forward_captures_compare_only_five_strictly_prior_successful_measurements(peer):
    native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            for _ in range(6):
                response = await client.get(RUN, params={"probe": MAP["key"]})
                assert response.status_code == 200, response.text
                report = await client.get(READ + response.headers["x-console-trace-id"])
                assert report.status_code == 200, report.text
            baseline = report.json()["baseline"]
            assert baseline["status"] == "available" and baseline["sample_count"] == 5
            assert baseline["minimum_samples"] == 5 and baseline["maximum_samples"] == 50
            assert baseline["newest_sample_at"] < report.json()["started_at"]
            assert baseline["median_duration_ms"] is not None
            assert len(query_calls(peer)) == 6
            diagnosis = await client.get("/api/performance/" + response.headers["x-console-trace-id"])
            assert diagnosis.status_code == 200, diagnosis.text
            assert any("cohort" in note for note in diagnosis.json()["limitations"])

    asyncio.run(run())


@pytest.mark.parametrize(
    "params",
    [
        [],
        [("probe", MAP["key"]), ("probe", MAP["key"])],
        {"probe": MAP["key"], "url": PRIVATE},
        {"probe": "unknown"},
    ],
)
def test_ambiguous_or_unconfigured_capture_selection_never_contacts_native_peer(peer, params):
    native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(RUN, params=params)
            assert response.status_code == 422, response.text
            assert len(peer.calls) == before and PRIVATE not in response.text

    asyncio.run(run())


def test_anonymous_capture_is_refused_and_postquery_observation_failure_keeps_query_outcome(peer):
    _, lifecycle = native_lifecycle(peer)
    reads = 0
    initial = peer.overrides[lifecycle]

    def markers(request):
        nonlocal reads
        reads += 1
        return initial(request) if reads == 1 else ok({"error": {"code": 403, "message": PRIVATE}})

    peer.overrides[lifecycle] = markers

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            before = len(peer.calls)
            anonymous = await client.get(RUN, params={"probe": MAP["key"]})
            assert anonymous.status_code == 403
            assert anonymous.json()["code"] == "SIGN_IN_REQUIRED"
            assert len(peer.calls) == before
            await sign_in(client)
            response = await client.get(RUN, params={"probe": MAP["key"]})
            assert response.status_code == 200, response.text
            assert response.json()["query"]["status"] == "completed"
            report = await client.get(READ + response.headers["x-console-trace-id"])
            assert report.status_code == 200, report.text
            assert report.json()["eligibility"] == "ineligible"
            assert report.json()["baseline"]["status"] == "unavailable"
            assert len(query_calls(peer)) == 1
            assert_private(response)
            assert_private(report)

    asyncio.run(run())


def test_portal_configuration_change_after_query_withholds_result_and_cannot_seal_eligibility(peer):
    _, lifecycle = native_lifecycle(peer)
    initial = peer.overrides[lifecycle]

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            reads = 0

            def markers(request):
                nonlocal reads
                reads += 1
                if reads == 2:
                    env.settings.portal_url = "https://replacement.example/portal"
                return initial(request)

            peer.overrides[lifecycle] = markers
            await sign_in(client)
            response = await client.get(RUN, params={"probe": MAP["key"]})
            assert response.status_code == 409, response.text
            assert len(query_calls(peer)) == 1
            report = await client.get(READ + response.headers["x-console-trace-id"])
            assert report.status_code == 200, report.text
            assert report.json()["eligibility"] == "ineligible"
            assert report.json()["baseline"]["status"] == "unavailable"
            assert_private(response)

    asyncio.run(run())
