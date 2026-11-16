"""Real verified client/session composition; only remote log pages are synthetic."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.monitoring.logs.log_models import LogQuery
from app.monitoring.logs.log_projection import group_logs, project_log
from app.monitoring.logs.log_reader import ArcGISLogReader
from tests.test_inventory_client import NOW, PORTAL, REFERER, SERVER, SERVER_TOKEN, Recorder, Session

SECRET = "must-never-return-private-log-secret"


def query(**changes):
    now = datetime.now(UTC).replace(microsecond=0)
    return LogQuery(from_time=now - timedelta(hours=1), to_time=now, **changes)


def row(search, seconds=10, **changes):
    return {
        "type": "WARNING",
        "time": int((search.to_time - timedelta(seconds=seconds)).timestamp() * 1000),
        "message": "Timed out with password=" + SECRET,
        "source": "Rest",
        "machine": "fixture-machine",
        "code": 9003,
        "user": SECRET,
        "requestID": SECRET,
        "elapsed": 31000,
        **changes,
    }


async def read_with(respond, search, *, server=False, session=None):
    calls = []
    lease = session or Session()
    gate = asyncio.Semaphore(4)
    recorder = Recorder(gate)

    async def peer(request):
        calls.append(request)
        body = respond(request, len(calls))
        body = await body if asyncio.iscoroutine(body) else body
        return httpx.Response(200, json=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
        client = InventoryClient(http, PORTAL, lease.lease, REFERER, gate, recorder, wall_clock=lambda: NOW)
        result = await ArcGISLogReader(client).read(
            search,
            "hosting" if server else "Portal",
            target=SERVER if server else None,
            token=SecretStr(SERVER_TOKEN) if server else None,
        )
    return result, calls, recorder


def test_real_pages_keep_timestamp_ties_deduplicate_overlap_and_group_only_projected_patterns():
    search = query()
    a, b, c = row(search, 10), row(search, 20), row(search, 20, code=9004)

    def peer(request, page):
        assert request.url.path == "/portal/portaladmin/logs/query"
        assert request.url.params["federatedServers"] == ""
        if page == 1:
            return {"logMessages": [a, b], "hasMore": True, "endTime": b["time"]}
        assert int(request.url.params["startTime"]) == b["time"]
        return {"logMessages": [b, c], "hasMore": False}

    result, calls, recorder = asyncio.run(read_with(peer, search))
    assert not result.complete and result.scanned == 4 and len(result.logs) == 3
    assert "coverage is uncertain" in result.limitations[0]
    assert len(calls) == len(recorder.steps) == 2
    assert all(step.span.endpoint == "portaladmin/logs/query" for step in recorder.steps)
    assert SECRET not in result.model_dump_json()
    groups = group_logs(result.logs)
    assert sorted(group.count for group in groups) == [1, 2]
    assert groups[0].first_at < groups[0].last_at
    assert result.logs[1].time == result.logs[2].time  # Distinct events at the same timestamp.


@pytest.mark.parametrize(
    "field",
    [
        "message",
        "source",
        "machine",
        "user",
        "requestID",
        "process",
        "thread",
        "methodName",
        "details",
        "password",
        "token",
    ],
)
def test_arbitrary_secret_material_in_any_log_text_field_is_never_projected(field):
    search = query()
    event = row(search, **{field: SECRET})
    result, _, _ = asyncio.run(read_with(lambda *_: {"logMessages": [event], "hasMore": False}, search))
    assert result.complete and len(result.logs) == 1
    assert SECRET not in result.model_dump_json()
    assert result.logs[0].pattern_inferred


@pytest.mark.parametrize("elapsed", [True, -1, float("nan"), float("inf"), "3.1", 10**20, 10**1000])
def test_invalid_elapsed_never_becomes_zero_or_an_invented_measurement(elapsed):
    search = query()
    projected = project_log(row(search, elapsed=elapsed), "hosting", search, 1, elapsed_unit="ms")
    assert projected.elapsed_value is None and projected.elapsed_unit == "ms"


def test_server_filters_use_native_service_source_and_documented_millisecond_elapsed():
    search = query(
        machine="machine-1",
        service="Hosted/Roads.FeatureServer",
        user="analyst",
        request_id="a" * 32,
        component="REST",
    )
    event = row(
        search, source=search.service, machine=search.machine, user=search.user, requestID=search.request_id
    )

    def peer(request, _):
        assert request.url.path == "/server/logs/query"
        assert request.headers["X-Esri-Authorization"] == "Bearer " + SERVER_TOKEN
        filters = json.loads(request.url.params["filter"])
        assert filters["services"] == [search.service] and filters["machines"] == [search.machine]
        assert filters["component"] == "REST"
        assert "users" not in filters
        return {"logMessages": [event], "hasMore": False}

    result, _, _ = asyncio.run(read_with(peer, search, server=True))
    assert result.complete and len(result.logs) == 1
    assert result.logs[0].source == "Service" and result.logs[0].service_ref.startswith("service-")
    assert result.logs[0].elapsed_value == 31000 and result.logs[0].elapsed_unit == "ms"
    payload = result.model_dump_json()
    assert "analyst" not in payload and search.request_id not in payload and "machine-1" not in payload


def test_identical_same_page_events_keep_their_multiplicity():
    search = query()
    event = row(search)
    result, _, _ = asyncio.run(
        read_with(lambda *_: {"logMessages": [event, event], "hasMore": False}, search)
    )
    assert result.complete and len(result.logs) == 2
    assert group_logs(result.logs)[0].count == 2


@pytest.mark.parametrize("server,component", [(True, "SHARING"), (False, "REST")])
def test_wrong_source_component_is_rejected_without_contact(server, component):
    with pytest.raises(ValueError, match="not supported"):
        asyncio.run(
            read_with(
                lambda *_: pytest.fail("No source should be contacted"),
                query(component=component),
                server=server,
            )
        )


def test_boundary_overlap_preserves_extra_multiplicity_and_declares_uncertainty():
    search = query()
    event = row(search)
    result, calls, _ = asyncio.run(
        read_with(
            lambda _, page: {
                "logMessages": [event] * (2 if page == 1 else 3),
                "hasMore": page == 1,
                "endTime": event["time"],
            },
            search,
        )
    )
    assert len(calls) == 2 and len(result.logs) == 3 and not result.complete
    assert group_logs(result.logs)[0].count == 3
    assert len(result.limitations) == 1


def test_huge_json_elapsed_preserves_other_log_fields_and_later_events():
    search = query()
    result, _, _ = asyncio.run(
        read_with(
            lambda *_: {
                "logMessages": [row(search, elapsed=10**1000), row(search, 20)],
                "hasMore": False,
            },
            search,
        )
    )
    assert result.complete and len(result.logs) == 2
    assert result.logs[0].elapsed_value is None and result.logs[1].elapsed_value == 31000


def test_unencodable_subject_fields_do_not_abort_private_projection():
    search = query()
    projected = project_log(row(search, machine="\ud800", requestID="\ud800"), "hosting", search, 1)
    assert projected.machine_ref is None and projected.request_ref is None
    assert projected.code == 9003 and projected.pattern == "timeout"


def test_repeated_cursor_stops_without_claiming_an_empty_or_complete_catalog():
    search = query()
    result, calls, _ = asyncio.run(
        read_with(
            lambda request, _: {
                "logMessages": [row(search)],
                "hasMore": True,
                "endTime": int(request.url.params["startTime"]),
            },
            search,
        )
    )
    assert len(calls) == 1 and len(result.logs) == 1 and not result.complete
    assert result.observations[0].failure == "PAGINATION_STOPPED"


def test_page_budget_retains_completed_evidence_and_declares_partial_coverage():
    search = query()
    result, calls, _ = asyncio.run(
        read_with(
            lambda _, page: {
                "logMessages": [row(search, page * 10)],
                "hasMore": True,
                "endTime": row(search, page * 10)["time"],
            },
            search,
        )
    )
    assert len(calls) == len(result.logs) == len(result.observations) == 3
    assert not result.complete and "600" in result.limitations[-1]


def test_later_http200_arcgis_denial_retains_prior_safe_page_and_exact_codes():
    search = query()
    result, calls, _ = asyncio.run(
        read_with(
            lambda _, page: (
                {"logMessages": [row(search)], "hasMore": True, "endTime": row(search)["time"]}
                if page == 1
                else {"error": {"code": 403, "message": SECRET}}
            ),
            search,
        )
    )
    assert len(calls) == 2 and len(result.logs) == 1 and not result.complete
    last = result.observations[-1]
    assert last.availability == "unavailable" and (last.http_status, last.arcgis_code) == (200, 403)
    assert SECRET not in result.model_dump_json()


@pytest.mark.parametrize("body", [{}, {"logMessages": [], "hasMore": "false"}])
def test_malformed_envelope_is_not_an_empty_success(body):
    result, calls, _ = asyncio.run(read_with(lambda *_: body, query()))
    assert len(calls) == 1 and not result.complete and result.observations[0].failure == "INVALID_RESPONSE"


def test_malformed_record_and_excess_page_rows_keep_partial_state():
    search = query()
    result, calls, _ = asyncio.run(
        read_with(
            lambda *_: {
                "logMessages": [row(search, type="OFF"), *[row(search, i) for i in range(200)]],
                "hasMore": False,
            },
            search,
        )
    )
    assert len(calls) == 1 and result.scanned == 200 and not result.complete
    assert len(result.limitations) == 2


def test_signout_during_page_read_withholds_the_whole_private_result():
    session = Session()
    search = query()

    async def peer(*_):
        session.sign_out()
        return {"logMessages": [row(search)], "hasMore": False}

    with pytest.raises(PortalAuthenticationError):
        asyncio.run(read_with(peer, search, session=session))


@pytest.mark.parametrize("change", ["naive", "reversed", "too_long", "unknown_level", "control"])
def test_invalid_filters_and_time_windows_are_rejected_before_transport(change):
    search = query()
    payload = search.model_dump()
    if change == "naive":
        payload["from_time"] = search.from_time.replace(tzinfo=None)
    elif change == "reversed":
        payload["from_time"] = search.to_time
    elif change == "too_long":
        payload["from_time"] = search.to_time - timedelta(days=2)
    elif change == "unknown_level":
        payload["level"] = "OFF"
    else:
        payload["user"] = "user\r\nsecret"
    with pytest.raises(ValidationError):
        LogQuery.model_validate(payload)
