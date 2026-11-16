"""IIS application pools through the actual Console routes, retention, collector and selected-hour reads.

Agent HTTP and native drivers are synthetic; no PDH, IIS, WAS, host, Portal or SQL Server is contacted.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import update

from app.agent import CounterFault, IisPoolReader, IisPoolSource, PoolBatch, PoolCounters
from app.agent.models import AgentTelemetry, CpuMeasurement, IssueCode, MemoryMeasurement, issues
from app.monitoring.hosts.host_clock_models import NO_VALIDATED_RESPONSE
from app.monitoring.hosts.host_models import (
    IIS_POOL_INTERPRETATION,
    NETWORK_INTERPRETATION,
    POOL_SAMPLE_SKEW_SECONDS,
    RESTART_INDICATOR_INTERPRETATION,
    HostMetricResult,
    with_iis_pool_note,
    with_restart_note,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_history_models import MetricCaptureHistory, MetricCaptureSnapshot
from app.monitoring.metrics.metric_history_storage import MetricCaptureHistoryStorage
from app.monitoring.metrics.metric_storage import (
    OMITTED_NOTE,
    MetricCollectionRepository,
    MetricCollectionStorage,
)
from app.operations.records import Actor
from app.storage.schema import metric_collections
from tests.fixture_host_metrics import (
    COMPLETE_SOURCE,
    POOL_LABELS,
    POOL_PRIVATE,
    FixtureAgentHandler,
    fixture_telemetry,
)
from tests.operations_support import PORTAL, ManualClock, browser, persisted_text, sign_in, sign_out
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
from tests.test_host_restart_indicators import collector_portal as collector_portal
from tests.test_host_restart_indicators import settle
from tests.test_metric_history_api import ENDPOINT, assert_private_read, completed_hour, parameters
from tests.test_monitoring_metric_collector import OWNER, collect, configuration, fingerprint, metric_console

LABELS = ("Portal gateway", "Server gateway", "Hosting gateway")
NAMES = ("PrivatePoolAlpha", "PrivatePoolBeta", "PrivatePoolGamma")


class ScriptedPools:
    supported = True

    def __init__(self, entries):
        self.entries = entries

    def sample(self, pools):
        return PoolBatch(tuple(self.entries))


def pools_report(*entries, at=None):
    """Actual reader output; each entry is a PoolCounters value or fault pair."""
    entries = entries or (PoolCounters(3, 0),)
    sources = tuple(
        IisPoolSource(f"resource-0a{index:06x}", LABELS[index], NAMES[index]) for index in range(len(entries))
    )
    clock = at or datetime.now(UTC)
    return IisPoolReader(sources, ScriptedPools(entries), clock=lambda: clock).read().model_dump(mode="json")


def pool_payload(*entries, windows=True, iis=True):
    body = payload()
    body["iis_pools"] = pools_report(*entries, at=datetime.fromisoformat(body["checked_at"]))
    if not windows:
        body["windows"] = None
    if not iis:
        body["iis"] = None
    return body


async def read_metrics(body, **console):
    async with host_console(agent=SyntheticAgent(body), **console) as (app, runtime, agent, accesses):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            return response, agent


def outcomes(report):
    def side(item, field):
        return item[field] if item["completeness"] == "complete" else item["issues"][0]["code"]

    return [(side(pool["state"], "state"), side(pool["recycles"], "recycles")) for pool in report["pools"]]


def assert_private(text):
    assert not [name for name in (*NAMES, *POOL_PRIVATE, "APP_POOL_WAS", "#1)") if name in text]


# Live agent -> Console route -------------------------------------------------------------------


def test_complete_pools_cross_the_route_with_labels_and_an_observed_zero(portal):
    response, agent = asyncio.run(read_metrics(pool_payload(PoolCounters(3, 0), PoolCounters(5, 2**32 - 1))))
    body = response.json()
    assert response.status_code == 200 and body["availability"] == "available" and body["complete"]
    report = body["telemetry"]["iis_pools"]
    assert outcomes(report) == [("running", 0), ("disabled", 2**32 - 1)]
    assert [pool["label"] for pool in report["pools"]] == list(LABELS[:2])
    assert report["pools"][0]["selection_semantics"] == "configured_named_counters_with_duplicate_probe"
    notes = body["interpretation"]
    assert notes.count(IIS_POOL_INTERPRETATION) == 1 and notes[-2:] == [
        IIS_POOL_INTERPRETATION,
        NETWORK_INTERPRETATION,
    ]
    assert body["clock"]["native_sample"] == "accepted" and len(agent.contacts) == 1
    assert_private(response.text)


def test_unknown_pool_facts_make_the_result_partial_without_discarding_other_evidence(portal):
    body = pool_payload(
        PoolCounters(CounterFault.AMBIGUOUS, CounterFault.AMBIGUOUS),
        PoolCounters(9, CounterFault.AMBIGUITY_UNVERIFIED),
        PoolCounters(CounterFault.NOT_REPORTED, 3),
    )
    response, _ = asyncio.run(read_metrics(body))
    result = response.json()
    assert result["availability"] == "partial" and not result["complete"] and result["failure"] is None
    assert outcomes(result["telemetry"]["iis_pools"]) == [
        ("iis_pool_instance_ambiguous", "iis_pool_instance_ambiguous"),
        ("iis_pool_state_unrecognized", "iis_pool_ambiguity_unverified"),
        ("iis_pool_not_reported", 3),
    ]
    windows = result["telemetry"]["windows"]
    assert windows["cpu"]["utilization_percent"] == 12.5 and windows["memory"]["used_bytes"] == 750
    assert result["telemetry"]["iis"]["files"][0]["completeness"] == "complete"


def test_pool_only_evidence_is_usable_under_the_existing_partial_rule(portal):
    response, _ = asyncio.run(read_metrics(pool_payload(windows=False, iis=False)))
    result = response.json()
    assert result["availability"] == "partial" and not result["complete"] and result["failure"] is None
    assert result["telemetry"]["windows"] is None and result["telemetry"]["iis"] is None
    assert outcomes(result["telemetry"]["iis_pools"]) == [("running", 0)]
    assert IIS_POOL_INTERPRETATION in result["interpretation"]
    # Every configured source unavailable stays unavailable.
    fault = CounterFault.UNAVAILABLE
    response, _ = asyncio.run(
        read_metrics(pool_payload(PoolCounters(fault, fault), windows=False, iis=False))
    )
    assert response.json()["availability"] == "unavailable"


def test_all_other_sources_unavailable_with_a_known_pool_is_partial(portal):
    body = pool_payload()
    body["iis"] = None
    unavailable = issues(IssueCode.SOURCE_UNAVAILABLE)
    body["windows"]["cpu"] = CpuMeasurement(completeness="unavailable", issues=unavailable).model_dump(
        mode="json"
    )
    body["windows"]["memory"] = MemoryMeasurement(completeness="unavailable", issues=unavailable).model_dump(
        mode="json"
    )
    response, _ = asyncio.run(read_metrics(body))
    assert response.json()["availability"] == "partial"


@pytest.mark.parametrize("explicit_null", [False, True])
def test_absent_or_null_pools_are_unreported_and_add_no_note(portal, explicit_null):
    body = payload()
    assert "iis_pools" not in body
    if explicit_null:
        body["iis_pools"] = None
    response, _ = asyncio.run(read_metrics(body))
    result = response.json()
    assert result["availability"] == "available" and result["complete"]
    assert "iis_pools" not in result["telemetry"]
    assert IIS_POOL_INTERPRETATION not in result["interpretation"]


def mutate(name):
    body = pool_payload(PoolCounters(3, 0), PoolCounters(5, 1))
    report = body["iis_pools"]
    first, second = report["pools"]
    if name == "empty":
        report["pools"] = []
    elif name == "nine":
        report["pools"] = [dict(first, resource_id=f"resource-0b{i:06x}", label=f"L{i}") for i in range(9)]
    elif name == "duplicate_alias":
        second["resource_id"] = first["resource_id"]
    elif name == "duplicate_label":
        second["label"] = first["label"]
    elif name == "alias_collides_with_iis_file":
        first["resource_id"] = body["iis"]["files"][0]["resource_id"]
    elif name == "completeness_lie":
        first["completeness"] = "partial"
    elif name == "measurement_issue":
        first["issues"] = [{"code": "source_unavailable"}]
    elif name == "stopped_state":
        first["state"]["state"] = "stopped"
    elif name == "boolean_recycles":
        first["recycles"]["recycles"] = True
    elif name == "float_recycles":
        first["recycles"]["recycles"] = 1.0
    elif name == "string_recycles":
        first["recycles"]["recycles"] = "1"
    elif name == "negative_recycles":
        first["recycles"]["recycles"] = -1
    elif name == "wide_recycles":
        first["recycles"]["recycles"] = 2**32
    elif name == "known_with_issue":
        first["state"]["issues"] = [{"code": "source_unavailable"}]
    elif name == "unknown_without_reason":
        first["state"].update(completeness="unavailable", state="unknown", issues=[])
        first["completeness"] = "partial"
    elif name == "foreign_reason":
        first["state"].update(
            completeness="unavailable", state="unknown", issues=[{"code": "invalid_handle_sample"}]
        )
        first["completeness"] = "partial"
    elif name == "recycle_state_reason":
        first["recycles"] = {
            "completeness": "unavailable",
            "issues": [{"code": "iis_pool_state_unrecognized"}],
        }
        first["completeness"] = "partial"
    elif name == "one_sided_ambiguity":
        first["state"].update(
            completeness="unavailable", state="unknown", issues=[{"code": "iis_pool_instance_ambiguous"}]
        )
        first["completeness"] = "partial"
    elif name == "issue_message":
        first["state"].update(
            completeness="unavailable",
            state="unknown",
            issues=[{"code": "source_unavailable", "message": PRIVATE}],
        )
        first["completeness"] = "partial"
    elif name == "unknown_code":
        first["state"].update(completeness="unavailable", state="unknown", issues=[{"code": PRIVATE}])
        first["completeness"] = "partial"
    elif name == "pool_name":
        first["pool"] = PRIVATE
    elif name == "counter_path":
        first["state"]["path"] = PRIVATE
    elif name == "label_control":
        first["label"] = "Gate\nway"
    elif name == "label_too_long":
        first["label"] = "x" * 65
    elif name == "scope":
        report["scope"] = "whole_host"
    elif name == "association":
        first["selection_semantics"] = "configured_name_single_instance_checked"
    elif name == "count_semantics":
        first["count_semantics"] = "rate"
    elif name == "skewed_ahead":
        report["checked_at"] = (
            datetime.fromisoformat(report["checked_at"]) + timedelta(seconds=31)
        ).isoformat()
    elif name == "skewed_behind":
        report["checked_at"] = (
            datetime.fromisoformat(report["checked_at"]) - timedelta(seconds=31)
        ).isoformat()
    elif name == "pools_object":
        report["pools"] = {"0": first}
    elif name == "list":
        body["iis_pools"] = [report]
    elif name == "text":
        body["iis_pools"] = "running"
    return body


MUTATIONS = [
    "empty",
    "nine",
    "duplicate_alias",
    "duplicate_label",
    "alias_collides_with_iis_file",
    "completeness_lie",
    "measurement_issue",
    "stopped_state",
    "boolean_recycles",
    "float_recycles",
    "string_recycles",
    "negative_recycles",
    "wide_recycles",
    "known_with_issue",
    "unknown_without_reason",
    "foreign_reason",
    "recycle_state_reason",
    "one_sided_ambiguity",
    "issue_message",
    "unknown_code",
    "pool_name",
    "counter_path",
    "label_control",
    "label_too_long",
    "scope",
    "association",
    "count_semantics",
    "skewed_ahead",
    "skewed_behind",
    "pools_object",
    "list",
    "text",
]


@pytest.mark.parametrize("name", MUTATIONS)
def test_malformed_contradictory_or_disclosing_pools_are_rejected_privately(portal, name, caplog):
    response, agent = asyncio.run(read_metrics(mutate(name)))
    body = response.json()
    assert body["failure"] == "INVALID_RESPONSE" and body["telemetry"] is None and not body["complete"]
    assert PRIVATE not in response.text + caplog.text and agent.streams[0].closed
    assert IIS_POOL_INTERPRETATION not in body["interpretation"] and len(response.content) < 2048


def test_stale_pool_reports_fail_freshness_and_withhold_native_evidence(portal):
    body = pool_payload()
    old = (datetime.now(UTC) - timedelta(seconds=200)).isoformat()
    body["checked_at"] = body["windows"]["checked_at"] = body["iis"]["checked_at"] = old
    body["iis_pools"]["checked_at"] = old
    response, _ = asyncio.run(read_metrics(body))
    result = response.json()
    assert result["failure"] == "INVALID_RESPONSE" and result["telemetry"] is None
    assert result["sampled_at"] is None and "iis_pools" not in response.text


def test_oversized_agent_body_is_refused_before_pool_evidence_is_parsed(portal):
    text = json.dumps(pool_payload())
    padded = (text[:-1] + " " * (1024 * 1024) + "}").encode()
    response, agent = asyncio.run(read_metrics(padded))
    result = response.json()
    assert result["failure"] == "RESPONSE_TOO_LARGE" and result["telemetry"] is None
    assert agent.streams[0].closed and "iis_pools" not in response.text


def test_ungranted_actor_is_denied_before_pool_agent_contact(portal):
    response, agent = asyncio.run(read_metrics(pool_payload(), grants=[grant("bob")]))
    assert response.status_code == 403 and response.json()["code"] == "HOST_READ_DENIED"
    assert not agent.contacts and "iis_pools" not in response.text


def test_session_ending_during_pool_read_withholds_the_pools(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(pool_payload()).encode()], arrived=arrived, release=release)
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
                assert response.status_code == 401 and "iis_pools" not in response.text
                assert stream.closed
            finally:
                release.set()
                settled = await settle(pending)
            assert settled, "The held host read did not settle within its cleanup bound."

    asyncio.run(run())


def test_grant_revoked_during_pool_read_withholds_the_pools(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(pool_payload()).encode()], arrived=arrived, release=release)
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
                # The final grant check runs after the body; a revoked grant outranks late evidence.
                runtime._grants = frozenset()
                release.set()
                response = await asyncio.wait_for(pending, 3)
                assert response.status_code == 403 and "iis_pools" not in response.text
            finally:
                release.set()
                settled = await settle(pending)
            assert settled, "The held host read did not settle within its cleanup bound."

    asyncio.run(run())


def test_actual_synthetic_readers_produce_pools_the_console_accepts():
    complete = HostMetricRuntime._parse(
        fixture_telemetry(iis_pools=True).model_dump_json().encode()
    ).iis_pools
    assert [(pool.state.state, pool.recycles.recycles) for pool in complete.pools] == [
        ("running", 0),
        ("disabled", 12),
    ]
    partial = HostMetricRuntime._parse(
        fixture_telemetry(partial=True, iis_pools=True).model_dump_json().encode()
    ).iis_pools
    assert [pool.completeness for pool in partial.pools] == ["unavailable", "partial"]
    assert "iis_pools" not in fixture_telemetry().model_dump_json()


def test_pool_note_insertion_is_single_and_keeps_the_network_note_last():
    default = HostMetricResult.model_fields["interpretation"].default
    assert IIS_POOL_INTERPRETATION not in default
    both = with_iis_pool_note(with_restart_note(default))
    assert both[-3:] == (RESTART_INDICATOR_INTERPRETATION, IIS_POOL_INTERPRETATION, NETWORK_INTERPRETATION)
    assert with_iis_pool_note(both) == both and len(both) == len(default) + 2
    assert with_iis_pool_note(default[:3])[-1] == IIS_POOL_INTERPRETATION
    assert POOL_SAMPLE_SKEW_SECONDS == HostMetricRuntime.MAX_CLOCK_SKEW_SECONDS


# Carrier timing and retention ------------------------------------------------------------------


def host_result(
    *,
    at,
    pools_at=None,
    include=True,
    entries=(PoolCounters(3, 0),),  # noqa: B008  # frozen dataclass in an immutable tuple default
):
    body = payload()
    body["checked_at"] = body["windows"]["checked_at"] = body["iis"]["checked_at"] = at.isoformat()
    if include:
        body["iis_pools"] = pools_report(*entries, at=pools_at or at)
    result = HostMetricResult(
        source_ref=KEY,
        checked_at=at,
        sampled_at=at,
        availability="available",
        complete=True,
        message="Synthetic retained host evidence.",
        # The strict wire parser only; retention cases are not limited by live freshness.
        telemetry=HostMetricRuntime._parse(json.dumps(body).encode()),
    )
    if include:
        result.interpretation = with_iis_pool_note(result.interpretation)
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


def test_pool_reports_must_belong_to_the_accepted_native_sample():
    now = datetime.now(UTC)
    assert host_result(at=now, pools_at=now - timedelta(seconds=POOL_SAMPLE_SKEW_SECONDS)).telemetry.iis_pools
    with pytest.raises(ValidationError):
        host_result(at=now, pools_at=now + timedelta(seconds=POOL_SAMPLE_SKEW_SECONDS + 1))
    result = host_result(at=now)
    data = json.loads(result.model_dump_json(exclude_computed_fields=True))
    data["sampled_at"] = (now - timedelta(seconds=1)).isoformat()
    with pytest.raises(ValidationError):
        HostMetricResult.model_validate_json(json.dumps(data))


def test_retention_keeps_pools_with_captured_labels_and_omits_only_expired_pool_reports():
    now = datetime.now(UTC)
    current = MetricCollectionRepository.retained(stored(host_result(at=now), now), now)
    reopened = StoredMetricCollection.model_validate_json(
        current.model_dump_json(exclude_computed_fields=True)
    )
    [pool] = reopened.report.telemetry.iis_pools.pools
    assert pool.label == LABELS[0] and pool.recycles.recycles == 0
    assert IIS_POOL_INTERPRETATION in reopened.report.interpretation

    cutoff = now - timedelta(days=MetricCollectionRepository.DAYS)
    report = host_result(at=cutoff + timedelta(seconds=10), pools_at=cutoff - timedelta(seconds=15))
    retained = MetricCollectionRepository.retained(stored(report, now), now)
    assert retained.report.telemetry.iis_pools is None and retained.report.telemetry.windows is not None
    assert OMITTED_NOTE in retained.limitations and retained.report.availability == "partial"
    # The pool report time counts toward the row's oldest native evidence (no IIS records here).
    without_files = report.model_copy(update={"telemetry": report.telemetry.model_copy(update={"iis": None})})
    assert MetricCollectionRepository.oldest(without_files) == cutoff - timedelta(seconds=15)


def test_legacy_retained_rows_reopen_as_unreported_and_corrupt_pools_are_refused():
    now = datetime.now(UTC)
    legacy = json.loads(
        stored(host_result(at=now, include=False), now).model_dump_json(exclude_computed_fields=True)
    )
    assert "iis_pools" not in legacy["report"]["telemetry"]
    legacy["report"]["interpretation"] = legacy["report"]["interpretation"][:3]
    assert StoredMetricCollection.model_validate_json(json.dumps(legacy)).report.telemetry.iis_pools is None

    def corrupt(change):
        record = json.loads(stored(host_result(at=now), now).model_dump_json(exclude_computed_fields=True))
        change(record["report"])
        return json.dumps(record)

    for change in (
        lambda report: report["telemetry"]["iis_pools"]["pools"][0].update(completeness="partial"),
        lambda report: report["telemetry"]["iis_pools"]["pools"][0]["state"].update(state="stopped"),
        lambda report: report["telemetry"]["iis_pools"]["pools"][0].update(pool=PRIVATE),
        lambda report: report["telemetry"]["iis_pools"].update(pools=[]),
        lambda report: report["telemetry"]["iis_pools"].update(
            checked_at=(now + timedelta(seconds=POOL_SAMPLE_SKEW_SECONDS + 1)).isoformat()
        ),
        lambda report: report.update(sampled_at=(now - timedelta(seconds=1)).isoformat()),
    ):
        with pytest.raises(ValueError):
            StoredMetricCollection.model_validate_json(corrupt(change))


def test_saved_collector_retains_pools_behind_the_current_exact_grant(
    collector_portal, isolated_operation_storage
):
    async def run():
        agent = FixtureAgentHandler(iis_pools=True)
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
            pools = report["telemetry"]["iis_pools"]
            assert outcomes(pools) == [("running", 0), ("disabled", 12)]
            assert [pool["label"] for pool in pools["pools"]] == list(POOL_LABELS)
            assert IIS_POOL_INTERPRETATION in report["interpretation"]
            assert_private(latest.text)
            await sign_out(client)
            await sign_in(client, "fixture-reader")
            denied = await client.get(
                "/api/monitoring/metric-latest", params={"kind": "host", "source": COMPLETE_SOURCE}
            )
            assert denied.status_code == 403 and "iis_pools" not in denied.text
        assert "configured_named_counters_with_duplicate_probe" in persisted_text(isolated_operation_storage)
        assert_private(persisted_text(isolated_operation_storage))

    asyncio.run(run())


# Selected-hour captures ------------------------------------------------------------------------


class WithoutPools:
    """The response headers and body with only the projected pool subtrees removed."""

    def __init__(self, response):
        body = response.json()
        for snapshot in body["snapshots"]:
            snapshot.pop("iis_pools", None)
        self.headers, self.text = response.headers, json.dumps(body)


async def save_pool_capture(app, hour, *, pools=True, windows=True):
    operations = app.state.operations
    sampled_at, checked_at = hour + timedelta(minutes=8), hour + timedelta(minutes=9)
    telemetry = fixture_telemetry(iis_pools=pools)
    iis = telemetry.iis.model_copy(
        update={
            "checked_at": sampled_at,
            "files": tuple(
                file.model_copy(
                    update={
                        "records": tuple(
                            record.model_copy(update={"timestamp": sampled_at - timedelta(minutes=5)})
                            for record in file.records
                        )
                    }
                )
                for file in telemetry.iis.files
            ),
        }
    )
    telemetry = telemetry.model_copy(
        update={
            "checked_at": sampled_at,
            "windows": telemetry.windows.model_copy(update={"checked_at": sampled_at}) if windows else None,
            "iis": iis,
            "iis_pools": telemetry.iis_pools.model_copy(update={"checked_at": sampled_at}) if pools else None,
        }
    )
    report = HostMetricResult(
        source_ref=COMPLETE_SOURCE,
        checked_at=checked_at,
        sampled_at=sampled_at,
        complete=windows,
        availability="available" if windows else "partial",
        message=PRIVATE,
        telemetry=telemetry,
    )
    identity = fingerprint(operations, "host", report.source_ref)
    return await MetricCollectionStorage(
        operations.database, clock=ManualClock(hour + timedelta(minutes=10))
    ).save(Actor.of(PORTAL, OWNER), report, source_fingerprint=identity, confirm=lambda: None)


def test_selected_hour_projects_pools_including_pool_only_and_legacy_captures(
    collector_portal, isolated_operation_storage
):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            with_pools = await save_pool_capture(app, hour)
            pool_only = await save_pool_capture(app, hour, windows=False)
            legacy = await save_pool_capture(app, hour, pools=False)
            await sign_in(client, OWNER)
            response = await client.get(
                ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE)
            )
            assert response.status_code == 200, response.text
            captures = {capture["id"]: capture for capture in response.json()["snapshots"]}
            projected = captures[with_pools.id]["iis_pools"]
            assert outcomes(projected) == [("running", 0), ("disabled", 12)]
            assert [pool["label"] for pool in projected["pools"]] == list(POOL_LABELS)
            assert captures[pool_only.id]["windows"] is None and captures[pool_only.id]["iis_pools"]["pools"]
            # Pre-feature and pool-free captures keep their earlier shape: absent means unreported.
            assert "iis_pools" not in captures[legacy.id]
            # The unchanged history privacy check holds for everything outside the projected pool
            # subtree, whose key and fixed codes deliberately name IIS; no IIS file evidence leaks.
            assert_private_read(WithoutPools(response))
            for snapshot in response.json()["snapshots"]:
                subtree = json.dumps(snapshot.get("iis_pools"))
                assert not [
                    item for item in ("resource-f2000001", "records", "files", PRIVATE) if item in subtree
                ]
            assert_private(response.text)
            assert not agent.contacts

    asyncio.run(run())


def test_selected_hour_pools_require_a_current_grant(collector_portal, isolated_operation_storage):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            await save_pool_capture(app, hour)
            await sign_in(client, "fixture-reader")
            response = await client.get(
                ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE)
            )
            assert response.status_code == 403 and "snapshots" not in response.json()
            assert "iis_pools" not in response.text and not agent.contacts

    asyncio.run(run())


def test_sign_out_during_selected_hour_read_withholds_the_pools(
    collector_portal, monkeypatch, isolated_operation_storage
):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            await save_pool_capture(app, hour)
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
                assert response.status_code == 401 and "iis_pools" not in response.text
            finally:
                release.set()
                settled = await settle(task)
            assert settled, "The held selected-hour read did not settle within its cleanup bound."

    asyncio.run(run())


def capture(**update):
    hour = datetime(2026, 10, 15, 9, tzinfo=UTC)
    pools = pools_report(at=hour + timedelta(minutes=8))
    data = {
        "id": "a" * 32,
        "collected_at": hour + timedelta(minutes=10),
        "checked_at": hour + timedelta(minutes=9),
        "sampled_at": hour + timedelta(minutes=8),
        "availability": "partial",
        "source_complete": False,
        "iis_pools": pools,
    }
    data.update(update)
    return data


def test_capture_pools_are_host_only_and_belong_to_an_accepted_sample():
    hour = datetime(2026, 10, 15, 9, tzinfo=UTC)
    assert MetricCaptureSnapshot.model_validate(capture()).iis_pools.pools[0].label == LABELS[0]
    invalid = [
        capture(database_engine="postgresql"),
        capture(database_scope="connected_database"),
        capture(sampled_at=None),
        capture(sampled_at=hour + timedelta(minutes=8, seconds=31)),
        capture(
            sampled_at=None,
            availability="unavailable",
            clock=NO_VALIDATED_RESPONSE.model_dump(mode="json"),
        ),
    ]
    for data in invalid:
        with pytest.raises(ValidationError):
            MetricCaptureSnapshot.model_validate(data)
    history = {
        "kind": "database",
        "source": "fixture-database",
        "hour_start": hour,
        "hour_end": hour + timedelta(hours=1),
        "checked_at": hour + timedelta(hours=2),
        # No database metadata and no clock: the outer kind still refuses pool evidence.
        "snapshots": [capture()],
    }
    with pytest.raises(ValidationError):
        MetricCaptureHistory.model_validate(history)
    history["kind"] = "host"
    assert MetricCaptureHistory.model_validate(history).snapshots[0].iis_pools is not None
    without = MetricCaptureSnapshot.model_validate(capture(iis_pools=None))
    assert "iis_pools" not in without.model_dump(mode="json")


# Shared alias namespace on stored and projected evidence ---------------------------------------

POOL_ALIAS = "resource-0a000000"  # pools_report's first alias.
UNAVAILABLE = [{"code": "source_unavailable"}]


def projected_windows(*, network=None, latency=None):
    hour = datetime(2026, 10, 15, 9, tzinfo=UTC)
    return {
        "checked_at": hour + timedelta(minutes=8),
        "cpu": {"completeness": "unavailable", "issues": UNAVAILABLE},
        "memory": {"completeness": "unavailable", "issues": UNAVAILABLE},
        "network": [{"completeness": "unavailable", "resource_id": network, "issues": UNAVAILABLE}]
        if network
        else [],
        "disk_latency": [{"completeness": "unavailable", "resource_id": latency, "issues": UNAVAILABLE}]
        if latency
        else [],
    }


def test_projected_pool_aliases_stay_disjoint_from_represented_windows_aliases():
    # Distinct aliases beside projected Windows evidence are ordinary; zero recycles stay zero.
    fine = MetricCaptureSnapshot.model_validate(
        capture(windows=projected_windows(network="resource-0c000001", latency="resource-0c000002"))
    )
    assert fine.iis_pools.pools[0].recycles.recycles == 0
    for windows in (projected_windows(network=POOL_ALIAS), projected_windows(latency=POOL_ALIAS)):
        # Refused with a null clock too: the projection itself cannot represent the collision.
        with pytest.raises(ValidationError):
            MetricCaptureSnapshot.model_validate(capture(windows=windows, clock=None))


def test_agent_telemetry_refuses_pool_aliases_shared_with_any_reported_carrier():
    now = datetime.now(UTC)
    body = json.loads(fixture_telemetry(network=True, disk_latency=True).model_dump_json())
    body["iis_pools"] = pools_report(at=now)
    body["checked_at"] = body["windows"]["checked_at"] = body["iis"]["checked_at"] = now.isoformat()
    windows = body["windows"]
    carriers = {
        "disk": windows["disks"][0]["resource_id"],
        "network": windows["network"][0]["resource_id"],
        "disk_latency": windows["disk_latency"][0]["resource_id"],
        "iis_file": body["iis"]["files"][0]["resource_id"],
    }
    assert HostMetricRuntime._parse(json.dumps(body).encode()).iis_pools is not None
    for alias in carriers.values():
        tampered = json.loads(json.dumps(body))
        tampered["iis_pools"]["pools"][0]["resource_id"] = alias
        with pytest.raises(ValidationError):
            AgentTelemetry.model_validate_json(_without_messages(tampered))
    # Without pools the earlier Windows/IIS rules alone decide; nothing new is required.
    body.pop("iis_pools")
    assert HostMetricRuntime._parse(json.dumps(body).encode()).iis_pools is None


def _without_messages(body):
    # The wire carries computed issue messages; the strict model input does not.
    def strip(value):
        if isinstance(value, dict):
            return {key: strip(item) for key, item in value.items() if key != "message"}
        if isinstance(value, list):
            return [strip(item) for item in value]
        return value

    return json.dumps(strip(body))


@pytest.mark.parametrize("carrier", ["disk", "iis_file"])
def test_persisted_pool_alias_collisions_are_refused_before_any_projection(
    collector_portal, isolated_operation_storage, carrier
):
    async def run():
        async with (
            metric_console(configuration(), collector_portal) as (app, connector, agent),
            browser(app) as client,
        ):
            hour = completed_hour()
            saved = await save_pool_capture(app, hour)
            record = json.loads(saved.model_dump_json(exclude_computed_fields=True))
            telemetry = record["report"]["telemetry"]
            collided = (
                telemetry["windows"]["disks"][0]["resource_id"]
                if carrier == "disk"
                else telemetry["iis"]["files"][0]["resource_id"]
            )
            telemetry["iis_pools"]["pools"][0]["resource_id"] = collided
            tampered = json.dumps(record)
            # The shared model boundary refuses the stored row itself.
            with pytest.raises(ValidationError):
                StoredMetricCollection.model_validate_json(tampered)
            database = app.state.operations.database
            async with database.transaction() as session:
                await session.execute(update(metric_collections).values(report=tampered))
            # Saved latest cannot reopen it.
            with pytest.raises(ValidationError):
                await MetricCollectionStorage(
                    database, clock=ManualClock(hour + timedelta(minutes=10))
                ).latest(
                    Actor.of(PORTAL, OWNER),
                    "host",
                    COMPLETE_SOURCE,
                    source_fingerprint=fingerprint(app.state.operations, "host", COMPLETE_SOURCE),
                    confirm=lambda: None,
                )
            # Selected-hour projection, which drops disks and files, never sees the pools.
            await sign_in(client, OWNER)
            response = await client.get(
                ENDPOINT, params=parameters(hour, kind="host", source=COMPLETE_SOURCE)
            )
            assert response.status_code == 503 and response.json()["code"] == "METRIC_HISTORY_INVALID"
            assert "iis_pools" not in response.text and collided not in response.text
            assert not [label for label in POOL_LABELS if label in response.text] and not agent.contacts

    asyncio.run(run())
