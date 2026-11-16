"""Restart indicators through the actual Console routes, retention, collector and selected-hour reads.

Agent HTTP and native drivers are synthetic; no registry, host, Portal or SQL Server is contacted.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from app.agent.models import (
    CpuMeasurement,
    IssueCode,
    MemoryMeasurement,
    RestartIndicatorMeasurement,
    RestartIndicatorObservation,
    issues,
    restart_completeness,
)
from app.monitoring.hosts.host_models import (
    NETWORK_INTERPRETATION,
    RESTART_INDICATOR_INTERPRETATION,
    HostMetricResult,
    with_restart_note,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_history_storage import MetricCaptureHistoryStorage
from app.monitoring.metrics.metric_storage import MetricCollectionRepository
from tests.fixture_host_metrics import COMPLETE_SOURCE, FixtureAgentHandler, fixture_telemetry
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

NAMES = ("component_servicing", "windows_update", "delayed_file_operations")
RAW = ("rebootpending", "rebootrequired", "pendingfilerenameoperations", "session manager", "hkey")
SETTLE_SECONDS = 3


async def settle(task: asyncio.Task) -> bool:
    """Cancel a held request task if needed and wait for it at most SETTLE_SECONDS.

    asyncio.wait neither raises the task's own exception nor swallows cancellation of the
    caller, so cleanup in finally cannot mask the test's original failure. A finished task's
    exception is retrieved so it is not reported as unhandled. A task that ignores
    cancellation is not killed; it is reported as unsettled.
    """
    if not task.done():
        task.cancel()
    done, _ = await asyncio.wait({task}, timeout=SETTLE_SECONDS)
    if task in done and not task.cancelled():
        task.exception()
    return task in done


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


def restart(*outcomes):
    """Each outcome is observed, not_observed or a fixed unknown reason code."""
    outcomes = outcomes or ("observed", "not_observed", "not_observed")
    indicators = tuple(
        RestartIndicatorObservation(completeness="complete", indicator=name, state=outcome)
        if outcome in ("observed", "not_observed")
        else RestartIndicatorObservation(
            completeness="unavailable", indicator=name, state="unknown", issues=issues(IssueCode(outcome))
        )
        for name, outcome in zip(NAMES, outcomes, strict=True)
    )
    return RestartIndicatorMeasurement(
        completeness=restart_completeness(indicators), indicators=indicators
    ).model_dump(mode="json")


def restart_payload(item=None):
    body = payload()
    body["windows"]["restart_indicators"] = restart() if item is None else item
    return body


async def read_metrics(body, **console):
    async with host_console(agent=SyntheticAgent(body), **console) as (app, runtime, agent, accesses):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            return response, agent


def states(item):
    return [indicator["state"] for indicator in item["indicators"]]


# Live agent -> Console route -------------------------------------------------------------------


@pytest.mark.parametrize(
    "outcomes",
    [
        ("observed", "observed", "observed"),
        ("not_observed", "not_observed", "not_observed"),
        ("observed", "not_observed", "observed"),
    ],
)
def test_known_indicators_cross_the_route_and_an_observed_flag_is_not_a_failure(portal, outcomes):
    response, agent = asyncio.run(read_metrics(restart_payload(restart(*outcomes))))
    body = response.json()
    assert response.status_code == 200 and body["availability"] == "available" and body["complete"]
    item = body["telemetry"]["windows"]["restart_indicators"]
    assert states(item) == list(outcomes) and item["completeness"] == "complete"
    assert item["presence_semantics"] == "sequential_native_presence_checks"
    assert item["coverage"] == "selected_indicators_only"
    notes = body["interpretation"]
    assert notes.count(RESTART_INDICATOR_INTERPRETATION) == 1 and notes[-1] == NETWORK_INTERPRETATION
    assert notes[-2] == RESTART_INDICATOR_INTERPRETATION and len(agent.contacts) == 1
    # Clock evidence stays independent and its carrier guard still holds.
    assert body["clock"]["native_sample"] == "accepted"
    lowered = response.text.lower()
    assert not [raw for raw in RAW if raw in lowered]


def composed_payload(item):
    # Actual synthetic readers: CPU/memory/disk, network, disk latency, handles, restart and IIS.
    body = json.loads(
        fixture_telemetry(
            network=True, disk_latency=True, handles=True, restart_indicators=True
        ).model_dump_json()
    )
    # Keep only the complete latency volume, so restart is the sole source that can be incomplete.
    body["windows"]["disk_latency"] = body["windows"]["disk_latency"][:1]
    body["windows"]["restart_indicators"] = item
    return body


def assert_other_evidence_preserved(body):
    windows = body["telemetry"]["windows"]
    assert windows["cpu"]["completeness"] == "complete" and windows["cpu"]["utilization_percent"] == 36
    assert windows["memory"]["completeness"] == "complete" and windows["memory"]["used_bytes"] == 8 * 1024**3
    [disk] = windows["disks"]
    assert disk["completeness"] == "complete" and disk["used_bytes"] == 150 * 1024**3
    first, second = windows["network"]
    assert first["completeness"] == second["completeness"] == "complete"
    assert first["received_bytes"] == str(2**64 - 1)
    [latency] = windows["disk_latency"]
    assert latency["completeness"] == "complete" and latency["read_latency_ms"] == 2.5
    assert windows["handles"]["handle_count"] == 2**32 - 1
    [file] = body["telemetry"]["iis"]["files"]
    assert file["completeness"] == "complete"
    assert sorted(record["duration_ms"] for record in file["records"]) == [0, 0, 1500]


@pytest.mark.parametrize(
    "outcomes",
    [
        ("observed", "restart_indicator_access_denied", "not_observed"),
        ("source_unavailable", "not_observed", "invalid_restart_indicator_sample"),
        ("platform_unsupported", "platform_unsupported", "platform_unsupported"),
    ],
)
def test_unknown_indicators_make_the_result_partial_without_discarding_other_evidence(portal, outcomes):
    control, _ = asyncio.run(read_metrics(composed_payload(restart())))
    control_body = control.json()
    assert control_body["availability"] == "available" and control_body["complete"]
    assert_other_evidence_preserved(control_body)

    composed, _ = asyncio.run(read_metrics(composed_payload(restart(*outcomes))))
    body = composed.json()
    assert body["availability"] == "partial" and not body["complete"] and body["failure"] is None
    item = body["telemetry"]["windows"]["restart_indicators"]
    expected = [outcome if outcome in ("observed", "not_observed") else "unknown" for outcome in outcomes]
    assert states(item) == expected
    for indicator, outcome in zip(item["indicators"], outcomes, strict=True):
        if outcome not in ("observed", "not_observed"):
            assert [issue["code"] for issue in indicator["issues"]] == [outcome]
    assert_other_evidence_preserved(body)


def all_unavailable_payload(item):
    body = payload()
    body["iis"] = None
    unavailable = issues(IssueCode.SOURCE_UNAVAILABLE)
    body["windows"]["cpu"] = CpuMeasurement(completeness="unavailable", issues=unavailable).model_dump(
        mode="json"
    )
    body["windows"]["memory"] = MemoryMeasurement(completeness="unavailable", issues=unavailable).model_dump(
        mode="json"
    )
    body["windows"]["restart_indicators"] = item
    return body


def test_existing_host_status_rules_still_decide_the_overall_state(portal):
    # Every configured source unavailable stays unavailable, not partial.
    response, _ = asyncio.run(read_metrics(all_unavailable_payload(restart(*["source_unavailable"] * 3))))
    body = response.json()
    assert body["availability"] == "unavailable" and not body["complete"]
    assert body["clock"]["native_sample"] == "accepted"
    # A known restart check does not upgrade otherwise unavailable evidence beyond partial.
    response, _ = asyncio.run(read_metrics(all_unavailable_payload(restart())))
    assert response.json()["availability"] == "partial"
    # Complete restart evidence without IIS files is still partial under the existing rule.
    body = restart_payload()
    body["iis"] = None
    response, _ = asyncio.run(read_metrics(body))
    assert response.json()["availability"] == "partial" and not response.json()["complete"]


@pytest.mark.parametrize("explicit_null", [False, True])
def test_absent_or_null_indicators_are_unreported_and_add_no_note(portal, explicit_null):
    body = payload()
    assert "restart_indicators" not in body["windows"]
    if explicit_null:
        body["windows"]["restart_indicators"] = None
    response, _ = asyncio.run(read_metrics(body))
    result = response.json()
    assert result["availability"] == "available" and result["complete"]
    assert "restart_indicators" not in result["telemetry"]["windows"]
    assert RESTART_INDICATOR_INTERPRETATION not in result["interpretation"]


def mutate(name):
    body = restart_payload()
    item = body["windows"]["restart_indicators"]
    first = item["indicators"][0]
    if name == "empty":
        item["indicators"] = []
    elif name == "subset":
        item["indicators"] = item["indicators"][:2]
    elif name == "duplicate":
        item["indicators"][1] = dict(first)
    elif name == "reordered":
        item["indicators"].reverse()
    elif name == "extra_indicator":
        item["indicators"].append(dict(first))
    elif name == "foreign_indicator":
        first["indicator"] = "pending_reboot"
    elif name == "completeness_lie":
        item["completeness"] = "partial"
    elif name == "measurement_issue":
        item["issues"] = [{"code": "source_unavailable"}]
    elif name == "restart_required_state":
        first["state"] = "restart_required"
    elif name == "boolean_state":
        first["state"] = True
    elif name == "known_with_issue":
        first["issues"] = [{"code": "source_unavailable"}]
    elif name == "unknown_without_reason":
        first.update(completeness="unavailable", state="unknown", issues=[])
    elif name == "foreign_reason":
        first.update(completeness="unavailable", state="unknown", issues=[{"code": "invalid_handle_sample"}])
    elif name == "issue_message":
        first.update(
            completeness="unavailable",
            state="unknown",
            issues=[{"code": "source_unavailable", "message": PRIVATE}],
        )
    elif name == "unknown_code":
        first.update(completeness="unavailable", state="unknown", issues=[{"code": PRIVATE}])
    elif name == "path":
        first["path"] = PRIVATE
    elif name == "value_payload":
        first["value"] = [PRIVATE]
    elif name == "computer_name":
        item["computer_name"] = PRIVATE
    elif name == "scope":
        item["scope"] = "whole_host"
    elif name == "coverage":
        item["coverage"] = "all_restart_requirements"
    elif name == "semantics":
        item["presence_semantics"] = "atomic_snapshot"
    elif name == "indicators_object":
        item["indicators"] = {"0": first}
    elif name == "list":
        body["windows"]["restart_indicators"] = [item]
    elif name == "text":
        body["windows"]["restart_indicators"] = "observed"
    return body


MUTATIONS = [
    "empty",
    "subset",
    "duplicate",
    "reordered",
    "extra_indicator",
    "foreign_indicator",
    "completeness_lie",
    "measurement_issue",
    "restart_required_state",
    "boolean_state",
    "known_with_issue",
    "unknown_without_reason",
    "foreign_reason",
    "issue_message",
    "unknown_code",
    "path",
    "value_payload",
    "computer_name",
    "scope",
    "coverage",
    "semantics",
    "indicators_object",
    "list",
    "text",
]


@pytest.mark.parametrize("name", MUTATIONS)
def test_malformed_contradictory_or_disclosing_indicators_are_rejected_privately(portal, name, caplog):
    response, agent = asyncio.run(read_metrics(mutate(name)))
    body = response.json()
    assert body["failure"] == "INVALID_RESPONSE" and body["telemetry"] is None and not body["complete"]
    assert PRIVATE not in response.text + caplog.text and agent.streams[0].closed
    # The failure result keeps the default notes and its bounded size.
    assert RESTART_INDICATOR_INTERPRETATION not in body["interpretation"] and len(response.content) < 2048


def test_ungranted_actor_is_denied_before_restart_agent_contact(portal):
    response, agent = asyncio.run(read_metrics(restart_payload(), grants=[grant("bob")]))
    assert response.status_code == 403 and response.json()["code"] == "HOST_READ_DENIED"
    assert not agent.contacts and "restart_indicators" not in response.text


def test_session_ending_during_restart_read_withholds_the_indicators(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(restart_payload()).encode()], arrived=arrived, release=release)
        async with (
            host_console(agent=SyntheticAgent(stream=stream)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            pending = asyncio.create_task(client.get("/api/monitoring/host-metrics", params={"source": KEY}))
            settled = False
            try:
                async with asyncio.timeout(3):
                    await arrived.wait()
                await sign_out(client)
                release.set()
                response = await asyncio.wait_for(pending, 3)
                assert response.status_code == 401 and "restart_indicators" not in response.text
                assert stream.closed
            finally:
                release.set()
                settled = await settle(pending)
            # Reached only when the body passed, so an unsettled task never masks its failure.
            assert settled, "The held host read did not settle within its cleanup bound."

    asyncio.run(run())


def test_actual_synthetic_readers_produce_indicators_the_console_accepts():
    complete = HostMetricRuntime._parse(
        fixture_telemetry(restart_indicators=True).model_dump_json().encode()
    ).windows.restart_indicators
    assert complete.completeness == "complete"
    assert [item.state for item in complete.indicators] == ["observed", "not_observed", "not_observed"]
    partial = fixture_telemetry(partial=True, restart_indicators=True).windows.restart_indicators
    # One denied and one failed check never erase the observed one.
    assert [item.state for item in partial.indicators] == ["observed", "unknown", "unknown"]
    assert partial.completeness == "partial"
    assert "restart_indicators" not in fixture_telemetry().model_dump_json()


def test_restart_note_insertion_is_single_and_keeps_the_network_note_last():
    default = HostMetricResult.model_fields["interpretation"].default
    assert RESTART_INDICATOR_INTERPRETATION not in default
    inserted = with_restart_note(default)
    assert inserted[-2:] == (RESTART_INDICATOR_INTERPRETATION, NETWORK_INTERPRETATION)
    assert with_restart_note(inserted) == inserted and len(inserted) == len(default) + 1
    assert with_restart_note(default[:3])[-1] == RESTART_INDICATOR_INTERPRETATION


# Saved collections and retention ---------------------------------------------------------------


def host_result(*, windows_at, item=None, include=True):
    body = restart_payload(item) if include else payload()
    body["windows"]["checked_at"] = windows_at.isoformat()
    body["checked_at"] = body["iis"]["checked_at"] = windows_at.isoformat()
    result = HostMetricResult(
        source_ref=KEY,
        checked_at=windows_at,
        sampled_at=windows_at,
        availability="available",
        complete=True,
        message="Synthetic retained host evidence.",
        telemetry=HostMetricRuntime._parse(json.dumps(body).encode()),
    )
    if include:
        result.interpretation = with_restart_note(result.interpretation)
    return result


def stored(report, collected_at):
    return StoredMetricCollection(
        id="e" * 32,
        kind="host",
        source=KEY,
        checked_at=report.checked_at,
        collected_at=collected_at,
        report=report,
    )


def test_retention_keeps_the_indicators_and_drops_them_with_an_expired_windows_report():
    now = datetime.now(UTC)
    current = MetricCollectionRepository.retained(stored(host_result(windows_at=now), now), now)
    text = current.model_dump_json(exclude_computed_fields=True)
    reopened = StoredMetricCollection.model_validate_json(text)
    indicators = reopened.report.telemetry.windows.restart_indicators
    assert [item.state for item in indicators.indicators] == ["observed", "not_observed", "not_observed"]
    assert RESTART_INDICATOR_INTERPRETATION in reopened.report.interpretation

    report = host_result(windows_at=now)
    old = now - timedelta(days=15)
    report.telemetry = report.telemetry.model_copy(
        update={"windows": report.telemetry.windows.model_copy(update={"checked_at": old})}
    )
    expired = MetricCollectionRepository.retained(stored(report, now), now)
    assert expired.report.telemetry.windows is None
    assert "restart_indicators" not in expired.model_dump_json()


def test_legacy_or_null_retained_records_reopen_and_corrupt_indicators_are_refused():
    now = datetime.now(UTC)
    legacy = json.loads(
        stored(host_result(windows_at=now, include=False), now).model_dump_json(exclude_computed_fields=True)
    )
    assert "restart_indicators" not in legacy["report"]["telemetry"]["windows"]
    legacy["report"]["interpretation"] = legacy["report"]["interpretation"][:3]
    reopened = StoredMetricCollection.model_validate_json(json.dumps(legacy))
    assert reopened.report.telemetry.windows.restart_indicators is None
    legacy["report"]["telemetry"]["windows"]["restart_indicators"] = None
    reopened = StoredMetricCollection.model_validate_json(json.dumps(legacy))
    assert reopened.report.telemetry.windows.restart_indicators is None

    def corrupt(change):
        record = json.loads(
            stored(host_result(windows_at=now), now).model_dump_json(exclude_computed_fields=True)
        )
        change(record["report"]["telemetry"]["windows"]["restart_indicators"])
        return json.dumps(record)

    for change in (
        lambda item: item.update(completeness="partial"),
        lambda item: item["indicators"].pop(),
        lambda item: item["indicators"][0].update(state="restart_required"),
        lambda item: item["indicators"][0].update(issues=[{"code": "source_unavailable"}]),
        lambda item: item.update(path=PRIVATE),
    ):
        with pytest.raises(ValueError):
            StoredMetricCollection.model_validate_json(corrupt(change))


def test_saved_collector_retains_indicators_behind_the_current_exact_grant(
    collector_portal, isolated_operation_storage
):
    async def run():
        agent = FixtureAgentHandler(restart_indicators=True)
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
            report = latest.json()["report"]
            windows = report["telemetry"]["windows"]
            assert states(windows["restart_indicators"]) == ["observed", "not_observed", "not_observed"]
            assert windows["cpu"]["utilization_percent"] == 36
            assert RESTART_INDICATOR_INTERPRETATION in report["interpretation"]
            await sign_out(client)
            # fixture-reader has no grant for the complete source.
            await sign_in(client, "fixture-reader")
            denied = await client.get(
                "/api/monitoring/metric-latest", params={"kind": "host", "source": COMPLETE_SOURCE}
            )
            assert denied.status_code == 403 and "restart_indicators" not in denied.text
        assert "sequential_native_presence_checks" in persisted_text(isolated_operation_storage)

    asyncio.run(run())


# Selected-hour captures ------------------------------------------------------------------------


def test_selected_hour_projects_indicators_and_legacy_captures_as_unreported(
    collector_portal, isolated_operation_storage
):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            with_indicators, _ = await save_capture(app, hour, kind="host", restart_indicators=True)
            legacy, _ = await save_capture(app, hour, kind="host")
            await sign_in(client, OWNER)
            response = await client.get(
                ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE)
            )
            assert response.status_code == 200, response.text
            captures = {capture["id"]: capture for capture in response.json()["snapshots"]}
            projected = captures[with_indicators.id]["windows"]["restart_indicators"]
            assert states(projected) == ["observed", "not_observed", "not_observed"]
            assert projected["coverage"] == "selected_indicators_only"
            assert captures[legacy.id]["windows"]["restart_indicators"] is None
            assert_private_read(response)
            assert not agent.contacts

    asyncio.run(run())


def test_selected_hour_indicators_require_a_current_grant(collector_portal, isolated_operation_storage):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            await save_capture(app, hour, kind="host", restart_indicators=True)
            await sign_in(client, "fixture-reader")
            response = await client.get(
                ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE)
            )
            assert response.status_code == 403 and "snapshots" not in response.json()
            assert "restart_indicators" not in response.text and not agent.contacts

    asyncio.run(run())


def test_sign_out_during_selected_hour_read_withholds_the_indicators(
    collector_portal, monkeypatch, isolated_operation_storage
):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            await save_capture(app, hour, kind="host", restart_indicators=True)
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
            settled = False
            try:
                async with asyncio.timeout(3):
                    await reached.wait()
                await sign_out(client)
                release.set()
                response = await asyncio.wait_for(task, 3)
                assert response.status_code == 401 and "restart_indicators" not in response.text
            finally:
                release.set()
                settled = await settle(task)
            # Reached only when the body passed, so an unsettled task never masks its failure.
            assert settled, "The held selected-hour read did not settle within its cleanup bound."

    asyncio.run(run())
