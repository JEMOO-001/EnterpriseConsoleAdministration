"""Composition tests for the optional Oracle reader: installed-driver detection and runtime catalog.

Driver availability is injected at native_adapters' importlib find_spec/version seam and every
worker start is intercepted, so these tests prove composition and refusal ordering only. They are
not evidence of a real python-oracledb installation, TLS handshake, NUMBER/timestamp handling or
database contact; no worker process, driver import or network connection happens here.
"""

import asyncio
import sys
from importlib.metadata import PackageNotFoundError

import pytest

from app.monitoring import native_adapters
from app.monitoring.hosts.database_driver import NativeMetricAdapter, PostgresMetricAdapter
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.database_service import DatabaseReadDenied
from app.monitoring.hosts.oracle_transport import WORKER_ENTRY
from app.monitoring.native_adapters import (
    ORACLE_DRIVER_VERSION,
    installed_metric_adapters,
    oracle_driver_installed,
)
from tests.operations_support import PORTAL, settings

KEY = "enterprise-oracle"
HOST = "private-oracle-host.example"
SERVICE = "PRIVATE_SERVICE_SENTINEL"
USER = "C##PRIVATE_READER_SENTINEL"
SECRET = "PRIVATE_ORACLE_CREDENTIAL_SENTINEL"
SERVER_DN = "CN=private-oracle-host.example,O=Private Subject Sentinel,C=US"
PRIVATE = (HOST, SERVICE, USER, SECRET, SERVER_DN, "Private Subject Sentinel")
ACTOR = DatabaseMetricRuntime.actor(PORTAL, "alice")


@pytest.fixture
def availability(monkeypatch):
    """Inject what importlib reports about python-oracledb; nothing is imported or installed."""

    def install(*, present=True, distribution=ORACLE_DRIVER_VERSION):
        def find_spec(name):
            return object() if present and name == "oracledb" else None

        def version(name):
            if distribution is None:
                raise PackageNotFoundError(name)
            return distribution

        monkeypatch.setattr(native_adapters, "find_spec", find_spec)
        monkeypatch.setattr(native_adapters, "version", version)

    return install


@pytest.fixture
def spawns(monkeypatch):
    """Record and refuse every worker start, so no Oracle worker or connection can exist."""
    attempts = []

    async def refused(*args, **options):
        attempts.append((args, options))
        raise NotImplementedError("Worker start intercepted by a composition test.")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", refused)
    return attempts


def connection(engine="oracle", *, dn=SERVER_DN):
    return {
        "engine": engine,
        "host": HOST,
        "port": 2484,
        "database": SERVICE,
        "username": USER,
        "password": SECRET,
        "oracle_server_cert_dn": dn,
    }


def source(key=KEY, engine="oracle", *, dn=SERVER_DN, configured=True):
    return {"key": key, "engine": engine, "connection": connection(engine, dn=dn) if configured else None}


def grant(key=KEY, username="alice", portal=PORTAL):
    return {"source": key, "portal_url": portal, "username": username}


def runtime(sources=None, grants=None):
    return DatabaseMetricRuntime(
        settings(
            database_metric_sources=[source()] if sources is None else sources,
            database_metric_read_grants=[grant()] if grants is None else grants,
        )
    )


def catalog(composed, actor=ACTOR):
    return composed.catalog(actor, confirm=lambda: None)


def states(listing):
    return {entry.key: (entry.availability, entry.failure) for entry in listing.sources}


def read(composed, actor=ACTOR, key=KEY):
    return asyncio.run(composed.read(key, actor, confirm=lambda: None))


def assert_private_free(*texts):
    joined = "".join(texts)
    assert not any(value in joined for value in PRIVATE)


@pytest.mark.parametrize(
    "present,distribution,installed",
    [
        (False, ORACLE_DRIVER_VERSION, False),
        (True, None, False),
        (True, "25.4.0", False),
        (True, "26.0.1", False),
        (True, "26.0.0rc1", False),
        (True, "26.0", False),
        (True, ORACLE_DRIVER_VERSION, True),
    ],
)
def test_default_adapters_add_oracle_only_for_the_exact_pinned_distribution(
    present, distribution, installed, availability
):
    availability(present=present, distribution=distribution)
    assert oracle_driver_installed() is installed
    adapters = installed_metric_adapters()
    assert isinstance(adapters["postgresql"], PostgresMetricAdapter)
    # This seam reports no pyodbc distribution, so SQL Server is not composed here.
    assert set(adapters) == ({"postgresql", "oracle"} if installed else {"postgresql"})
    assert not installed or isinstance(adapters["oracle"], NativeMetricAdapter)


@pytest.mark.parametrize("error", [ValueError("no spec"), ModuleNotFoundError("oracledb")])
def test_detection_errors_mean_not_installed(error, monkeypatch):
    def failing(name):
        raise error

    monkeypatch.setattr(native_adapters, "find_spec", failing)
    assert not oracle_driver_installed() and set(installed_metric_adapters()) == {"postgresql"}


def test_blocked_module_is_not_installed_with_the_real_importlib_seam(monkeypatch):
    # None in sys.modules makes importlib report no module whether or not a package is installed.
    monkeypatch.setitem(sys.modules, "oracledb", None)
    assert not oracle_driver_installed()


@pytest.mark.parametrize(
    "present,distribution",
    [(False, None), (True, None), (True, "25.4.0"), (True, "26.0.0rc1")],
)
def test_absent_or_mismatched_driver_keeps_oracle_setup_required_without_a_worker(
    present, distribution, availability, spawns
):
    availability(present=present, distribution=distribution)
    composed = runtime()
    listing = catalog(composed)
    assert states(listing) == {KEY: ("setup_required", "DRIVER_NOT_CONFIGURED")}
    result = read(composed)
    assert result.engine == "oracle" and result.failure == "DRIVER_NOT_CONFIGURED"
    assert result.availability == "setup_required" and not result.metrics and not result.complete
    assert not spawns
    assert_private_free(listing.model_dump_json(), result.model_dump_json())


def test_exact_driver_and_valid_dn_expose_configured_and_compose_the_fixed_worker(availability, spawns):
    availability()
    composed = runtime()
    listing = catalog(composed)
    assert states(listing) == {KEY: ("configured", None)}
    # Authorized read reaches the composed Oracle transport, whose worker start is intercepted:
    # no worker process, driver import or database connection happens.
    result = read(composed)
    assert result.scope == "instance_current_container"
    assert result.failure == "DRIVER_NOT_CONFIGURED" and not result.metrics and not result.complete
    assert len(spawns) == 1
    args, options = spawns[0]
    assert list(args[:3]) == [sys.executable, "-I", "-c"] and args[-1] == WORKER_ENTRY
    assert_private_free(repr(args), repr(options), listing.model_dump_json(), result.model_dump_json())


@pytest.mark.parametrize(
    "dn",
    [
        None,
        "",
        "O=Private Subject Sentinel",
        "CN=*.example",
        "CN=private-oracle-host.example,CN=other.example",
        "CN=private-oracle-host.example, O=Private Subject Sentinel",
        "cn=private-oracle-host.example",
    ],
)
def test_missing_or_invalid_dn_keeps_oracle_unavailable_with_the_exact_driver(dn, availability, spawns):
    availability()
    composed = runtime([source(dn=dn)])
    listing = catalog(composed)
    assert states(listing) == {KEY: ("setup_required", "DRIVER_NOT_CONFIGURED")}
    result = read(composed)
    assert result.failure == "DRIVER_NOT_CONFIGURED" and result.availability == "setup_required"
    assert not spawns and not result.metrics
    assert_private_free(listing.model_dump_json(), result.model_dump_json())
    assert not dn or dn not in listing.model_dump_json() + result.model_dump_json()


def test_mixed_catalog_classifies_each_granted_source_without_private_configuration(availability):
    availability()
    sources = [
        source("oracle-ready"),
        source("oracle-no-dn", dn=None),
        source("oracle-unconfigured", configured=False),
        source("sqlserver-native", "sqlserver", dn=None),
        source("postgres-default", "postgresql", dn=None),
    ]
    listing = catalog(runtime(sources, [grant(entry["key"]) for entry in sources]))
    assert states(listing) == {
        "oracle-ready": ("configured", None),
        "oracle-no-dn": ("setup_required", "DRIVER_NOT_CONFIGURED"),
        "oracle-unconfigured": ("setup_required", "NOT_CONFIGURED"),
        "sqlserver-native": ("setup_required", "DRIVER_NOT_CONFIGURED"),
        "postgres-default": ("configured", None),
    }
    assert set(listing.model_dump()["sources"][0]) == {"key", "engine", "availability", "failure"}
    assert_private_free(listing.model_dump_json())


@pytest.mark.parametrize(
    "field,value", [("username", "reader[proxy]"), ("database", "(DESCRIPTION=private)")]
)
@pytest.mark.parametrize("driver_present", [False, True])
def test_unsupported_oracle_identifiers_match_catalog_and_read_refusal(
    field, value, driver_present, availability, spawns
):
    availability(present=driver_present)
    configured_source = source()
    configured_source["connection"][field] = value
    composed = runtime([configured_source])
    listing = catalog(composed)
    result = read(composed)
    failure = "NOT_CONFIGURED" if driver_present else "DRIVER_NOT_CONFIGURED"
    assert states(listing) == {KEY: ("setup_required", failure)}
    assert result.failure == failure and result.availability == "setup_required"
    assert not spawns and not result.metrics
    assert value not in listing.model_dump_json() + result.model_dump_json()


@pytest.mark.parametrize(
    "actor,grants",
    [
        (DatabaseMetricRuntime.actor(PORTAL, "bob"), [grant()]),
        (DatabaseMetricRuntime.actor(PORTAL, "Alice"), [grant()]),
        (DatabaseMetricRuntime.actor("https://other.example/portal", "alice"), [grant()]),
        (ACTOR, []),
    ],
)
def test_unauthorized_actor_gets_no_oracle_source_and_no_worker(actor, grants, availability, spawns):
    availability()
    composed = runtime(grants=grants)
    listing = catalog(composed, actor)
    assert listing.sources == [] and "explicit read grants" in listing.message
    with pytest.raises(DatabaseReadDenied):
        read(composed, actor)
    assert not spawns
    assert KEY not in listing.model_dump_json()
    assert_private_free(listing.model_dump_json())
