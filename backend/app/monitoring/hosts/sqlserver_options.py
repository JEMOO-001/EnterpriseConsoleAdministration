"""Fixed SQL authentication and verified ODBC18 connection options."""

import ipaddress
import re

from app.monitoring.hosts.database_models import DatabaseConnectionSettings

ODBC_DRIVER = "ODBC Driver 18 for SQL Server"
PYODBC_VERSION = "5.3.0"
DNS_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


def valid_host(host: object) -> bool:
    """Accept plain DNS/IPv4; no unverified IPv6 literal, instance, protocol, port or options."""
    if type(host) is not str or not 1 <= len(host) <= 253 or "%" in host:
        return False
    try:
        return ipaddress.ip_address(host).version == 4
    except ValueError:
        return all(DNS_LABEL.fullmatch(label) for label in host.split("."))


def valid_configuration(host: object, port: object, database: object, user: object, password: object) -> bool:
    return (
        valid_host(host)
        and type(port) is int
        and 1 <= port <= 65535
        and all(
            type(value) is str and 1 <= len(value) <= 128 and value.isprintable() and value == value.strip()
            for value in (database, user)
        )
        and type(password) is str
        and 1 <= len(password) <= 4096
        and password.isprintable()
    )


def valid_sqlserver_settings(settings: DatabaseConnectionSettings) -> bool:
    return settings.engine == "sqlserver" and valid_configuration(
        settings.host,
        settings.port,
        settings.database,
        settings.username,
        settings.password.get_secret_value(),
    )


def _braced(value: str) -> str:
    # MS-ODBCSTR ValueFormat1: a closing brace inside the value is doubled.
    return "{" + value.replace("}", "}}") + "}"


def connection_string(host: str, port: int, database: str, user: str, password: str) -> str:
    """Build only known keys, in worker memory; never accept a caller connection string."""
    if not valid_configuration(host, port, database, user, password):
        raise ValueError("A bounded SQL Server configuration is required.")
    # Explicit TCP and port avoid instance discovery and alternate configured protocols.
    fields = (
        ("Driver", ODBC_DRIVER),
        ("Server", f"tcp:{host},{port}"),
        ("Database", database),
        ("UID", user),
        ("PWD", password),
        ("Authentication", "SqlPassword"),
        ("Encrypt", "yes"),
        ("TrustServerCertificate", "no"),
        ("HostnameInCertificate", host),
        ("Trusted_Connection", "no"),
        ("ConnectRetryCount", "0"),
        ("APP", "enterprise-console-database-metrics"),
    )
    return "".join(f"{key}={_braced(value)};" for key, value in fields)
