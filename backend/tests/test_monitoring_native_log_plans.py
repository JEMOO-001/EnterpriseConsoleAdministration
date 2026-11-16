"""Fixed native selections, dual grants and bounded private Console history."""

import asyncio
import hashlib
import ssl
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.clock import Clock
from app.core.config import Settings
from app.monitoring.collector import MonitoringCollector
from app.monitoring.hosts.host_models import ConfiguredHostSource
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.logs.log_center import LogCenterRuntime
from app.monitoring.logs.log_source_identity import iis_source_selector
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.operations.trace_store import TraceRepository
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from tests.fixture_host_metrics import COMPLETE_SOURCE, fixture_host_configuration
from tests.operations_support import PORTAL
from tests.test_monitoring_collector import collector_settings
from tests.test_monitoring_console_logs import ACTOR, NOW, query, reader, row, save, storage


def configuration(**changes):
    sources, grants = fixture_host_configuration(PORTAL)
    return Settings(
        _env_file=None,
        portal_url=PORTAL,
        **{
            "collector_username": "fixture-owner",
            "collector_token": SecretStr("synthetic-native-log-collector-credential"),
            "collector_token_expires_at": datetime.now(UTC) + timedelta(hours=1),
            "host_metric_sources": sources,
            "host_metric_read_grants": grants,
            "monitoring_collection_plans": [{"kind": "logs", "source": "Console"}],
            **changes,
        },
    )


def selector():
    sources, _ = fixture_host_configuration(PORTAL)
    return iis_source_selector(sources[0].key, sources[0].connection.base_url)


def test_selector_preserves_existing_hash_and_canonical_origin_without_read_key():
    exact = hashlib.sha256(
        b"iis-log-source-v1\0fixture-host-complete\0https://complete-agent.fixture.test"
    ).hexdigest()[:40]
    assert selector() == "IIS:" + exact
    assert iis_source_selector(COMPLETE_SOURCE, "https://COMPLETE-agent.fixture.test/") == selector()
    assert iis_source_selector(COMPLETE_SOURCE, "https://replacement.fixture.test") != selector()
    assert (
        iis_source_selector(COMPLETE_SOURCE, None)
        == "IIS:"
        + hashlib.sha256(b"iis-log-source-v1\0fixture-host-complete\0not-configured").hexdigest()[:40]
    )
    first = configuration().host_metric_sources[0]
    replacement = first.model_copy(
        update={
            "connection": first.connection.model_copy(
                update={"read_key": SecretStr("a-different-synthetic-agent-read-key")}
            )
        }
    )
    assert iis_source_selector(replacement.key, replacement.connection.base_url) == selector()


@pytest.mark.parametrize(
    "plans",
    [
        [{"kind": "logs", "source": "IIS:" + "0" * 40}],
        [{"kind": "usage", "source": "Console", "report_ref": "report-" + "0" * 16}],
        [{"kind": "usage", "source": selector(), "report_ref": "report-" + "0" * 16}],
        [{"kind": "logs", "source": "Console"}, {"kind": "logs", "source": "Console", "level": "SEVERE"}],
        [{"kind": "logs", "source": selector()}, {"kind": "logs", "source": selector()}],
    ],
)
def test_startup_rejects_arbitrary_local_usage_and_duplicate_local_selections(plans):
    with pytest.raises(ValidationError):
        configuration(monitoring_collection_plans=plans)


def test_exact_configured_local_selectors_and_old_remote_plans_still_validate():
    assert [
        plan.source
        for plan in configuration(
            monitoring_collection_plans=[
                {"kind": "logs", "source": "Console"},
                {"kind": "logs", "source": selector()},
            ]
        ).monitoring_collection_plans
    ] == ["Console", selector()]
    remote = Settings(_env_file=None, portal_url=PORTAL, **collector_settings())
    assert [plan.source for plan in remote.monitoring_collection_plans] == ["Portal", "gis"]
    missing = ConfiguredHostSource(key="missing")
    configured = configuration(
        host_metric_sources=[missing],
        host_metric_read_grants=[],
        monitoring_collection_plans=[{"kind": "logs", "source": iis_source_selector("missing", None)}],
    )
    assert configured.monitoring_collection_plans[0].source == iis_source_selector("missing", None)


@pytest.mark.parametrize("settings_grant,runtime_grant", [(False, True), (True, False), (False, False)])
def test_both_grants_precede_credential_lookup_and_status_refuses_safely(
    isolated_operation_storage, settings_grant, runtime_grant
):
    async def run():
        sources, grants = fixture_host_configuration(PORTAL)
        config = configuration(
            host_metric_read_grants=grants if settings_grant else [],
            monitoring_collection_plans=[{"kind": "logs", "source": selector()}],
        )
        contacts, lookups = [], []

        def forbidden(request):
            contacts.append(request)
            raise AssertionError("Native admission must not contact an upstream peer.")

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden), verify=context) as http:
            gate = asyncio.Semaphore(4)
            hosts = HostMetricRuntime(
                sources, grants if runtime_grant else [], http, gate, tls_context=context
            )

            def no_configuration(key):
                lookups.append(key)
                raise AssertionError("Both exact grants must precede credential configuration lookup.")

            hosts.configuration = no_configuration
            database = Database(DatabaseLocation.sqlite_file(isolated_operation_storage))
            repository = TraceRepository()
            logs = LogCenterRuntime(
                database, repository, [], hosts, Clock(), retention_days=30, traces_per_actor=5000
            )
            collector = MonitoringCollector(http, config, gate, database, repository, Clock(), logs=logs)
            with pytest.raises(OperationsError) as failure:
                collector.authorize(Actor.of(PORTAL, "fixture-owner"))
            assert failure.value.code == "MONITORING_COLLECTION_GRANT"
            assert not lookups and not contacts

    asyncio.run(run())


def test_console_authorization_requires_no_grant_or_upstream_contact(isolated_operation_storage):
    async def run():
        contacts = []

        def forbidden(request):
            contacts.append(request)
            raise AssertionError("Console admission must not make an HTTP request.")

        async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden)) as http:
            config = configuration(host_metric_read_grants=[])
            database = Database(DatabaseLocation.sqlite_file(isolated_operation_storage))
            repository = TraceRepository()
            logs = LogCenterRuntime(
                database, repository, [], None, Clock(), retention_days=30, traces_per_actor=5000
            )
            collector = MonitoringCollector(
                http, config, asyncio.Semaphore(4), database, repository, Clock(), logs=logs
            )
            collector.authorize(Actor.of(PORTAL, "fixture-owner"))
            with pytest.raises(OperationsError) as failure:
                collector.authorize(Actor.of(PORTAL, "Fixture-Owner"))
            assert failure.value.code == "COLLECTOR_IDENTITY" and not contacts

    asyncio.run(run())


def test_current_job_exclusion_precedes_sql_scan_bound_and_preserves_prior_failures(
    isolated_operation_storage,
):
    async def run():
        async with storage(isolated_operation_storage) as database:
            await save(
                database,
                *(
                    row(number, status="failed", operation="jobs.monitoring_collection")
                    for number in range(1, 201)
                ),
                row(1000, status="running", started_at=NOW, finished_at=None),
                row(1001, actor=Actor.of(ACTOR.portal, "privateoperator"), status="failed", finished_at=NOW),
                row(
                    1002,
                    actor=Actor.of("https://foreign.test/portal", ACTOR.username),
                    status="failed",
                    finished_at=NOW,
                ),
            )
            fixed_query = query(level="WARNING")
            ordinary = await reader(database).read(fixed_query)
            retained = await reader(database, exclude_trace_id=f"{1000:032x}").read(fixed_query)
            assert ordinary.result.scanned == 200 and not ordinary.result.complete
            assert len(ordinary.result.logs) == 199
            assert retained.result.scanned == len(retained.result.logs) == 200
            assert retained.result.complete
            assert retained.result.logs[0].key == "Console:" + f"{200:032x}"
            assert retained.result.logs[-1].key == "Console:" + f"{1:032x}"
            assert "stored-subject-password-token-sentinel" not in retained.model_dump_json()

    asyncio.run(run())


@pytest.mark.parametrize("identifier", ["wrong", 3, "f" * 33])
def test_internal_exclusion_requires_exact_trace_identifier(identifier):
    with pytest.raises(ValueError, match="exact trace ID"):
        reader(None, exclude_trace_id=identifier)
