"""SQL Server optional-package composition and private runtime refusal ordering.

Package metadata and subprocess creation are the only replaced system boundaries. No native
driver is imported, no worker process starts and no database is contacted. These cases establish
local composition behavior, not native ODBC18 installation, TLS or deployment permissions.
"""

import asyncio
import sys
from importlib.metadata import PackageNotFoundError

import pytest

from app.core.config import Settings
from app.monitoring import native_adapters
from app.monitoring.hosts.database_driver import NativeMetricAdapter, PostgresMetricAdapter
from app.monitoring.hosts.database_models import (
    ConfiguredDatabaseReadGrant,
    ConfiguredDatabaseSource,
    DatabaseActor,
    DatabaseConnectionSettings,
    DatabaseReadGrant,
)
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.database_service import (
    DatabaseMetricService,
    DatabaseReadDenied,
    ExactDatabaseReadPolicy,
)
from app.monitoring.hosts.oracle_transport import WORKER_ENTRY as ORACLE_WORKER
from app.monitoring.hosts.sqlserver_transport import (
    BACKEND_ROOT,
    WORKER_BOOTSTRAP,
)
from app.monitoring.hosts.sqlserver_transport import (
    WORKER_ENTRY as SQLSERVER_WORKER,
)
from app.monitoring.native_adapters import (
    ORACLE_DRIVER_VERSION,
    SQLSERVER_DRIVER_VERSION,
    installed_metric_adapters,
    sqlserver_driver_installed,
)

PORTAL = "https://example.test/portal"
KEY = "enterprise-sqlserver"
HOST = "private-sqlserver-host.example"
DATABASE = "PRIVATE_SQLSERVER_DATABASE_SENTINEL"
USER = "PRIVATE_SQLSERVER_READER_SENTINEL"
SECRET = "SYNTHETIC_PRIVATE_SQLSERVER_SECRET_0123456789"
SERVER_DN = "CN=private-oracle-host.example,O=Private Subject Sentinel,C=EG"
PRIVATE = (HOST, DATABASE, USER, SECRET, SERVER_DN, "Private Subject Sentinel")
ACTOR = DatabaseMetricRuntime.actor(PORTAL, "alice")


@pytest.fixture
def availability(monkeypatch):
    """Report metadata independently for each optional package without importing either."""

    def install(*, sqlserver=(True, SQLSERVER_DRIVER_VERSION), oracle=(False, None)):
        packages = {"pyodbc": sqlserver, "oracledb": oracle}

        def find_spec(name):
            present, _ = packages[name]
            return object() if present else None

        def version(name):
            _, distribution = packages[name]
            if distribution is None:
                raise PackageNotFoundError(name)
            return distribution

        monkeypatch.setattr(native_adapters, "find_spec", find_spec)
        monkeypatch.setattr(native_adapters, "version", version)

    return install


@pytest.fixture(autouse=True)
def spawns(monkeypatch):
    """Refuse every worker start, including an unexpected engine or authorization bypass."""
    attempts = []

    async def refused(*args, **options):
        attempts.append((args, options))
        raise NotImplementedError("Worker start intercepted by a composition test.")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", refused)
    return attempts


def source(key=KEY, engine="sqlserver", *, configured=True, **changes):
    connection = None
    if configured:
        values = {
            "engine": engine,
            "host": HOST,
            "port": 1433,
            "database": DATABASE,
            "username": USER,
            "password": SECRET,
        }
        if engine == "oracle":
            values.update(host="private-oracle-host.example", port=2484, oracle_server_cert_dn=SERVER_DN)
        values.update(changes)
        connection = DatabaseConnectionSettings(**values)
    return ConfiguredDatabaseSource(key=key, engine=engine, connection=connection)


def grant(key=KEY, username="alice", portal=PORTAL):
    return ConfiguredDatabaseReadGrant(source=key, portal_url=portal, username=username)


def runtime(sources=None, grants=None):
    # Runtime composition is the subject. Real source/grant models validate the fixture; bypass
    # unrelated BaseSettings loading so no ambient environment, dotenv or file secrets are read.
    configured = Settings.model_construct(
        database_metric_sources=[source()] if sources is None else sources,
        database_metric_read_grants=[grant()] if grants is None else grants,
    )
    return DatabaseMetricRuntime(configured)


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
        (False, SQLSERVER_DRIVER_VERSION, False),
        (True, None, False),
        (True, "5.2.0", False),
        (True, "5.3.1", False),
        (True, "5.3.0rc1", False),
        (True, "5.3", False),
        (True, SQLSERVER_DRIVER_VERSION, True),
    ],
)
def test_only_the_exact_optional_distribution_composes_sqlserver(
    present, distribution, installed, availability, spawns
):
    availability(sqlserver=(present, distribution))
    assert sqlserver_driver_installed() is installed
    adapters = installed_metric_adapters()
    assert isinstance(adapters["postgresql"], PostgresMetricAdapter)
    assert set(adapters) == ({"postgresql", "sqlserver"} if installed else {"postgresql"})
    assert not installed or isinstance(adapters["sqlserver"], NativeMetricAdapter)
    assert not spawns


@pytest.mark.parametrize(
    "boundary,error",
    [
        ("find_spec", ValueError("no spec")),
        ("find_spec", ModuleNotFoundError("pyodbc")),
        ("version", PackageNotFoundError("pyodbc")),
        ("version", ImportError("missing metadata")),
        ("version", ValueError("invalid metadata")),
    ],
)
def test_optional_metadata_errors_refuse_only_the_affected_engine(boundary, error, availability, monkeypatch):
    availability(oracle=(True, ORACLE_DRIVER_VERSION))
    original = getattr(native_adapters, boundary)

    def failed(name):
        if name == "pyodbc":
            raise error
        return original(name)

    monkeypatch.setattr(native_adapters, boundary, failed)
    assert not sqlserver_driver_installed()
    assert set(installed_metric_adapters()) == {"postgresql", "oracle"}


def test_blocked_pyodbc_module_is_absent_at_the_real_importlib_boundary(monkeypatch, spawns):
    # find_spec stops at this blocked module; no metadata lookup or native import occurs.
    monkeypatch.setitem(sys.modules, "pyodbc", None)
    assert not sqlserver_driver_installed()
    assert not spawns


@pytest.mark.parametrize(
    "present,distribution",
    [(False, None), (True, None), (True, "5.2.0"), (True, "5.3.1"), (True, "5.3.0rc1")],
)
def test_absent_or_mismatched_sqlserver_package_matches_catalog_and_read_without_a_worker(
    present, distribution, availability, spawns
):
    availability(sqlserver=(present, distribution))
    composed = runtime()
    listing, result = catalog(composed), read(composed)
    assert states(listing) == {KEY: ("setup_required", "DRIVER_NOT_CONFIGURED")}
    assert result.engine == "sqlserver" and result.failure == "DRIVER_NOT_CONFIGURED"
    assert result.availability == "setup_required" and not result.metrics and not result.complete
    assert not spawns
    assert_private_free(listing.model_dump_json(), result.model_dump_json())


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"host": "127.0.0.1"},
        {"host": "SQL-01"},
        {"database": "db;}Encrypt=no", "username": "reader;}UID=other", "password": " synthetic;}value "},
    ],
)
def test_exact_sqlserver_package_and_valid_settings_reach_only_the_fixed_sql_worker(
    changes, availability, spawns
):
    availability()
    composed = runtime([source(**changes)])
    listing, result = catalog(composed), read(composed)
    assert states(listing) == {KEY: ("configured", None)}
    # The real runtime/adapter/transport reaches this external boundary, which refuses spawn.
    assert result.scope == "connected_database" and result.engine == "sqlserver"
    assert result.failure == "DRIVER_NOT_CONFIGURED" and result.availability == "setup_required"
    assert not result.metrics and not result.complete
    assert len(spawns) == 1
    args, options = spawns[0]
    assert args == (sys.executable, "-I", "-c", WORKER_BOOTSTRAP, str(BACKEND_ROOT), SQLSERVER_WORKER)
    assert options["stdin"] == asyncio.subprocess.PIPE and options["stdout"] == asyncio.subprocess.PIPE
    assert options["stderr"] == asyncio.subprocess.DEVNULL
    public = listing.model_dump_json() + result.model_dump_json()
    assert_private_free(repr(args), repr(options), public)
    assert set(listing.model_dump()["sources"][0]) == {"key", "engine", "availability", "failure"}
    assert not any(str(value) in public for value in changes.values())


@pytest.mark.parametrize("driver_present", [False, True])
@pytest.mark.parametrize(
    "changes",
    [
        {"host": "tcp:private-sqlserver-host.example"},
        {"host": "sql..example"},
        {"host": "sql.example."},
        {"host": "sql_bad.example"},
        {"host": "a" * 64 + ".example"},
        {"host": "2001:db8::1"},
        {"host": "::1"},
        {"password": SECRET + "\x00"},
        {"password": SECRET + "\n"},
    ],
)
def test_invalid_sqlserver_configuration_has_consistent_driver_precedence_and_no_worker(
    changes, driver_present, availability, spawns
):
    availability(sqlserver=(driver_present, SQLSERVER_DRIVER_VERSION))
    composed = runtime([source(**changes)])
    listing, result = catalog(composed), read(composed)
    failure = "NOT_CONFIGURED" if driver_present else "DRIVER_NOT_CONFIGURED"
    assert states(listing) == {KEY: ("setup_required", failure)}
    assert result.engine == "sqlserver" and result.failure == failure
    assert result.availability == "setup_required" and not result.metrics and not result.complete
    assert not spawns
    public = listing.model_dump_json() + result.model_dump_json()
    assert_private_free(public)
    assert not any(str(value) in public for value in changes.values())


@pytest.mark.parametrize("driver_present", [False, True])
def test_missing_connection_precedes_optional_package_availability(driver_present, availability, spawns):
    availability(sqlserver=(driver_present, SQLSERVER_DRIVER_VERSION))
    composed = runtime([source(configured=False)])
    listing, result = catalog(composed), read(composed)
    assert states(listing) == {KEY: ("setup_required", "NOT_CONFIGURED")}
    assert result.failure == "NOT_CONFIGURED" and result.availability == "setup_required"
    assert not result.metrics and not spawns
    assert_private_free(listing.model_dump_json(), result.model_dump_json())


@pytest.mark.parametrize(
    "actor,grants",
    [
        (DatabaseMetricRuntime.actor(PORTAL, "bob"), [grant()]),
        (DatabaseMetricRuntime.actor(PORTAL, "Alice"), [grant()]),
        (DatabaseMetricRuntime.actor("https://other.example/portal", "alice"), [grant()]),
        (DatabaseMetricRuntime.actor(PORTAL + "/other", "alice"), [grant()]),
        (ACTOR, []),
    ],
)
def test_exact_portal_and_case_sensitive_account_grants_precede_configuration_and_worker_contact(
    actor, grants, availability, spawns
):
    availability()
    composed = runtime(grants=grants)
    listing = catalog(composed, actor)
    assert listing.sources == [] and KEY not in listing.model_dump_json()
    with pytest.raises(DatabaseReadDenied):
        read(composed, actor)

    # Credential-provider callback is a public service boundary. Keep policy and adapters real
    # while observing whether a denied read accesses any credential-bearing configuration.
    accesses = []

    def configuration(key):
        accesses.append(key)
        return composed.configuration(key)

    policy = ExactDatabaseReadPolicy(
        DatabaseReadGrant(DatabaseActor(entry.portal_url, entry.username), entry.source) for entry in grants
    )
    service = DatabaseMetricService(policy, configuration, installed_metric_adapters())
    with pytest.raises(DatabaseReadDenied):
        read(service, actor)
    assert not accesses and not spawns
    assert_private_free(listing.model_dump_json())


@pytest.mark.parametrize(
    "sqlserver_distribution,oracle_distribution",
    [
        (SQLSERVER_DRIVER_VERSION, ORACLE_DRIVER_VERSION),
        (SQLSERVER_DRIVER_VERSION, "25.4.0"),
        ("5.2.0", ORACLE_DRIVER_VERSION),
        (None, None),
    ],
)
def test_mixed_engine_catalog_and_reads_use_each_packages_own_metadata(
    sqlserver_distribution, oracle_distribution, availability, spawns
):
    availability(sqlserver=(True, sqlserver_distribution), oracle=(True, oracle_distribution))
    sources = [
        source("sql-ready"),
        source("oracle-ready", "oracle"),
        source("sql-invalid", host="2001:db8::1"),
        source("sql-unconfigured", configured=False),
        source("oracle-no-dn", "oracle", oracle_server_cert_dn=None),
        source("postgres-default", "postgresql"),
        source("sql-hidden"),
    ]
    composed = runtime(sources, [grant(entry.key) for entry in sources if entry.key != "sql-hidden"])
    sql_installed = sqlserver_distribution == SQLSERVER_DRIVER_VERSION
    oracle_installed = oracle_distribution == ORACLE_DRIVER_VERSION
    sql_failure = None if sql_installed else "DRIVER_NOT_CONFIGURED"
    oracle_failure = None if oracle_installed else "DRIVER_NOT_CONFIGURED"
    listing = catalog(composed)
    assert states(listing) == {
        "sql-ready": ("configured" if sql_installed else "setup_required", sql_failure),
        "oracle-ready": ("configured" if oracle_installed else "setup_required", oracle_failure),
        "sql-invalid": ("setup_required", "NOT_CONFIGURED" if sql_installed else "DRIVER_NOT_CONFIGURED"),
        "sql-unconfigured": ("setup_required", "NOT_CONFIGURED"),
        "oracle-no-dn": ("setup_required", "DRIVER_NOT_CONFIGURED"),
        "postgres-default": ("configured", None),
    }
    sql_result, oracle_result = read(composed, key="sql-ready"), read(composed, key="oracle-ready")
    assert sql_result.engine == "sqlserver" and oracle_result.engine == "oracle"
    assert sql_result.failure == oracle_result.failure == "DRIVER_NOT_CONFIGURED"
    expected_workers = ([SQLSERVER_WORKER] if sql_installed else []) + (
        [ORACLE_WORKER] if oracle_installed else []
    )
    assert [args[-1] for args, _ in spawns] == expected_workers
    assert not sql_result.metrics and not oracle_result.metrics
    assert "sql-hidden" not in listing.model_dump_json()
    assert_private_free(
        listing.model_dump_json(), sql_result.model_dump_json(), oracle_result.model_dump_json()
    )
