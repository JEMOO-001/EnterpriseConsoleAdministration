"""Installed optional transports; configuration never claims a missing driver is ready."""

from importlib.metadata import PackageNotFoundError, version
from importlib.util import find_spec

from app.monitoring.hosts.database_driver import DatabaseAdapter, NativeMetricAdapter, PostgresMetricAdapter
from app.monitoring.hosts.database_models import DatabaseEngine
from app.monitoring.hosts.oracle_transport import OracleMetricTransport
from app.monitoring.hosts.sqlserver_options import PYODBC_VERSION
from app.monitoring.hosts.sqlserver_transport import SqlServerMetricTransport

ORACLE_DRIVER_VERSION = "26.0.0"
SQLSERVER_DRIVER_VERSION = PYODBC_VERSION


def oracle_driver_installed() -> bool:
    try:
        return find_spec("oracledb") is not None and version("oracledb") == ORACLE_DRIVER_VERSION
    except (ImportError, PackageNotFoundError, ValueError):
        return False


def sqlserver_driver_installed() -> bool:
    # Metadata only: blocking native ODBC import/enumeration belongs inside the owned worker.
    try:
        return find_spec("pyodbc") is not None and version("pyodbc") == SQLSERVER_DRIVER_VERSION
    except (ImportError, PackageNotFoundError, ValueError):
        return False


def installed_metric_adapters() -> dict[DatabaseEngine, DatabaseAdapter]:
    adapters: dict[DatabaseEngine, DatabaseAdapter] = {"postgresql": PostgresMetricAdapter()}
    if oracle_driver_installed():
        adapters["oracle"] = NativeMetricAdapter("oracle", OracleMetricTransport())
    if sqlserver_driver_installed():
        adapters["sqlserver"] = NativeMetricAdapter("sqlserver", SqlServerMetricTransport())
    return adapters
