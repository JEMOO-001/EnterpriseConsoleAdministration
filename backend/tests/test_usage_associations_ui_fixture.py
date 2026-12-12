"""Opt-in synthetic mappings exercise the real association route and fixture lifespan."""

import asyncio
import importlib.util
import json

import pytest

from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.metrics.metric_storage import MetricCollectionStorage
from app.monitoring.storage import CollectionStorage
from tests import fixture_metric_history, fixture_usage_comparison, ui_fixture
from tests.fixture_database_metrics import COMPLETE
from tests.fixture_host_metrics import COMPLETE_SOURCE
from tests.fixture_usage_associations import DEFAULT_RESOURCE, USAGE_ASSOCIATIONS_FIXTURE_LABEL
from tests.fixture_usage_comparison import (
    COMPARISON_FIXTURE_LABEL,
    COMPARISON_REPORT_REF,
    COMPARISON_RESOURCE,
    COMPARISON_RESOURCE_REF,
    completed_hour_start,
)
from tests.inventory_fixture import SERVER
from tests.operations_support import browser, table
from tests.test_usage_comparison_ui_fixture import sign_in

ENDPOINT = "/api/monitoring/history/associations"
FLAG = "CONSOLE_FIXTURE_USAGE_ASSOCIATIONS"


def selections():
    return (
        {
            "source": SERVER["key"],
            "report_ref": opaque_reference("synthetic-existing-report", SERVER["key"], "report"),
            "resource_ref": opaque_reference(DEFAULT_RESOURCE, SERVER["key"], "resource"),
        },
        {
            "source": SERVER["key"],
            "report_ref": COMPARISON_REPORT_REF,
            "resource_ref": COMPARISON_RESOURCE_REF,
        },
    )


@pytest.fixture(autouse=True)
def isolated_association_flags_and_native_reads(monkeypatch):
    for flag in (
        FLAG,
        "CONSOLE_FIXTURE_METRIC_HISTORY",
        "CONSOLE_FIXTURE_USAGE_COMPARISON",
        "CONSOLE_FIXTURE_LOG_CONTEXT",
        "CONSOLE_FIXTURE_LOG_DEBUG",
        "CONSOLE_FIXTURE_SERVICE_PROBES",
    ):
        monkeypatch.delenv(flag, raising=False)
    start = completed_hour_start()
    monkeypatch.setattr(fixture_usage_comparison, "completed_hour_start", lambda now=None: start)
    monkeypatch.setattr(fixture_metric_history, "completed_capture_start", lambda now=None: start)

    async def forbidden(*_args, **_kwargs):
        raise AssertionError("Synthetic source associations must not sample host or database metrics.")

    monkeypatch.setattr(HostMetricRuntime, "read", forbidden)
    monkeypatch.setattr(DatabaseMetricRuntime, "read", forbidden)
    return start


def assert_private(response):
    assert response.headers["cache-control"] == "no-store"
    for private in (
        DEFAULT_RESOURCE,
        COMPARISON_RESOURCE,
        SERVER["public_url"],
        SERVER["admin_url"],
        "synthetic-server-fixture",
        "fixture-org",
        "hosting-site",
        "fixture-password",
        "source_fingerprint",
        "history_source_ref",
    ):
        assert private not in response.text


def test_enabled_fixture_lists_both_configured_resources_under_existing_exact_grants(
    monkeypatch, isolated_operation_storage
):
    monkeypatch.setenv(FLAG, "true")
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as reader:
            await sign_in(owner)
            await sign_in(reader, "fixture-reader")
            # The opt-in seeds only existing synthetic usage evidence, not metric captures.
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(0,)]
            before = table(
                isolated_operation_storage, "SELECT * FROM usage_history_buckets ORDER BY series_id, end_at"
            )
            assert before

            async def no_save(*_args, **_kwargs):
                raise AssertionError("Association reads must not save usage or metric evidence.")

            monkeypatch.setattr(CollectionStorage, "save", no_save)
            monkeypatch.setattr(MetricCollectionStorage, "save", no_save)
            for selected in selections():
                visible = await owner.get(ENDPOINT, params=selected)
                hidden = await reader.get(ENDPOINT, params=selected)
                assert visible.status_code == hidden.status_code == 200
                assert {key: visible.json()[key] for key in selected} == selected
                assert visible.json()["destinations"] == [
                    {"kind": "database", "source": COMPLETE},
                    {"kind": "host", "source": COMPLETE_SOURCE},
                ]
                assert hidden.json()["destinations"] == []
                assert (
                    visible.json()["dependency_status"]
                    == visible.json()["historical_association"]
                    == "not_established"
                )
                assert_private(visible)
                assert_private(hidden)
            scope = (await owner.get("/api/traces")).json()["scope"]
            assert USAGE_ASSOCIATIONS_FIXTURE_LABEL in scope and COMPARISON_FIXTURE_LABEL in scope
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(0,)]
            assert (
                table(
                    isolated_operation_storage,
                    "SELECT * FROM usage_history_buckets ORDER BY series_id, end_at",
                )
                == before
            )
            configured = app.state.usage_association_settings
            assert configured is not ui_fixture.settings
            assert [(grant.source, grant.username) for grant in configured.database_metric_read_grants] == [
                (COMPLETE, "fixture-owner")
            ]
            assert [(grant.source, grant.username) for grant in configured.host_metric_read_grants] == [
                (COMPLETE_SOURCE, "fixture-owner")
            ]
            assert not app.state.log_debug_fixture.enabled
            assert app.state.performance_probe_fixture.requests == ()

    asyncio.run(run())


@pytest.mark.parametrize("flag", [None, "false", "TRUE", "1", " true"])
def test_default_and_non_exact_flags_keep_native_witness_but_return_neutral_empty(
    monkeypatch, isolated_operation_storage, flag
):
    if flag is not None:
        monkeypatch.setenv(FLAG, flag)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            assert app.state.usage_association_settings.usage_resource_associations == []
            for selected in selections():
                response = await owner.get(ENDPOINT, params=selected)
                assert response.status_code == 200, response.text
                assert response.json()["destinations"] == []
                assert response.json()["basis"] == "current_backend_configuration"
                assert_private(response)
            scope = (await owner.get("/api/traces")).json()["scope"]
            assert USAGE_ASSOCIATIONS_FIXTURE_LABEL not in scope and COMPARISON_FIXTURE_LABEL not in scope
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(0,)]
            assert table(isolated_operation_storage, "SELECT count(*) FROM usage_history_series") == [(0,)]

    asyncio.run(run())


@pytest.mark.parametrize("enabled", [False, True])
def test_module_and_runtime_ignore_inherited_relation_configuration(monkeypatch, enabled):
    inherited = [
        {
            "server_source": "inherited-server",
            "resource_uri": "services/Inherited.MapServer",
            "metrics": [{"kind": "database", "source": "inherited-db"}],
        }
    ]
    monkeypatch.setenv("CONSOLE_USAGE_RESOURCE_ASSOCIATIONS", json.dumps(inherited))
    if enabled:
        monkeypatch.setenv(FLAG, "true")
    # Load a fresh module namespace, leaving the shared fixture module and app untouched.
    spec = importlib.util.spec_from_file_location("tests._association_isolation", ui_fixture.__file__)
    assert spec is not None and spec.loader is not None
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    assert fresh.settings.usage_resource_associations == []

    async def run():
        app = fresh.app
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            entries = app.state.usage_association_settings.usage_resource_associations
            assert len(entries) == (2 if enabled else 0)
            assert {entry.resource_uri for entry in entries} == (
                {DEFAULT_RESOURCE, COMPARISON_RESOURCE} if enabled else set()
            )
            response = await owner.get(ENDPOINT, params=selections()[0])
            assert response.status_code == 200, response.text
            assert len(response.json()["destinations"]) == (2 if enabled else 0)
            assert "inherited" not in response.text

    asyncio.run(run())


def test_metric_capture_seed_remains_independent_and_association_reads_preserve_it(
    monkeypatch, isolated_operation_storage, isolated_association_flags_and_native_reads
):
    monkeypatch.setenv(FLAG, "true")
    monkeypatch.setenv("CONSOLE_FIXTURE_METRIC_HISTORY", "true")
    app = ui_fixture.app
    start = isolated_association_flags_and_native_reads

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            before = table(isolated_operation_storage, "SELECT * FROM metric_collections ORDER BY id")
            assert len(before) == 4
            for selected in selections():
                response = await owner.get(ENDPOINT, params=selected)
                assert response.status_code == 200 and len(response.json()["destinations"]) == 2
            for kind, source in (("database", COMPLETE), ("host", COMPLETE_SOURCE)):
                response = await owner.get(
                    "/api/monitoring/metric-history",
                    params={"kind": kind, "source": source, "hour_start": start.isoformat()},
                )
                assert response.status_code == 200 and len(response.json()["snapshots"]) == 2
            assert table(isolated_operation_storage, "SELECT * FROM metric_collections ORDER BY id") == before

    asyncio.run(run())
