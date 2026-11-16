"""Real Console/session/router composition with only outbound Portal/database boundaries replaced."""

import asyncio
from contextlib import asynccontextmanager

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.monitoring.hosts.database_driver import PostgresMetricAdapter
from app.monitoring.hosts.database_models import MAX_COUNTER
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from tests.operations_support import (
    PORTAL,
    FakePortal,
    browser,
    console,
    route_outbound,
    settings,
    sign_in,
    sign_out,
)
from tests.test_database_metric_readers import PostgresFixture

KEY = "gdb-a"
SECRET = "PRIVATE_DATABASE_CREDENTIAL_SENTINEL"
PRIVATE = "PRIVATE_DATABASE_CONNECTION_SENTINEL"


def source(engine="postgresql", connection=True):
    return {
        "key": KEY,
        "engine": engine,
        "connection": {
            "engine": engine,
            "host": "private-db.example",
            "port": 5432,
            "database": PRIVATE,
            "username": PRIVATE,
            "password": SECRET,
        }
        if connection
        else None,
    }


def grant(username="alice", portal=PORTAL):
    return {"source": KEY, "portal_url": portal, "username": username}


@pytest.fixture
def portal(monkeypatch):
    value = FakePortal()
    route_outbound(monkeypatch, value)
    return value


@asynccontextmanager
async def database_console(*, driver=None, sources=None, grants=None, engine="postgresql"):
    values = {
        "database_metric_sources": [source(engine)] if sources is None else sources,
        "database_metric_read_grants": [grant()] if grants is None else grants,
    }
    driver = driver or PostgresFixture()
    async with console(**values) as app:
        # Exercise actual create_app startup, router and safe errors; replace only the DB driver.
        runtime = app.state.database_metrics
        runtime._service._adapters["postgresql"] = PostgresMetricAdapter(driver.connect)
        accesses = []
        original = runtime._service._configurations

        def lookup(key):
            accesses.append(key)
            return original(key)

        runtime._service._configurations = lookup
        yield app, runtime, driver, accesses


@pytest.mark.parametrize(
    "path,params",
    [
        ("/api/monitoring/database-sources", {}),
        ("/api/monitoring/database-metrics", {"source": KEY}),
        ("/api/monitoring/database-metrics", {"source": "postgresql://private:credential@db/private"}),
    ],
)
def test_database_api_anonymous_has_no_configuration_portal_or_transport_contact(portal, path, params):
    async def run():
        async with database_console() as (app, runtime, driver, accesses), browser(app) as client:
            response = await client.get(path, params=params)
            assert response.status_code == 403 and response.json()["code"] == "SIGN_IN_REQUIRED"
            assert not accesses and not driver.contacts and not portal.calls

    asyncio.run(run())


@pytest.mark.parametrize(
    "username,grants",
    [
        ("bob", [grant()]),
        ("Alice", [grant()]),
        ("alice", [grant(portal="https://foreign.example/portal")]),
        ("alice", []),
    ],
)
def test_catalog_and_read_deny_other_actor_portal_case_without_configuration_contact(
    portal, username, grants
):
    async def run():
        async with (
            database_console(grants=grants) as (app, runtime, driver, accesses),
            browser(app) as client,
        ):
            await sign_in(client, username)
            count = len(portal.calls)
            catalog = await client.get("/api/monitoring/database-sources")
            assert catalog.status_code == 200 and catalog.json()["sources"] == []
            response = await client.get("/api/monitoring/database-metrics", params={"source": KEY})
            assert response.status_code == 403 and response.json()["code"] == "DATABASE_READ_DENIED"
            assert not accesses and not driver.contacts and len(portal.calls) == count
            assert KEY not in response.text + catalog.text

    asyncio.run(run())


def test_real_api_runs_exact_authorized_driver_and_projects_safe_lossless_metrics(portal, caplog):
    async def run():
        async with database_console() as (app, runtime, driver, accesses), browser(app) as client:
            await sign_in(client)
            count = len(portal.calls)
            catalog = await client.get("/api/monitoring/database-sources")
            assert catalog.json()["sources"] == [
                {"key": KEY, "engine": "postgresql", "availability": "configured", "failure": None}
            ]
            assert not driver.contacts and not accesses
            response = await client.get("/api/monitoring/database-metrics", params={"source": KEY})
            body = response.json()
            assert (
                response.status_code == 200
                and body["complete"]
                and response.headers["cache-control"] == "no-store"
            )
            assert body["source_ref"] == KEY and accesses == [KEY]
            assert len(driver.contacts) == 1 and driver.contacts[0]["password"] == SECRET
            assert len(portal.calls) == count
            hit = next(metric for metric in body["metrics"] if metric["name"] == "cache_blocks_hit")
            assert hit["value"] == MAX_COUNTER and hit["exact_value"] == str(MAX_COUNTER)
            assert all(
                value not in response.text + catalog.text + caplog.text
                for value in (SECRET, PRIVATE, "private-db.example", "synthetic-token")
            )

    asyncio.run(run())


@pytest.mark.parametrize(
    "params",
    [
        {"source": "postgresql://user:private-pass@host/db"},
        {"source": "../private"},
        {"source": KEY, "sql": "SELECT PRIVATE_SENTINEL"},
        {"source": KEY, "dsn": "PRIVATE_SENTINEL"},
        {"source": KEY, "portal_token": "PRIVATE_SENTINEL"},
        [("source", KEY), ("source", "private-other")],
        {},
    ],
)
def test_database_api_input_only_accepts_one_configured_alias_and_never_echoes_values(portal, params):
    async def run():
        async with database_console() as (app, runtime, driver, accesses), browser(app) as client:
            await sign_in(client)
            count = len(portal.calls)
            response = await client.get("/api/monitoring/database-metrics", params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert not accesses and not driver.contacts and len(portal.calls) == count
            assert "PRIVATE_SENTINEL" not in response.text and "private-pass" not in response.text

    asyncio.run(run())


def test_ungranted_unknown_alias_does_not_reveal_source_configuration(portal):
    async def run():
        async with database_console() as (app, runtime, driver, accesses), browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/database-metrics", params={"source": "unknown"})
            assert response.status_code == 403 and response.json()["code"] == "DATABASE_READ_DENIED"
            assert not accesses and not driver.contacts and "unknown" not in response.text

    asyncio.run(run())


@pytest.mark.parametrize(
    "engine,connected,code",
    [
        ("postgresql", False, "NOT_CONFIGURED"),
        ("sqlserver", True, "DRIVER_NOT_CONFIGURED"),
        ("oracle", True, "DRIVER_NOT_CONFIGURED"),
    ],
)
def test_granted_source_without_connection_or_optional_transport_has_setup_state(
    portal, engine, connected, code
):
    async def run():
        async with (
            database_console(sources=[source(engine, connected)]) as (app, runtime, driver, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            catalog = await client.get("/api/monitoring/database-sources")
            assert catalog.json()["sources"][0]["availability"] == "setup_required"
            assert catalog.json()["sources"][0]["failure"] == code
            response = await client.get("/api/monitoring/database-metrics", params={"source": KEY})
            assert response.status_code == 200 and response.json()["availability"] == "setup_required"
            assert response.json()["failure"] == code and not response.json()["complete"]
            assert not driver.contacts

    asyncio.run(run())


def test_api_driver_privilege_failure_remains_safe_setup_unknown(portal):
    driver = PostgresFixture(
        preflight=[dict(version=170000, can_read_all=False, track_activities=True, track_counts=True)]
    )

    async def run():
        async with (
            database_console(driver=driver) as (app, runtime, fixture, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/database-metrics", params={"source": KEY})
            assert response.status_code == 200 and response.json()["failure"] == "PRIVILEGES_REQUIRED"
            assert response.json()["availability"] == "setup_required" and response.json()["metrics"] == []

    asyncio.run(run())


def test_api_driver_failure_does_not_echo_internal_secret_or_sql(portal, caplog):
    async def run():
        async with (
            database_console(driver=PostgresFixture(failure=RuntimeError(SECRET + PRIVATE))) as (
                app,
                runtime,
                driver,
                accesses,
            ),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/database-metrics", params={"source": KEY})
            assert response.status_code == 200 and response.json()["failure"] == "CONNECTION_FAILED"
            assert SECRET not in response.text + caplog.text and PRIVATE not in response.text + caplog.text

    asyncio.run(run())


@pytest.mark.parametrize("expiry", ["signout", "expired"])
def test_api_withholds_metrics_when_current_session_ends_during_database_read(portal, expiry):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()

        class HeldDriver(PostgresFixture):
            async def fetch(self, sql, *, timeout):
                if "pg_stat_database" in sql:
                    arrived.set()
                    await release.wait()
                return await super().fetch(sql, timeout=timeout)

        async with (
            database_console(driver=HeldDriver()) as (app, runtime, driver, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            pending = asyncio.create_task(
                client.get("/api/monitoring/database-metrics", params={"source": KEY})
            )
            await arrived.wait()
            if expiry == "signout":
                await sign_out(client)
            else:
                for record in app.state.auth_service._store._records.values():
                    if record.state == "authenticated":
                        app.state.auth_service._store.expire(record.key)
            release.set()
            response = await pending
            assert response.status_code == 401 and "metrics" not in response.text and driver.closed

    asyncio.run(run())


def test_settings_default_denies_all_and_loads_separate_backend_json_configuration(monkeypatch):
    import json

    monkeypatch.delenv("CONSOLE_DATABASE_METRIC_SOURCES", raising=False)
    monkeypatch.delenv("CONSOLE_DATABASE_METRIC_READ_GRANTS", raising=False)
    empty = Settings(_env_file=None)
    assert empty.database_metric_sources == [] and empty.database_metric_read_grants == []
    monkeypatch.setenv("CONSOLE_DATABASE_METRIC_SOURCES", json.dumps([source()]))
    monkeypatch.setenv(
        "CONSOLE_DATABASE_METRIC_READ_GRANTS", json.dumps([grant(portal="https://EXAMPLE.test:443/portal/")])
    )
    configured = Settings(_env_file=None)
    assert configured.database_metric_sources[0].connection.password.get_secret_value() == SECRET
    assert configured.database_metric_read_grants[0].portal_url == PORTAL
    assert "database_metric_sources" not in configured.model_dump()
    assert SECRET not in str(configured) + configured.model_dump_json()


@pytest.mark.parametrize(
    "sources,grants",
    [
        ([source(), source()], [grant()]),
        ([source()], [grant(), grant()]),
        ([], [grant()]),
        ([{**source(), "connection": {**source()["connection"], "engine": "oracle"}}], [grant()]),
        ([source()], [{**grant(), "portal_url": "https://user:PRIVATE_SENTINEL@example.test/portal"}]),
        ([source()], [{**grant(), "username": "alice\nPRIVATE_SENTINEL"}]),
        ([source()] * 17, []),
        ([source()], [grant()] * 257),
    ],
)
def test_settings_reject_duplicate_unconfigured_mismatched_or_unbounded_grants_privately(sources, grants):
    with pytest.raises(ValidationError) as caught:
        settings(database_metric_sources=sources, database_metric_read_grants=grants)
    assert (
        SECRET not in str(caught.value)
        and PRIVATE not in str(caught.value)
        and "PRIVATE_SENTINEL" not in str(caught.value)
    )


def test_runtime_actor_canonicalizes_portal_but_preserves_username_case():
    assert DatabaseMetricRuntime.actor("https://EXAMPLE.test:443/portal/", "Alice").portal == PORTAL
    assert DatabaseMetricRuntime.actor(PORTAL, "Alice").username == "Alice"
