"""System handle count through the actual Console routes, retention, collector and selected-hour reads.

Agent HTTP and native drivers are synthetic; no host, Portal or SQL Server is contacted.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from app.agent.models import IssueCode, SystemHandleMeasurement, issues
from app.monitoring.hosts.host_models import (
    DISK_LATENCY_INTERPRETATION,
    HANDLE_INTERPRETATION,
    NETWORK_INTERPRETATION,
    HostMetricResult,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_history_storage import MetricCaptureHistoryStorage
from app.monitoring.metrics.metric_storage import MetricCollectionRepository
from tests.fixture_host_metrics import COMPLETE_SOURCE, HANDLE_COUNT, FixtureAgentHandler, fixture_telemetry
from tests.operations_support import (
    FakePortal,
    browser,
    ok,
    persisted_text,
    route_outbound,
    sign_in,
    sign_out,
)
from tests.test_host_metric_api import (
    KEY,
    PRIVATE,
    SyntheticAgent,
    SyntheticStream,
    grant,
    host_console,
    payload,
)
from tests.test_host_metric_api import portal as portal
from tests.test_metric_history_api import (
    ENDPOINT,
    assert_private_read,
    completed_hour,
    parameters,
    save_capture,
)
from tests.test_monitoring_metric_collector import (
    BACKEND_CREDENTIAL,
    OWNER,
    collect,
    configuration,
    metric_console,
)

MAXIMUM = 2**32 - 1


@pytest.fixture
def collector_portal(monkeypatch):
    # The collector suite's synthetic Portal: it also verifies the backend collector credential.
    peer = FakePortal()
    peer.overrides["sharing/rest/community/self"] = lambda request: (
        ok({"username": OWNER, "disabled": False})
        if request.headers.get("X-Esri-Authorization") == f"Bearer {BACKEND_CREDENTIAL}"
        else peer.default(request)
    )
    route_outbound(monkeypatch, peer)
    return peer


def handles(state="complete", count=MAXIMUM):
    if state == "complete":
        item = SystemHandleMeasurement(completeness="complete", handle_count=count)
    else:
        item = SystemHandleMeasurement(completeness="unavailable", issues=issues(IssueCode(state)))
    return item.model_dump(mode="json")


def handle_payload(item=None):
    body = payload()
    body["windows"]["handles"] = handles() if item is None else item
    return body


async def read_metrics(body, **console):
    async with host_console(agent=SyntheticAgent(body), **console) as (app, runtime, agent, accesses):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            return response, agent


# Live agent -> Console route -------------------------------------------------------------------


@pytest.mark.parametrize("count", [0, 1, MAXIMUM])
def test_exact_system_counts_cross_the_console_route(portal, count):
    response, agent = asyncio.run(read_metrics(handle_payload(handles(count=count))))
    body = response.json()
    assert response.status_code == 200 and body["availability"] == "available" and body["complete"]
    item = body["telemetry"]["windows"]["handles"]
    assert item["handle_count"] == count and f'"handle_count":{count}' in response.text
    assert item["scope"] == "system" and item["count_semantics"] == "native_point_observation"
    notes = body["interpretation"]
    assert HANDLE_INTERPRETATION in notes and DISK_LATENCY_INTERPRETATION in notes
    assert notes[-1] == NETWORK_INTERPRETATION and len(agent.contacts) == 1


def composed_payload(item):
    # Actual synthetic readers: CPU/memory/disk, two network interfaces, disk latency and IIS.
    body = json.loads(fixture_telemetry(network=True, disk_latency=True, handles=True).model_dump_json())
    # Keep only the complete latency volume, so handles is the sole source that can be incomplete.
    body["windows"]["disk_latency"] = body["windows"]["disk_latency"][:1]
    body["windows"]["handles"] = item
    return body


def assert_other_evidence_preserved(body):
    windows = body["telemetry"]["windows"]
    assert windows["cpu"]["completeness"] == "complete" and windows["cpu"]["utilization_percent"] == 36
    assert windows["memory"]["completeness"] == "complete" and windows["memory"]["used_bytes"] == 8 * 1024**3
    [disk] = windows["disks"]
    assert disk["completeness"] == "complete" and disk["used_bytes"] == 150 * 1024**3
    first, second = windows["network"]
    assert first["completeness"] == second["completeness"] == "complete"
    assert first["received_bytes"] == str(2**64 - 1) and first["transmit_discard_packets"] == str(2**53 + 1)
    assert second["sent_bytes"] == "2048"
    [latency] = windows["disk_latency"]
    assert latency["completeness"] == "complete" and latency["read_latency_ms"] == 2.5
    assert latency["completed_writes"] == str(2**53 + 1) and latency["window_seconds"] == 4.0
    [file] = body["telemetry"]["iis"]["files"]
    assert file["completeness"] == "complete"
    assert sorted(record["duration_ms"] for record in file["records"]) == [0, 0, 1500]


@pytest.mark.parametrize("reason", ["platform_unsupported", "source_unavailable", "invalid_handle_sample"])
def test_unknown_count_is_partial_without_discarding_other_evidence(portal, reason):
    response, _ = asyncio.run(read_metrics(handle_payload(handles(reason))))
    body = response.json()
    assert body["availability"] == "partial" and not body["complete"] and body["failure"] is None
    windows = body["telemetry"]["windows"]
    assert windows["cpu"]["utilization_percent"] == 12.5 and windows["memory"]["used_bytes"] == 750
    assert body["telemetry"]["iis"]["files"][0]["records"][0]["duration_ms"] == 1500
    assert windows["handles"]["handle_count"] is None
    assert [issue["code"] for issue in windows["handles"]["issues"]] == [reason]

    # Control: with every other configured source complete, the complete count yields available.
    control, _ = asyncio.run(read_metrics(composed_payload(handles())))
    control_body = control.json()
    assert control_body["availability"] == "available" and control_body["complete"]
    assert control_body["telemetry"]["windows"]["handles"]["handle_count"] == MAXIMUM
    assert_other_evidence_preserved(control_body)
    # Only the handle count is unknown: the result becomes partial and every other value is kept.
    composed, _ = asyncio.run(read_metrics(composed_payload(handles(reason))))
    composed_body = composed.json()
    assert composed_body["availability"] == "partial" and not composed_body["complete"]
    assert composed_body["failure"] is None
    unknown = composed_body["telemetry"]["windows"]["handles"]
    assert unknown["handle_count"] is None and [issue["code"] for issue in unknown["issues"]] == [reason]
    assert_other_evidence_preserved(composed_body)


@pytest.mark.parametrize("explicit_null", [False, True])
def test_absent_or_null_count_is_unreported_and_keeps_the_legacy_shape(portal, explicit_null):
    body = payload()
    assert "handles" not in body["windows"]
    if explicit_null:
        body["windows"]["handles"] = None
    response, _ = asyncio.run(read_metrics(body))
    result = response.json()
    # Unreported is not a configured source state, so completeness is unchanged.
    assert result["availability"] == "available" and result["complete"]
    assert "handles" not in result["telemetry"]["windows"]


def mutate(name):
    body = handle_payload()
    item = body["windows"]["handles"]
    if name == "boolean":
        item["handle_count"] = True
    elif name == "float":
        item["handle_count"] = 5.0
    elif name == "text":
        item["handle_count"] = "5"
    elif name == "negative":
        item["handle_count"] = -1
    elif name == "overflow":
        item["handle_count"] = 2**32
    elif name == "complete_null":
        item["handle_count"] = None
    elif name == "complete_with_issue":
        item["issues"] = [{"code": "source_unavailable"}]
    elif name == "unavailable_with_count":
        body["windows"]["handles"] = handles("source_unavailable") | {"handle_count": 3}
    elif name == "unavailable_without_reason":
        body["windows"]["handles"] = handles("source_unavailable") | {"issues": []}
    elif name == "foreign_reason":
        body["windows"]["handles"] = handles("source_unavailable") | {
            "issues": [{"code": "first_cpu_sample"}]
        }
    elif name == "two_reasons":
        body["windows"]["handles"] = handles("source_unavailable") | {
            "issues": [{"code": "source_unavailable"}, {"code": "invalid_handle_sample"}]
        }
    elif name == "partial":
        item["completeness"] = "partial"
    elif name == "issue_message":
        body["windows"]["handles"] = handles("source_unavailable")
        body["windows"]["handles"]["issues"][0]["message"] = PRIVATE
    elif name == "unknown_code":
        body["windows"]["handles"] = handles("source_unavailable") | {"issues": [{"code": PRIVATE}]}
    elif name == "process_count":
        item["process_count"] = 3
    elif name == "thread_count":
        item["thread_count"] = 3
    elif name == "process_name":
        item["process"] = PRIVATE
    elif name == "scope":
        item["scope"] = "process"
    elif name == "semantics":
        item["count_semantics"] = "rate"
    elif name == "window":
        item["window_seconds"] = 1.0
    elif name == "list":
        body["windows"]["handles"] = [item]
    elif name == "number":
        body["windows"]["handles"] = MAXIMUM
    return body


MUTATIONS = [
    "boolean",
    "float",
    "text",
    "negative",
    "overflow",
    "complete_null",
    "complete_with_issue",
    "unavailable_with_count",
    "unavailable_without_reason",
    "foreign_reason",
    "two_reasons",
    "partial",
    "issue_message",
    "unknown_code",
    "process_count",
    "thread_count",
    "process_name",
    "scope",
    "semantics",
    "window",
    "list",
    "number",
]


@pytest.mark.parametrize("name", MUTATIONS)
def test_malformed_contradictory_or_disclosing_counts_are_rejected_privately(portal, name, caplog):
    response, agent = asyncio.run(read_metrics(mutate(name)))
    body = response.json()
    assert body["failure"] == "INVALID_RESPONSE" and body["telemetry"] is None and not body["complete"]
    assert PRIVATE not in response.text + caplog.text and agent.streams[0].closed


def test_ungranted_actor_is_denied_before_handle_agent_contact(portal):
    response, agent = asyncio.run(read_metrics(handle_payload(), grants=[grant("bob")]))
    assert response.status_code == 403 and response.json()["code"] == "HOST_READ_DENIED"
    assert not agent.contacts and str(MAXIMUM) not in response.text


def test_session_ending_during_handle_read_withholds_the_count(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(handle_payload()).encode()], arrived=arrived, release=release)
        async with (
            host_console(agent=SyntheticAgent(stream=stream)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            pending = asyncio.create_task(client.get("/api/monitoring/host-metrics", params={"source": KEY}))
            try:
                # A regression that never contacts the agent fails here instead of hanging.
                async with asyncio.timeout(3):
                    await arrived.wait()
                await sign_out(client)
                release.set()
                response = await asyncio.wait_for(pending, 3)
                assert response.status_code == 401 and str(MAXIMUM) not in response.text and stream.closed
            finally:
                release.set()
                if not pending.done():
                    pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(run())


def test_actual_synthetic_readers_produce_counts_the_console_accepts():
    telemetry = fixture_telemetry(handles=True)
    parsed = HostMetricRuntime._parse(telemetry.model_dump_json().encode()).windows.handles
    assert parsed.completeness == "complete" and parsed.handle_count == HANDLE_COUNT
    unavailable = fixture_telemetry(partial=True, handles=True).windows.handles
    assert unavailable.completeness == "unavailable" and unavailable.handle_count is None
    assert [issue.code for issue in unavailable.issues] == [IssueCode.SOURCE_UNAVAILABLE]
    # Default fixtures stay unchanged and legacy-shaped.
    assert "handles" not in fixture_telemetry().model_dump_json()


# Saved collections and retention ---------------------------------------------------------------


def host_result(*, windows_at, item=None, include=True):
    body = handle_payload(item) if include else payload()
    body["windows"]["checked_at"] = windows_at.isoformat()
    body["checked_at"] = body["iis"]["checked_at"] = windows_at.isoformat()
    return HostMetricResult(
        source_ref=KEY,
        checked_at=windows_at,
        sampled_at=windows_at,
        availability="available",
        complete=True,
        message="Synthetic retained host evidence.",
        telemetry=HostMetricRuntime._parse(json.dumps(body).encode()),
    )


def stored(report, collected_at):
    return StoredMetricCollection(
        id="e" * 32,
        kind="host",
        source=KEY,
        checked_at=report.checked_at,
        collected_at=collected_at,
        report=report,
    )


def test_retention_keeps_the_exact_count_and_drops_it_with_an_expired_windows_report():
    now = datetime.now(UTC)
    current = MetricCollectionRepository.retained(stored(host_result(windows_at=now), now), now)
    text = current.model_dump_json(exclude_computed_fields=True)
    assert f'"handle_count":{MAXIMUM}' in text
    reopened = StoredMetricCollection.model_validate_json(text)
    assert reopened.report.telemetry.windows.handles.handle_count == MAXIMUM

    report = host_result(windows_at=now)
    old = now - timedelta(days=15)
    report.telemetry = report.telemetry.model_copy(
        update={"windows": report.telemetry.windows.model_copy(update={"checked_at": old})}
    )
    expired = MetricCollectionRepository.retained(stored(report, now), now)
    assert expired.report.telemetry.windows is None and str(MAXIMUM) not in expired.model_dump_json()


def test_legacy_or_null_retained_records_reopen_and_corrupt_counts_are_refused():
    now = datetime.now(UTC)
    legacy = json.loads(
        stored(host_result(windows_at=now, include=False), now).model_dump_json(exclude_computed_fields=True)
    )
    assert "handles" not in legacy["report"]["telemetry"]["windows"]
    # Snapshots saved before the handle note existed carry only the earlier notes.
    legacy["report"]["interpretation"] = legacy["report"]["interpretation"][:3] + [
        DISK_LATENCY_INTERPRETATION,
        NETWORK_INTERPRETATION,
    ]
    assert (
        StoredMetricCollection.model_validate_json(json.dumps(legacy)).report.telemetry.windows.handles
        is None
    )
    legacy["report"]["telemetry"]["windows"]["handles"] = None
    assert (
        StoredMetricCollection.model_validate_json(json.dumps(legacy)).report.telemetry.windows.handles
        is None
    )
    for change in (
        {"handle_count": True},
        {"handle_count": 2**32},
        {"issues": [{"code": "source_unavailable"}]},
    ):
        corrupt = json.loads(
            stored(host_result(windows_at=now), now).model_dump_json(exclude_computed_fields=True)
        )
        corrupt["report"]["telemetry"]["windows"]["handles"].update(change)
        with pytest.raises(ValueError):
            StoredMetricCollection.model_validate_json(json.dumps(corrupt))


def test_saved_collector_retains_the_count_behind_the_current_exact_grant(
    collector_portal, isolated_operation_storage
):
    async def run():
        agent = FixtureAgentHandler(handles=True)
        async with (
            metric_console(configuration(), collector_portal, agent=agent) as (app, connector, agent),
            browser(app) as client,
        ):
            await sign_in(client, OWNER)
            job = await collect(app.state.operations)
            assert len(job.result.collections) == 2
            latest = await client.get(
                "/api/monitoring/metric-latest", params={"kind": "host", "source": COMPLETE_SOURCE}
            )
            assert latest.status_code == 200, latest.text
            windows = latest.json()["report"]["telemetry"]["windows"]
            assert windows["handles"]["handle_count"] == HANDLE_COUNT
            assert windows["cpu"]["utilization_percent"] == 36
            await sign_out(client)
            # fixture-reader has no grant for the complete source.
            await sign_in(client, "fixture-reader")
            denied = await client.get(
                "/api/monitoring/metric-latest", params={"kind": "host", "source": COMPLETE_SOURCE}
            )
            assert denied.status_code == 403 and str(HANDLE_COUNT) not in denied.text
        assert f'"handle_count":{HANDLE_COUNT}' in persisted_text(isolated_operation_storage)

    asyncio.run(run())


# Selected-hour captures ------------------------------------------------------------------------


def test_selected_hour_projects_the_count_and_legacy_captures_as_unreported(
    collector_portal, isolated_operation_storage
):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            with_count, _ = await save_capture(app, hour, kind="host", handles=True)
            legacy, _ = await save_capture(app, hour, kind="host")
            await sign_in(client, OWNER)
            response = await client.get(
                ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE)
            )
            assert response.status_code == 200, response.text
            captures = {capture["id"]: capture for capture in response.json()["snapshots"]}
            counted = captures[with_count.id]["windows"]["handles"]
            assert counted["handle_count"] == HANDLE_COUNT and counted["scope"] == "system"
            assert captures[legacy.id]["windows"]["handles"] is None
            assert_private_read(response)
            assert not agent.contacts

    asyncio.run(run())


def test_selected_hour_count_requires_a_current_grant(collector_portal, isolated_operation_storage):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            await save_capture(app, hour, kind="host", handles=True)
            await sign_in(client, "fixture-reader")
            response = await client.get(
                ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE)
            )
            assert response.status_code == 403 and "snapshots" not in response.json()
            assert str(HANDLE_COUNT) not in response.text and not agent.contacts

    asyncio.run(run())


def test_sign_out_during_selected_hour_read_withholds_the_count(
    collector_portal, monkeypatch, isolated_operation_storage
):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            await save_capture(app, hour, kind="host", handles=True)
            await sign_in(client, OWNER)
            reached, release = asyncio.Event(), asyncio.Event()
            original = MetricCaptureHistoryStorage.read

            async def held(storage, *args, **kwargs):
                result = await original(storage, *args, **kwargs)
                reached.set()
                await release.wait()
                return result

            monkeypatch.setattr(MetricCaptureHistoryStorage, "read", held)
            task = asyncio.create_task(
                client.get(ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE))
            )
            try:
                async with asyncio.timeout(3):
                    await reached.wait()
                await sign_out(client)
                release.set()
                response = await asyncio.wait_for(task, 3)
                assert response.status_code == 401 and str(HANDLE_COUNT) not in response.text
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
