"""Configuration and request-local source relations never become dependency or lifecycle proof."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import ValidationError

from app.clients.sharing import PortalAuthenticationError
from app.core.config import Settings
from app.monitoring.hosts.database_models import ConfiguredDatabaseReadGrant, ConfiguredDatabaseSource
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_models import ConfiguredHostReadGrant, ConfiguredHostSource
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.metrics.metric_collector import MetricSourceAccess
from app.monitoring.metrics.metric_collector_models import MetricCollectionPlan
from app.monitoring.sources import ServerAdmissionWitness
from app.monitoring.usage.usage_association_config import (
    ConfiguredUsageResourceAssociation,
    UsageAssociationRegistry,
)
from app.monitoring.usage.usage_association_models import UsageAssociationRequest
from app.monitoring.usage.usage_associations import UsageAssociationService
from app.monitoring.usage.usage_models import ReportDescriptor, UsageReportResult, UsageSeries
from app.operations.policy import OperationsError
from app.operations.records import Actor
from tests.operations_support import ManualClock
from tests.test_inventory_client import PORTAL
from tests.test_monitoring_source_witness import REPORT_NAME, RESOURCE, runtime
from tests.test_monitoring_sources import CONFIGURED

NOW = datetime(2026, 10, 16, 12, tzinfo=UTC)
ACTOR = Actor.of(PORTAL.base_url, "alice")


def relation(**changes):
    values = dict(
        server_source=CONFIGURED.key,
        resource_uri=RESOURCE,
        metrics=[{"kind": "host", "source": "machine"}, {"kind": "database", "source": "data"}],
    )
    values.update(changes)
    return ConfiguredUsageResourceAssociation(**values)


def registry(entries=None, **changes):
    values = dict(server_sources={CONFIGURED.key}, host_sources={"machine"}, database_sources={"data"})
    values.update(changes)
    return UsageAssociationRegistry([relation()] if entries is None else entries, **values)


def configured(*, relations=None, grant_actor=ACTOR):
    # No environment/dotenv, credential or native adapter lookup is involved.
    return Settings.model_construct(
        portal_url=PORTAL.base_url,
        inventory_targets=[CONFIGURED],
        usage_resource_associations=[relation()] if relations is None else relations,
        host_metric_sources=[ConfiguredHostSource(key="machine")],
        host_metric_read_grants=[
            ConfiguredHostReadGrant(
                source="machine", portal_url=grant_actor.portal, username=grant_actor.username
            )
        ],
        database_metric_sources=[ConfiguredDatabaseSource(key="data", engine="postgresql")],
        database_metric_read_grants=[
            ConfiguredDatabaseReadGrant(
                source="data", portal_url=grant_actor.portal, username=grant_actor.username
            )
        ],
    )


def selection(**changes):
    values = dict(
        source=CONFIGURED.key,
        report_ref=opaque_reference(REPORT_NAME, CONFIGURED.key, "report"),
        resource_ref=opaque_reference(RESOURCE, CONFIGURED.key, "resource"),
    )
    values.update(changes)
    return UsageAssociationRequest(**values)


class ScenarioMonitoring:
    """Control await-boundary changes; actual reader admission is exercised separately."""

    def __init__(self, hook=None):
        self.hook, self.reads, self.revalidated = hook, 0, 0
        self.witness = ServerAdmissionWitness(
            CONFIGURED.key, "private-org", "private-registration", CONFIGURED.public_url, CONFIGURED.admin_url
        )

    def confirm_source_configuration(self, source, witness):
        assert source == CONFIGURED.key and witness == self.witness

    async def report_with_witness(self, query, *, expected_witness=None):
        self.reads += 1
        if expected_witness is not None:
            assert expected_witness == self.witness
        report = UsageReportResult(
            target=query.source,
            checked_at=NOW,
            history_source_ref="1" * 64,
            report=ReportDescriptor(report_ref=query.report_ref, period="LAST_DAY"),
            series=[
                UsageSeries(
                    resource_ref=selection().resource_ref,
                    metric="RequestAvgResponseTime",
                    unit="seconds",
                    points=[],
                )
            ],
        )
        await asyncio.sleep(0)
        if self.hook:
            self.hook(self.reads, report)
        return report, self.witness

    async def revalidate_source(self, witness):
        assert witness == self.witness
        self.revalidated += 1
        await asyncio.sleep(0)
        if self.hook:
            self.hook(3, None)


def metric_access(settings, http):
    host = HostMetricRuntime(
        settings.host_metric_sources,
        settings.host_metric_read_grants,
        http,
        asyncio.Semaphore(1),
        tls_context=None,
    )
    database = DatabaseMetricRuntime(settings, adapters={})
    return MetricSourceAccess(settings, database, host)


async def no_native_metrics(_request):
    pytest.fail("The source relation request must not contact a metric source.")


def test_exact_private_mapping_preserves_case_and_namespace_and_rejects_duplicates():
    selected = selection()
    mapped = registry()
    assert mapped.resolve(selected.source, selected.resource_ref).resource_uri == RESOURCE
    assert (
        mapped.resolve(selected.source, opaque_reference(RESOURCE.lower(), selected.source, "resource"))
        is None
    )
    assert mapped.resolve("another", selected.resource_ref) is None
    with pytest.raises(ValueError):
        mapped.resolve(selected.source, opaque_reference(RESOURCE, selected.source, "service"))
    with pytest.raises(ValueError):
        registry([relation(), relation()])
    with pytest.raises(ValueError):
        registry([relation()] * 65)
    site = registry([relation(resource_uri="services/")])
    assert site.resolve(CONFIGURED.key, opaque_reference("services/", CONFIGURED.key, "resource")) is not None
    assert RESOURCE not in relation().model_dump_json() + repr(relation())


@pytest.mark.parametrize(
    "entry, allowed",
    [
        (lambda: relation(server_source="Portal"), {}),
        (lambda: relation(resource_uri="https://synthetic.invalid/services/x"), {}),
        (lambda: relation(resource_uri=RESOURCE + "\n"), {}),
        (lambda: relation(metrics=[{"kind": "host", "source": "machine"}] * 2), {}),
        (lambda: relation(metrics=[{"kind": "host", "source": "machine"}] * 17), {}),
        (lambda: relation(metrics=[{"kind": "host", "source": "data"}]), {}),
        (lambda: relation(), {"server_sources": set()}),
        (lambda: relation(), {"host_sources": set()}),
        (lambda: relation(), {"database_sources": set()}),
        (lambda: relation().model_copy(update={"server_source": "Portal"}), {}),
        (lambda: relation().model_copy(update={"resource_uri": "services/private\n"}), {}),
        (
            lambda: relation().model_copy(
                update={"metrics": (MetricCollectionPlan.model_construct(kind="host", source=123),)}
            ),
            {},
        ),
    ],
)
def test_configuration_validates_exact_kind_bounds_and_copied_or_constructed_models(entry, allowed):
    with pytest.raises((ValueError, ValidationError)):
        registry([entry()], **allowed)


def test_registry_copies_nested_selections_before_retaining_immutable_snapshot():
    original = relation()
    mapped = registry([original])
    object.__setattr__(original.metrics[0], "source", "changed")
    assert mapped.resolve(CONFIGURED.key, selection().resource_ref).metrics[0].source == "machine"


def test_actual_native_report_admission_filters_current_exact_grants_without_metric_contact():
    async def run():
        config = configured()
        async with (
            runtime() as (peer, session, monitoring, _, recorder, _, _),
            httpx.AsyncClient(transport=httpx.MockTransport(no_native_metrics)) as http,
        ):
            access = metric_access(config, http)
            report = await UsageAssociationService(
                config, monitoring, access, ACTOR, session.lease.confirm
            ).read(selection())
            assert [item.model_dump() for item in report.destinations] == [
                {"kind": "host", "source": "machine"},
                {"kind": "database", "source": "data"},
            ]
            assert report.basis == "current_backend_configuration"
            assert report.dependency_status == report.historical_association == "not_established"
            assert len([request for request in peer.contacts if request.url.path.endswith("/data")]) == 2
            assert [step.span.endpoint for step in recorder.steps][-2:] == [
                "sharing/rest/portals/self",
                "sharing/rest/portals/{portalId}/servers",
            ]
            public = report.model_dump_json()
            assert set(report.model_dump()) == {
                "source",
                "report_ref",
                "resource_ref",
                "source_checked_at",
                "checked_at",
                "destinations",
                "basis",
                "dependency_status",
                "historical_association",
                "interpretation",
            }
            for private in (
                RESOURCE,
                REPORT_NAME,
                CONFIGURED.public_url,
                CONFIGURED.admin_url,
                peer.organization,
                peer.registration,
                "metric-source-v1",
            ):
                assert private not in public

    asyncio.run(run())


@pytest.mark.parametrize(
    "grant_actor",
    [Actor.of(PORTAL.base_url, "Alice"), Actor.of("https://other.invalid/portal", "alice")],
)
def test_ungranted_and_unconfigured_relations_share_empty_public_shape(grant_actor):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(no_native_metrics)) as http:
            results = []
            for config in (configured(grant_actor=grant_actor), configured(relations=[])):
                report = await UsageAssociationService(
                    config,
                    ScenarioMonitoring(),
                    metric_access(config, http),
                    ACTOR,
                    lambda: None,
                    clock=ManualClock(NOW),
                ).read(selection())
                assert report.destinations == []
                results.append(report.model_dump())
            assert results[0] == results[1]

    asyncio.run(run())


def test_runtime_absence_is_filtered_but_unrelated_errors_are_not_hidden(monkeypatch):
    async def run():
        config = configured()
        access = MetricSourceAccess(config, None, None)
        service = UsageAssociationService(
            config, ScenarioMonitoring(), access, ACTOR, lambda: None, clock=ManualClock(NOW)
        )
        assert (await service.read(selection())).destinations == []
        unexpected = OperationsError(503, "NATIVE_CATALOG_UNAVAILABLE", "Safe unrelated failure.")

        def fail(*_args, **_kwargs):
            raise unexpected

        monkeypatch.setattr(access, "fingerprint", fail)
        with pytest.raises(OperationsError) as caught:
            await service.read(selection())
        assert caught.value is unexpected

    asyncio.run(run())


@pytest.mark.parametrize("stage", [1, 2, 3])
def test_mapping_change_across_each_native_await_withholds_result(stage):
    async def run():
        config = configured()

        def change(current, _report):
            if current == stage:
                config.usage_resource_associations = [relation(resource_uri=RESOURCE + "Changed")]

        async with httpx.AsyncClient(transport=httpx.MockTransport(no_native_metrics)) as http:
            with pytest.raises(OperationsError) as caught:
                await UsageAssociationService(
                    config,
                    ScenarioMonitoring(change),
                    metric_access(config, http),
                    ACTOR,
                    lambda: None,
                    clock=ManualClock(NOW),
                ).read(selection())
            assert caught.value.code == "USAGE_ASSOCIATION_CONFIGURATION_CHANGED"

    asyncio.run(run())


@pytest.mark.parametrize("change", ["grant", "fingerprint", "copied_config", "clock", "endpoint"])
def test_selected_grant_configuration_fingerprint_and_clock_are_fenced_after_wait(change):
    async def run():
        config, clock = configured(), ManualClock(NOW)

        def mutate(stage, _report):
            if stage != 2:
                return
            if change == "grant":
                config.database_metric_read_grants = []
            elif change == "copied_config":
                config.usage_resource_associations = [relation().model_copy(update={"metrics": ("bad",)})]
            elif change == "clock":
                clock.advance(-1)
            elif change == "endpoint":
                config.inventory_targets = [
                    CONFIGURED.model_copy(update={"public_url": "https://replacement.invalid/server"})
                ]
            else:
                # A different current runtime is relevant even when aliases are unchanged.
                config.database_metric_sources = [
                    ConfiguredDatabaseSource(
                        key="data",
                        engine="postgresql",
                        connection={
                            "engine": "postgresql",
                            "host": "replacement.invalid",
                            "port": 5432,
                            "database": "synthetic",
                            "username": "reader",
                            "password": "synthetic-only",
                        },
                    )
                ]
                access._databases = DatabaseMetricRuntime(config, adapters={})

        async with httpx.AsyncClient(transport=httpx.MockTransport(no_native_metrics)) as http:
            access = metric_access(config, http)
            with pytest.raises(OperationsError) as caught:
                await UsageAssociationService(
                    config, ScenarioMonitoring(mutate), access, ACTOR, lambda: None, clock=clock
                ).read(selection())
            assert (
                caught.value.code
                == {
                    "grant": "METRIC_COLLECTION_GRANT",
                    "fingerprint": "METRIC_SOURCE_CHANGED",
                    "copied_config": "USAGE_ASSOCIATION_CONFIGURATION_CHANGED",
                    "clock": "USAGE_ASSOCIATION_CLOCK_CHANGED",
                    "endpoint": "USAGE_ASSOCIATION_CONFIGURATION_CHANGED",
                }[change]
            )

    asyncio.run(run())


@pytest.mark.parametrize("change", ["source", "future_time", "naive_time"])
def test_report_source_and_utc_observation_time_are_checked_before_public_return(change):
    async def run():
        config = configured()

        def mutate(stage, report):
            if stage != 2:
                return
            if change == "source":
                report.target = "other-server"
            elif change == "future_time":
                report.checked_at = NOW + timedelta(microseconds=1)
            else:
                report.checked_at = NOW.replace(tzinfo=None)

        async with httpx.AsyncClient(transport=httpx.MockTransport(no_native_metrics)) as http:
            with pytest.raises(OperationsError) as caught:
                await UsageAssociationService(
                    config,
                    ScenarioMonitoring(mutate),
                    metric_access(config, http),
                    ACTOR,
                    lambda: None,
                    clock=ManualClock(NOW),
                ).read(selection())
            assert caught.value.code == "USAGE_ASSOCIATION_SOURCE_NOT_VISIBLE"

    asyncio.run(run())


def test_resource_disappearance_and_ended_session_cannot_return_current_association():
    async def run():
        config = configured()
        async with httpx.AsyncClient(transport=httpx.MockTransport(no_native_metrics)) as http:

            def disappear(stage, report):
                if stage == 2:
                    report.series[0].resource_ref = "resource-" + "2" * 16

            with pytest.raises(OperationsError) as caught:
                await UsageAssociationService(
                    config,
                    ScenarioMonitoring(disappear),
                    metric_access(config, http),
                    ACTOR,
                    lambda: None,
                    clock=ManualClock(NOW),
                ).read(selection())
            assert caught.value.code == "USAGE_ASSOCIATION_RESOURCE_NOT_VISIBLE"
            live = True

            def end(stage, _report):
                nonlocal live
                if stage == 3:
                    live = False

            def confirm():
                if not live:
                    raise PortalAuthenticationError()

            with pytest.raises(PortalAuthenticationError):
                await UsageAssociationService(
                    config,
                    ScenarioMonitoring(end),
                    metric_access(config, http),
                    ACTOR,
                    confirm,
                    clock=ManualClock(NOW),
                ).read(selection())

    asyncio.run(run())


def test_cancellation_and_overall_deadline_never_return_a_partial_relation(monkeypatch):
    class WaitingMonitoring(ScenarioMonitoring):
        async def revalidate_source(self, witness):
            waiting.set()
            await asyncio.Event().wait()

    async def run():
        nonlocal waiting
        config = configured()
        waiting = asyncio.Event()
        async with httpx.AsyncClient(transport=httpx.MockTransport(no_native_metrics)) as http:
            service = UsageAssociationService(
                config,
                WaitingMonitoring(),
                metric_access(config, http),
                ACTOR,
                lambda: None,
                clock=ManualClock(NOW),
            )
            task = asyncio.create_task(service.read(selection()))
            await asyncio.wait_for(waiting.wait(), 1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            monkeypatch.setattr(service, "DEADLINE_SECONDS", 0.01)
            with pytest.raises(OperationsError) as caught:
                await service.read(selection())
            assert caught.value.code == "USAGE_ASSOCIATION_TIMEOUT"

    waiting = None
    asyncio.run(run())
