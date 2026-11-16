"""Network counters through the actual Console route, wire validation and retention; agent HTTP is synthetic."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from app.agent.models import (
    AgentIssue,
    DiskMeasurement,
    IssueCode,
    NetworkInterfaceMeasurement,
    issues,
)
from app.monitoring.hosts.host_models import NETWORK_INTERPRETATION, HostMetricResult
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_storage import MetricCollectionRepository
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
from tests.test_host_metric_api import (
    portal as portal,
)

MAX = str(2**64 - 1)
COUNTERS = (
    "received_bytes",
    "sent_bytes",
    "receive_error_packets",
    "transmit_error_packets",
    "receive_discard_packets",
    "transmit_discard_packets",
)


def interface(resource_id="resource-0c000001", *, unavailable=False):
    if unavailable:
        item = NetworkInterfaceMeasurement(
            resource_id=resource_id, completeness="unavailable", issues=issues(IssueCode.SOURCE_UNAVAILABLE)
        )
    else:
        item = NetworkInterfaceMeasurement(
            resource_id=resource_id,
            completeness="complete",
            **dict(zip(COUNTERS, (MAX, "0", "0", "3", "0", "0"), strict=True)),
        )
    return item.model_dump(mode="json")


def network_payload(*items):
    body = payload()
    body["windows"]["network"] = list(items) if items else [interface()]
    return body


async def read_metrics(body, **console):
    async with host_console(agent=SyntheticAgent(body), **console) as (app, runtime, agent, accesses):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            return response, agent


def test_exact_unsigned_and_zero_counters_cross_the_console_route_as_text(portal):
    response, agent = asyncio.run(read_metrics(network_payload(interface(), interface("resource-0c000002"))))
    body = response.json()
    assert response.status_code == 200 and body["availability"] == "available" and body["complete"]
    first, second = body["telemetry"]["windows"]["network"]
    assert (
        first["received_bytes"] == MAX
        and first["sent_bytes"] == "0"
        and first["transmit_error_packets"] == "3"
    )
    assert second["resource_id"] == "resource-0c000002"
    assert first["counter_semantics"] == "native_cumulative_counter"
    assert f'"received_bytes":"{MAX}"' in response.text
    assert NETWORK_INTERPRETATION in body["interpretation"]
    assert body["telemetry"]["windows"]["cpu"]["utilization_percent"] == 12.5
    assert len(agent.contacts) == 1


def test_unavailable_interface_is_partial_without_discarding_cpu_memory_or_iis(portal):
    response, _ = asyncio.run(
        read_metrics(network_payload(interface(), interface("resource-0c000002", unavailable=True)))
    )
    body = response.json()
    assert body["availability"] == "partial" and not body["complete"] and body["failure"] is None
    windows = body["telemetry"]["windows"]
    assert windows["cpu"]["utilization_percent"] == 12.5 and windows["memory"]["used_bytes"] == 750
    assert body["telemetry"]["iis"]["files"][0]["records"][0]["duration_ms"] == 1500
    missing = windows["network"][1]
    assert missing["completeness"] == "unavailable" and missing["issues"][0]["code"] == "source_unavailable"
    assert all(missing[name] is None for name in COUNTERS)
    assert windows["network"][0]["received_bytes"] == MAX


def test_legacy_agent_payload_without_network_still_reads_and_stays_legacy_shaped(portal):
    body = payload()
    assert "network" not in body["windows"]
    response, _ = asyncio.run(read_metrics(body))
    result = response.json()
    assert result["availability"] == "available" and result["complete"]
    assert "network" not in result["telemetry"]["windows"]


def mutate(name):
    body = network_payload(interface(), interface("resource-0c000002"))
    items = body["windows"]["network"]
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
    elif name == "complete_null":
        items[0]["sent_bytes"] = None
    elif name == "unavailable_value":
        items[1] = interface("resource-0c000002", unavailable=True) | {"received_bytes": "1"}
    elif name == "partial":
        items[1] = interface("resource-0c000002", unavailable=True) | {"completeness": "partial"}
    elif name == "json_number":
        items[0]["received_bytes"] = 2**64 - 1
    elif name == "leading_zero":
        items[0]["sent_bytes"] = "00"
    elif name == "over_u64":
        items[0]["received_bytes"] = str(2**64)
    elif name == "negative":
        items[0]["received_bytes"] = "-1"
    elif name == "native_alias":
        items[0]["alias"] = PRIVATE
    elif name == "native_guid":
        items[0]["interface_guid"] = PRIVATE
    elif name == "too_many":
        body["windows"]["network"] = [interface(f"resource-0c00001{n}") for n in range(9)]
    elif name == "issue_message":
        items[1] = interface("resource-0c000002", unavailable=True)
        items[1]["issues"][0]["message"] = PRIVATE
    elif name == "unknown_issue":
        items[1] = interface("resource-0c000002", unavailable=True)
        items[1]["issues"][0] = {"code": PRIVATE.lower()}
    elif name == "not_list":
        body["windows"]["network"] = {"resource-0c000001": PRIVATE}
    elif name == "start_semantics":
        items[0]["counter_semantics"] = "cumulative_since_interface_start"
    return body


@pytest.mark.parametrize(
    "name",
    [
        "duplicate_alias",
        "disk_collision",
        "complete_null",
        "unavailable_value",
        "partial",
        "json_number",
        "leading_zero",
        "over_u64",
        "negative",
        "native_alias",
        "native_guid",
        "too_many",
        "issue_message",
        "unknown_issue",
        "not_list",
        "start_semantics",
    ],
)
def test_inconsistent_or_disclosing_network_evidence_is_rejected_privately(portal, name, caplog):
    response, agent = asyncio.run(read_metrics(mutate(name)))
    body = response.json()
    assert body["failure"] == "INVALID_RESPONSE" and body["telemetry"] is None and not body["complete"]
    assert PRIVATE not in response.text + caplog.text and agent.streams[0].closed


def test_ungranted_actor_is_denied_before_network_agent_contact(portal):
    response, agent = asyncio.run(read_metrics(network_payload(), grants=[grant("bob")]))
    assert response.status_code == 403 and response.json()["code"] == "HOST_READ_DENIED"
    assert not agent.contacts and MAX not in response.text


def test_session_ending_during_network_read_withholds_counters(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(network_payload()).encode()], arrived=arrived, release=release)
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
            assert response.status_code == 401 and MAX not in response.text and stream.closed

    asyncio.run(run())


def host_result(*, windows_at, network=True):
    body = network_payload() if network else payload()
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
        id="d" * 32,
        kind="host",
        source=KEY,
        checked_at=report.checked_at,
        collected_at=collected_at,
        report=report,
    )


def test_retention_keeps_current_text_and_drops_expired_network_with_its_windows_report():
    now = datetime.now(UTC)
    current = MetricCollectionRepository.retained(stored(host_result(windows_at=now), now), now)
    payload_text = current.model_dump_json(exclude_computed_fields=True)
    assert f'"received_bytes":"{MAX}"' in payload_text
    reopened = StoredMetricCollection.model_validate_json(payload_text)
    assert reopened.report.telemetry.windows.network[0].received_bytes == MAX

    old = now - timedelta(days=15)
    report = host_result(windows_at=now, network=True)
    report.telemetry = report.telemetry.model_copy(
        update={"windows": report.telemetry.windows.model_copy(update={"checked_at": old})}
    )
    expired = MetricCollectionRepository.retained(stored(report, now), now)
    assert expired.report.telemetry.windows is None and not expired.report.complete
    assert MAX not in expired.model_dump_json()


def test_legacy_retained_snapshot_with_three_notes_and_no_network_reopens_as_unknown():
    now = datetime.now(UTC)
    legacy = json.loads(
        stored(host_result(windows_at=now, network=False), now).model_dump_json(exclude_computed_fields=True)
    )
    assert "network" not in legacy["report"]["telemetry"]["windows"]
    assert legacy["report"]["interpretation"][-1] == NETWORK_INTERPRETATION
    legacy["report"]["interpretation"] = legacy["report"]["interpretation"][:3]
    reopened = StoredMetricCollection.model_validate_json(json.dumps(legacy))
    assert reopened.report.telemetry.windows.network == ()
    assert len(reopened.report.interpretation) == 3
    assert AgentIssue(code=IssueCode.INVALID_NETWORK_SAMPLE).message.startswith("Network interface counters")
