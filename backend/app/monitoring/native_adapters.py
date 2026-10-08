"""Installed optional transports; configuration never claims a missing driver is ready."""

from importlib.metadata import PackageNotFoundError, version
from importlib.util import find_spec

from app.monitoring.database_driver import DatabaseAdapter, NativeMetricAdapter, PostgresMetricAdapter
from app.monitoring.database_models import DatabaseEngine
from app.monitoring.oracle_transport import OracleMetricTransport

ORACLE_DRIVER_VERSION = "26.0.0"


def oracle_driver_installed() -> bool:
    try:
        return find_spec("oracledb") is not None and version("oracledb") == ORACLE_DRIVER_VERSION
    except (ImportError, PackageNotFoundError, ValueError):
        return False


def installed_metric_adapters() -> dict[DatabaseEngine, DatabaseAdapter]:
    adapters: dict[DatabaseEngine, DatabaseAdapter] = {"postgresql": PostgresMetricAdapter()}
    if oracle_driver_installed():
        adapters["oracle"] = NativeMetricAdapter("oracle", OracleMetricTransport())
    return adapters
