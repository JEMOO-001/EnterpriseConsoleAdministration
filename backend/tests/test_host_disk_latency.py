"""Disk latency through the actual Console route, wire validation and retention; agent HTTP is synthetic."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from app.agent.models import (
    DiskLatencyMeasurement,
    DiskMeasurement,
    IssueCode,
    NetworkInterfaceMeasurement,
    issues,
)
from app.monitoring.hosts.host_models import (
    DISK_LATENCY_INTERPRETATION,
    NETWORK_INTERPRETATION,
    HostMetricResult,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_storage import MetricCollectionRepository
from tests.fixture_host_metrics import LATENCY_IDS, LATENCY_PRIVATE, fixture_telemetry
from tests.operations_support import browser, sign_in, sign_out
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

EXACT = str(2**53 + 1)


def volume(resource_id="resource-0e000001", *, state="complete"):
    if state == "complete":
        item = DiskLatencyMeasurement(
            resource_id=resource_id,
            completeness="complete",
            window_seconds=2.0,
            completed_reads=EXACT,
            completed_writes="1",
            read_latency_ms=0.0001,
            write_latency_ms=0.0,
        )
    elif state == "idle":
        item = DiskLatencyMeasurement(
            resource_id=resource_id,
            completeness="partial",
            issues=issues(IssueCode.NO_COMPLETED_WRITES),
            window_seconds=2.0,
            completed_reads="2",
            completed_writes="0",
            read_latency_ms=4.25,
        )
    elif state == "first":
        item = DiskLatencyMeasurement(
            resource_id=resource_id,
            completeness="partial",
            issues=issues(IssueCode.FIRST_DISK_LATENCY_SAMPLE),
        )
    else:
        item = DiskLatencyMeasurement(
            resource_id=resource_id, completeness="unavailable", issues=issues(IssueCode.SOURCE_UNAVAILABLE)
        )
    return item.model_dump(mode="json")


def latency_payload(*items):
    body = payload()
    body["windows"]["disk_latency"] = list(items) if items else [volume()]
    return body


async def read_metrics(body, **console):
    async with host_console(agent=SyntheticAgent(body), **console) as (app, runtime, agent, accesses):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            return response, agent


def test_exact_counts_zero_and_tiny_means_cross_the_console_route(portal):
    response, agent = asyncio.run(read_metrics(latency_payload(volume(), volume("resource-0e000002"))))
    body = response.json()
    assert response.status_code == 200 and body["availability"] == "available" and body["complete"]
    first, second = body["telemetry"]["windows"]["disk_latency"]
    assert first["completed_reads"] == EXACT and f'"completed_reads":"{EXACT}"' in response.text
    assert first["read_latency_ms"] == 0.0001 and first["write_latency_ms"] == 0.0
    assert first["latency_semantics"] == "native_counter_delta_mean" and first["unit"] == "milliseconds"
    assert second["resource_id"] == "resource-0e000002"
    notes = body["interpretation"]
    assert DISK_LATENCY_INTERPRETATION in notes and notes[-1] == NETWORK_INTERPRETATION
    assert len(agent.contacts) == 1


@pytest.mark.parametrize("state", ["idle", "first", "unavailable"])
def test_unknown_latency_is_partial_without_discarding_cpu_memory_or_iis(portal, state):
    response, _ = asyncio.run(
        read_metrics(latency_payload(volume(), volume("resource-0e000002", state=state)))
    )
    body = response.json()
    assert body["availability"] == "partial" and not body["complete"] and body["failure"] is None
    windows = body["telemetry"]["windows"]
    assert windows["cpu"]["utilization_percent"] == 12.5 and windows["memory"]["used_bytes"] == 750
    assert body["telemetry"]["iis"]["files"][0]["records"][0]["duration_ms"] == 1500
    unknown = windows["disk_latency"][1]
    assert unknown["completeness"] != "complete" and unknown["issues"]
    assert windows["disk_latency"][0]["completed_reads"] == EXACT


def test_legacy_agent_payload_without_latency_still_reads_and_stays_legacy_shaped(portal):
    body = payload()
    assert "disk_latency" not in body["windows"]
    response, _ = asyncio.run(read_metrics(body))
    result = response.json()
    assert result["availability"] == "available" and result["complete"]
    assert "disk_latency" not in result["telemetry"]["windows"]


def mutate(name):
    body = latency_payload(volume(), volume("resource-0e000002", state="idle"))
    items = body["windows"]["disk_latency"]
    if name == "duplicate_alias":
        items[1]["resource_id"] = items[0]["resource_id"]
    elif name == "disk_collision":
        body["windows"]["disks"] = [
            DiskMeasurement(
                resource_id=items[0]["resource_id"],
                completeness="complete",
                total_bytes=2,
                free_bytes=1,
                used_bytes=1,
            ).model_dump(mode="json")
        ]
    elif name == "network_collision":
        body["windows"]["network"] = [
            NetworkInterfaceMeasurement(
                resource_id=items[1]["resource_id"],
                completeness="unavailable",
                issues=issues(IssueCode.SOURCE_UNAVAILABLE),
            ).model_dump(mode="json")
        ]
    elif name == "complete_null":
        items[0]["write_latency_ms"] = None
    elif name == "idle_latency":
        items[1]["write_latency_ms"] = 0.0
    elif name == "idle_without_reason":
        items[1]["issues"] = []
    elif name == "extra_reason":
        items[1]["issues"].append({"code": "source_unavailable"})
    elif name == "foreign_reason":
        items[1] = volume("resource-0e000002", state="first")
        items[1]["issues"][0] = {"code": "invalid_network_sample"}
    elif name == "unavailable_value":
        items[1] = volume("resource-0e000002", state="unavailable") | {"completed_reads": "1"}
    elif name == "json_number":
        items[0]["completed_reads"] = 2**53 + 1
    elif name == "boolean_latency":
        items[0]["read_latency_ms"] = True
    elif name == "negative_latency":
        items[0]["read_latency_ms"] = -1.0
    elif name == "short_window":
        items[0]["window_seconds"] = 0.5
    elif name == "leading_zero":
        items[0]["completed_writes"] = "01"
    elif name == "native_volume":
        items[0]["volume_name"] = PRIVATE
    elif name == "native_drive":
        items[0]["drive"] = "D:"
    elif name == "too_many":
        body["windows"]["disk_latency"] = [volume(f"resource-0e00001{n}") for n in range(9)]
    elif name == "issue_message":
        items[1]["issues"][0]["message"] = PRIVATE
    elif name == "semantics":
        items[0]["latency_semantics"] = "mean_of_all_io"
    elif name == "unit":
        items[0]["unit"] = "seconds"
    elif name == "not_list":
        body["windows"]["disk_latency"] = {"resource-0e000001": PRIVATE}
    return body


@pytest.mark.parametrize(
    "name",
    [
        "duplicate_alias",
        "disk_collision",
        "network_collision",
        "complete_null",
        "idle_latency",
        "idle_without_reason",
        "extra_reason",
        "foreign_reason",
        "unavailable_value",
        "json_number",
        "boolean_latency",
        "negative_latency",
        "short_window",
        "leading_zero",
        "native_volume",
        "native_drive",
        "too_many",
        "issue_message",
        "semantics",
        "unit",
        "not_list",
    ],
)
def test_inconsistent_or_disclosing_latency_evidence_is_rejected_privately(portal, name, caplog):
    response, agent = asyncio.run(read_metrics(mutate(name)))
    body = response.json()
    assert body["failure"] == "INVALID_RESPONSE" and body["telemetry"] is None and not body["complete"]
    assert PRIVATE not in response.text + caplog.text and agent.streams[0].closed


def test_ungranted_actor_is_denied_before_latency_agent_contact(portal):
    response, agent = asyncio.run(read_metrics(latency_payload(), grants=[grant("bob")]))
    assert response.status_code == 403 and response.json()["code"] == "HOST_READ_DENIED"
    assert not agent.contacts and EXACT not in response.text


def test_session_ending_during_latency_read_withholds_values(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(latency_payload()).encode()], arrived=arrived, release=release)
        async with (
            host_console(agent=SyntheticAgent(stream=stream)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            pending = asyncio.create_task(client.get("/api/monitoring/host-metrics", params={"source": KEY}))
            await arrived.wait()
            await sign_out(client)
            release.set()
            response = await pending
            assert response.status_code == 401 and EXACT not in response.text and stream.closed

    asyncio.run(run())


def test_actual_synthetic_readers_produce_evidence_the_console_accepts():
    telemetry = fixture_telemetry(disk_latency=True)
    parsed = HostMetricRuntime._parse(telemetry.model_dump_json().encode())
    first, second = parsed.windows.disk_latency
    assert [first.resource_id, second.resource_id] == list(LATENCY_IDS)
    assert first.completeness == "complete" and first.window_seconds == 4.0
    assert (
        first.read_latency_ms == 2.5 and first.completed_writes == EXACT and first.write_latency_ms == 0.0001
    )
    assert second.completeness == "partial" and second.read_latency_ms == 0.0
    assert [issue.code for issue in second.issues] == [IssueCode.NO_COMPLETED_WRITES]
    text = telemetry.model_dump_json()
    assert all(private.lower() not in text.lower() for private in LATENCY_PRIVATE)
    unavailable = fixture_telemetry(partial=True, disk_latency=True).windows.disk_latency
    assert all(item.completeness == "unavailable" for item in unavailable)
    # Default fixtures stay unchanged and legacy-shaped.
    assert "disk_latency" not in fixture_telemetry().model_dump_json()


def host_result(*, windows_at, latency=True):
    body = latency_payload(volume(), volume("resource-0e000002", state="idle")) if latency else payload()
    body["windows"]["checked_at"] = windows_at.isoformat()
    body["checked_at"] = body["iis"]["checked_at"] = windows_at.isoformat()
    return HostMetricResult(
        source_ref=KEY,
        checked_at=windows_at,
        sampled_at=windows_at,
        availability="partial",
        complete=False,
        message="Synthetic retained host evidence.",
        telemetry=HostMetricRuntime._parse(json.dumps(body).encode()),
    )


def stored(report, collected_at):
    return StoredMetricCollection(
        id="d" * 32,
        kind="host",
        source=KEY,
        checked_at=report.checked_at,
        collected_at=collected_at,
        report=report,
    )


def test_retention_keeps_exact_text_and_drops_expired_latency_with_its_windows_report():
    now = datetime.now(UTC)
    current = MetricCollectionRepository.retained(stored(host_result(windows_at=now), now), now)
    text = current.model_dump_json(exclude_computed_fields=True)
    assert f'"completed_reads":"{EXACT}"' in text
    reopened = StoredMetricCollection.model_validate_json(text)
    assert reopened.report.telemetry.windows.disk_latency[0].completed_reads == EXACT
    assert reopened.report.telemetry.windows.disk_latency[1].write_latency_ms is None

    report = host_result(windows_at=now)
    old = now - timedelta(days=15)
    report.telemetry = report.telemetry.model_copy(
        update={"windows": report.telemetry.windows.model_copy(update={"checked_at": old})}
    )
    expired = MetricCollectionRepository.retained(stored(report, now), now)
    assert expired.report.telemetry.windows is None and EXACT not in expired.model_dump_json()


def test_legacy_retained_snapshots_reopen_without_latency_and_corrupt_states_are_refused():
    now = datetime.now(UTC)
    legacy = json.loads(
        stored(host_result(windows_at=now, latency=False), now).model_dump_json(exclude_computed_fields=True)
    )
    assert "disk_latency" not in legacy["report"]["telemetry"]["windows"]
    legacy["report"]["interpretation"] = legacy["report"]["interpretation"][:3] + [NETWORK_INTERPRETATION]
    reopened = StoredMetricCollection.model_validate_json(json.dumps(legacy))
    assert reopened.report.telemetry.windows.disk_latency == ()
    corrupt = json.loads(
        stored(host_result(windows_at=now), now).model_dump_json(exclude_computed_fields=True)
    )
    corrupt["report"]["telemetry"]["windows"]["disk_latency"][1]["issues"] = []
    with pytest.raises(ValueError):
        StoredMetricCollection.model_validate_json(json.dumps(corrupt))
