"""Existing-report reads through real trusted transport/session composition."""

import asyncio
import json
from copy import deepcopy

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.usage.usage_models import UsageQuery
from app.monitoring.usage.usage_reader import ArcGISUsageReader
from tests.test_inventory_client import NOW, PORTAL, REFERER, SERVER, SERVER_TOKEN, Recorder, Session

PRIVATE = "private-fixture-password@machine.internal"
NAME = "Existing report " + PRIVATE
RESOURCE = "services/Hosted/" + PRIVATE + ".FeatureServer"
TIMES = [1760000000000, 1760001800000, 1760003600000]


def definition(**changes):
    return {
        "reportname": NAME,
        "since": "LAST_DAY",
        "aggregationInterval": 5,
        "queries": [{"resourceURIs": [RESOURCE], "metrics": ["RequestCount", "RequestAvgResponseTime"]}],
        "metadata": {"title": PRIVATE, "token": PRIVATE},
        **changes,
    }


def data():
    return {
        "report": {
            "reportname": NAME,
            "metadata": PRIVATE,
            "time-slices": TIMES,
            "report-data": [
                [
                    {"resourceURI": RESOURCE, "metric-type": "RequestCount", "data": [0, None, 60]},
                    {
                        "resourceURI": RESOURCE,
                        "metric-type": "RequestAvgResponseTime",
                        "data": [1.5, None, 2.5],
                    },
                ]
            ],
        }
    }


async def exercise(
    *, response=None, catalog=None, detail=None, search=None, session=None, catalog_only=False
):
    calls = []
    lease = session or Session()
    gate = asyncio.Semaphore(4)
    recorder = Recorder(gate)

    async def peer(request):
        calls.append(request)
        assert request.method == "GET"
        assert request.url.host == "gis.example"
        assert request.headers["X-Esri-Authorization"] == "Bearer " + SERVER_TOKEN
        if len(calls) == 1:
            body = catalog if catalog is not None else {"metrics": [definition()]}
        elif len(calls) == 2:
            body = detail if detail is not None else definition()
        else:
            body = response if response is not None else data()
        body = body(request) if callable(body) else body
        body = await body if asyncio.iscoroutine(body) else body
        # Deliberately represent hostile non-finite JSON constants at the wire
        # boundary; httpx's normal JSON encoder correctly refuses these values.
        return httpx.Response(200, content=json.dumps(body), headers={"Content-Type": "application/json"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
        client = InventoryClient(http, PORTAL, lease.lease, REFERER, gate, recorder, wall_clock=lambda: NOW)
        reader = ArcGISUsageReader(client)
        if catalog_only:
            result = await reader.catalog("hosting", SERVER, SecretStr(SERVER_TOKEN))
        else:
            query = search or UsageQuery(report_ref=opaque_reference(NAME, "hosting", "report"))
            result = await reader.read(query, "hosting", SERVER, SecretStr(SERVER_TOKEN))
    return result, calls, recorder


def test_actual_existing_report_paths_native_numbers_null_and_slice_end_semantics():
    result, calls, recorder = asyncio.run(exercise())
    assert result.complete and len(calls) == len(result.observations) == len(recorder.steps) == 3
    assert calls[0].url.path == "/server/usagereports"
    assert calls[1].url.path == "/server/usagereports/" + NAME
    assert calls[2].url.path == "/server/usagereports/" + NAME + "/data"
    assert json.loads(calls[2].url.params["filter"]) == {"machines": "*"}
    assert all(set(call.url.params) <= {"f", "filter"} for call in calls)
    assert [step.span.endpoint for step in recorder.steps] == [
        "serveradmin/usagereports",
        "serveradmin/usagereports/{report}",
        "serveradmin/usagereports/{report}/data",
    ]
    counts, timings = result.series
    assert [point.value for point in counts.points] == [0, None, 60]
    assert counts.points[1].missing == "not_reported" and counts.unit == "requests"
    assert [int(point.end_at.timestamp() * 1000) for point in counts.points] == TIMES
    assert timings.unit == "seconds" and timings.points[0].value == 1.5
    assert result.report.requested_interval_minutes == 5  # NOT substituted for observed 30-minute spacing.
    payload = result.model_dump_json()
    assert PRIVATE not in payload and RESOURCE not in payload and NAME not in payload
    assert "rate" not in result.model_dump() and "start_at" not in counts.points[0].model_dump()


def test_machine_filter_is_native_and_never_in_result_or_actual_trace_templates():
    search = UsageQuery(report_ref=opaque_reference(NAME, "hosting", "report"), machine=PRIVATE)
    result, calls, recorder = asyncio.run(exercise(search=search))
    assert result.complete and json.loads(calls[-1].url.params["filter"]) == {"machines": [PRIVATE]}
    assert PRIVATE not in result.model_dump_json()
    assert all(PRIVATE not in step.span.endpoint for step in recorder.steps)


def test_unobserved_report_reference_never_causes_a_guessed_address_or_extra_contact():
    result, calls, _ = asyncio.run(exercise(search=UsageQuery(report_ref="report-" + "0" * 16)))
    assert len(calls) == 1 and not result.complete and result.report is None and not result.series
    assert "not observed" in result.limitations[-1]


@pytest.mark.parametrize(
    "name", [True, -1, 10**1000, "../settings", "settings", "x%2fdata", "x?token=y", "x\nsecret"]
)
def test_hostile_report_identifiers_are_not_contacted(name):
    result, calls, _ = asyncio.run(exercise(catalog={"metrics": [definition(reportname=name)]}))
    assert len(calls) == 1 and not result.complete and not result.series
    assert "unusable" in result.limitations[0].lower()


def test_catalog_reports_are_bounded_duplicate_aware_and_numeric_names_supported():
    body = {
        "metrics": [
            definition(reportname=123),
            definition(reportname="123"),
            *[definition(reportname=i) for i in range(101)],
        ]
    }
    result, calls, _ = asyncio.run(exercise(catalog=body, catalog_only=True))
    assert len(calls) == 1 and not result.complete and len(result.reports) == 99
    assert len({item.report_ref for item in result.reports}) == 99
    assert PRIVATE not in result.model_dump_json()


@pytest.mark.parametrize("raw", [True, -1, 0.25, "6", float("nan"), float("inf"), 10**1000, {}, []])
def test_invalid_request_counts_are_missing_not_zero_and_other_samples_survive(raw):
    body = data()
    body["report"]["report-data"][0][0]["data"][1] = raw
    result, _, _ = asyncio.run(exercise(response=body))
    points = result.series[0].points
    assert not result.complete and [point.value for point in points] == [0, None, 60]
    assert points[1].missing == "invalid_value"


@pytest.mark.parametrize("times", [[True], [-1], [10**1000], [TIMES[0], TIMES[0]], list(reversed(TIMES))])
def test_invalid_slice_endings_are_not_repaired_or_assigned_to_other_values(times):
    body = data()
    body["report"]["time-slices"] = times
    result, _, _ = asyncio.run(exercise(response=body))
    assert not result.complete and not result.series
    assert result.observations[-1].failure == "INVALID_RESPONSE"


def test_misaligned_series_is_omitted_without_losing_other_observed_series():
    body = data()
    body["report"]["report-data"][0][0]["data"] = [1, 2]
    result, _, _ = asyncio.run(exercise(response=body))
    assert not result.complete and len(result.series) == 1
    assert result.series[0].metric == "RequestAvgResponseTime"
    assert "declared" in result.limitations[-1]


def test_missing_declared_series_is_not_a_complete_empty_report():
    body = data()
    body["report"]["report-data"] = []
    result, _, _ = asyncio.run(exercise(response=body))
    assert not result.complete and not result.series and "not observed" in result.limitations[-1]


def test_duplicate_series_and_newer_user_metric_are_not_summed_or_projected():
    body = data()
    body["report"]["report-data"][0].extend(
        [
            deepcopy(body["report"]["report-data"][0][0]),
            {
                "resourceURI": RESOURCE,
                "metric-type": "ServiceUsageByUsers",
                "data": [[{"user": PRIVATE}]] * 3,
            },
        ]
    )
    result, _, _ = asyncio.run(exercise(response=body))
    assert not result.complete and len(result.series) == 2 and PRIVATE not in result.model_dump_json()
    assert [point.value for point in result.series[0].points] == [0, None, 60]


def test_series_outside_definition_is_not_projected_as_an_observed_report_resource():
    body = data()
    body["report"]["report-data"][0][0]["resourceURI"] = "services/unexpected.MapServer"
    result, _, _ = asyncio.run(exercise(response=body))
    assert not result.complete and len(result.series) == 1
    assert "outside" in result.limitations[0]


def test_latest_288_slices_are_retained_without_shifting_values():
    body = data()
    times = [TIMES[0] + i * 300000 for i in range(300)]
    body["report"]["time-slices"] = times
    for series in body["report"]["report-data"][0]:
        series["data"] = list(range(300))
    result, _, _ = asyncio.run(exercise(response=body))
    assert not result.complete and len(result.series[0].points) == 288
    assert result.series[0].points[0].value == 12 and result.series[0].points[-1].value == 299
    assert int(result.series[0].points[0].end_at.timestamp() * 1000) == times[12]


def test_large_definition_and_report_keep_verified_prefix_evidence_with_partial_coverage():
    resources = [f"services/Roads{i}.MapServer" for i in range(21)]
    detail = definition(
        queries=[
            {
                "resourceURIs": resources,
                "metrics": ["RequestCount", "RequestsFailed"],
            }
        ]
    )
    body = data()
    body["report"]["report-data"] = [
        [
            {"resourceURI": resource, "metric-type": metric, "data": [0, None, 1]}
            for resource in resources
            for metric in ("RequestCount", "RequestsFailed")
        ]
    ]
    result, calls, _ = asyncio.run(exercise(detail=detail, response=body))
    assert len(calls) == 3 and not result.complete and len(result.series) == 40
    allowed = {opaque_reference(resource, "hosting", "resource") for resource in resources[:20]}
    assert all(series.resource_ref in allowed for series in result.series)
    assert "definition" in result.limitations[0] and "40" in result.limitations[-1]


@pytest.mark.parametrize("phase", ["catalog", "detail", "response"])
def test_http200_arcgis_denial_preserves_observed_definition_and_exact_failure_facts(phase):
    result, calls, _ = asyncio.run(exercise(**{phase: {"error": {"code": 403, "message": PRIVATE}}}))
    assert not result.complete and not result.series and PRIVATE not in result.model_dump_json()
    last = result.observations[-1]
    assert (last.http_status, last.arcgis_code, last.failure) == (200, 403, "NOT_VISIBLE")
    assert len(calls) == {"catalog": 1, "detail": 2, "response": 3}[phase]
    assert (result.report is None) == (phase == "catalog")


@pytest.mark.parametrize("phase", ["detail", "response"])
def test_mismatched_report_identity_does_not_claim_another_reports_data(phase):
    body = definition(reportname="another") if phase == "detail" else data()
    if phase == "response":
        body["report"]["reportname"] = "another"
    result, _, _ = asyncio.run(exercise(**{phase: body}))
    assert not result.complete and not result.series and result.observations[-1].failure == "INVALID_RESPONSE"


def test_signout_during_data_read_withholds_the_whole_private_result():
    session = Session()

    def peer(_):
        session.sign_out()
        return data()

    with pytest.raises(PortalAuthenticationError):
        asyncio.run(exercise(response=peer, session=session))


@pytest.mark.parametrize(
    "payload",
    [
        {"report_ref": NAME},
        {"report_ref": "report-" + "a" * 16, "machine": "x\r\nsecret"},
        {"report_ref": "report-" + "a" * 16, "sql": "select secret"},
    ],
)
def test_usage_selection_rejects_raw_addresses_control_text_and_extra_commands(payload):
    with pytest.raises(ValidationError):
        UsageQuery.model_validate(payload)
