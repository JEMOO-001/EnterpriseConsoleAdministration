"""Operations readiness: the API Explorer catalog, the deployment readiness report, and
configuration drift checks. Only outbound Portal HTTP is synthetic; the application, the
migrated storage, and the fingerprinting are the production code."""

import asyncio
import json
import re

import pytest

from app.content.sharing_permissions import ConfiguredGroupSharingGrant
from app.operations.catalog import Operation
from app.operations.config_drift import fingerprint
from tests.conftest import sqlite_url
from tests.operations_support import (
    PORTAL,
    FakePortal,
    browser,
    console,
    post,
    route_outbound,
    settings,
    sign_in,
    table,
)

READ_AUTH = "Signed-in read."
CHANGE_AUTH = "Signed-in change; configured origin and session CSRF token required."
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX32 = re.compile(r"[0-9a-f]{32}")


@pytest.fixture
def portal(monkeypatch) -> FakePortal:
    fake = FakePortal()
    route_outbound(monkeypatch, fake)
    return fake


def test_fingerprint_excludes_secret_values(tmp_path):
    """Different token and database URL values fingerprint identically; a scalar change does not."""
    assert fingerprint(settings(portal_token="first-token")) == fingerprint(
        settings(portal_token="second-token")
    )
    # The two database URLs must be real absolute paths: a Unix-only "/tmp/..."
    # literal is not absolute on Windows, and Settings rejects it.
    assert fingerprint(settings(database_url=sqlite_url(tmp_path / "first.sqlite3"))) == fingerprint(
        settings(database_url=sqlite_url(tmp_path / "second.sqlite3"))
    )
    assert fingerprint(settings()) != fingerprint(settings(health_cache_seconds=60))
    assert fingerprint(settings()) != fingerprint(settings(group_sharing_enabled=True))

    # A same-length grant substitution is a real change, not "unchanged": the
    # fingerprint hashes the grant contents, not just how many grants there are.
    def grant(group_id: str) -> ConfiguredGroupSharingGrant:
        return ConfiguredGroupSharingGrant(
            portal_url=PORTAL, username="alice", item_id="a" * 32, group_id=group_id, operation="share"
        )

    assert fingerprint(settings(group_sharing_grants=[grant("b" * 32)])) != fingerprint(
        settings(group_sharing_grants=[grant("c" * 32)])
    )
    assert fingerprint(settings(group_sharing_grants=[grant("b" * 32)])) == fingerprint(
        settings(group_sharing_grants=[grant("b" * 32)])
    )
    stored = json.dumps(fingerprint(settings(portal_token="first-token")))
    assert "first-token" not in stored
    assert all(HEX64.fullmatch(digest) for digest in fingerprint(settings()).values())


def test_catalog_lists_every_operation_with_route_and_auth(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return (await client.get("/api/operations/catalog")).json()

    catalog = asyncio.run(run())
    assert {entry["operation"] for entry in catalog["operations"]} == {
        operation.value for operation in Operation
    }
    by_operation = {entry["operation"]: entry for entry in catalog["operations"]}
    search = by_operation[Operation.CONTENT_SEARCH.value]
    assert search["methods"] == ["GET"]
    assert search["path"] == "/api/content"
    assert search["kind"] == "read"
    assert search["auth"] == READ_AUTH
    assert search["title"] == "Content search"
    preview = by_operation[Operation.GROUP_SHARING_PREVIEW.value]
    assert preview["kind"] == "mutation"
    assert preview["auth"] == CHANGE_AUTH
    assert preview["methods"] == ["POST"]
    assert preview["path"] == "/api/group-sharing/previews"
    apply = by_operation[Operation.GROUP_SHARING_APPLY.value]
    assert apply["methods"] == ["POST"]
    assert apply["path"] == "/api/group-sharing/requests/{identifier}/apply"
    log_debug = by_operation[Operation.LOG_DEBUG_APPLY.value]
    assert log_debug["methods"] == ["POST"]
    assert log_debug["path"] == "/api/monitoring/log-debug/{action_id}/apply"
    validation = by_operation[Operation.DATA_VALIDATION_APPLY.value]
    assert validation["methods"] == ["POST"]
    assert validation["path"] == "/api/inventory/data-validation/{action_id}/apply"
    health_job = by_operation[Operation.PORTAL_HEALTH.value]
    assert health_job["kind"] == "job"
    assert health_job["methods"] == ["POST"]
    assert health_job["path"] == "/api/jobs"
    assert health_job["auth"] == CHANGE_AUTH
    for entry in catalog["operations"]:
        assert entry["auth"] in (READ_AUTH, CHANGE_AUTH)
        if entry["kind"] != "job":
            assert entry["methods"] and entry["path"] is not None


def test_catalog_and_readiness_and_drift_require_sign_in(portal):
    async def run():
        async with console() as app, browser(app) as client:
            return [
                (await client.get("/api/operations/catalog")).status_code,
                (await client.get("/api/operations/readiness")).status_code,
                (await client.get("/api/operations/config-drift")).status_code,
                (await client.post("/api/operations/config-snapshots")).status_code,
            ]

    assert asyncio.run(run()) == [403, 403, 403, 403]


def test_readiness_keeps_unknown_portal_health_until_a_check_runs(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return (await client.get("/api/operations/readiness")).json()

    report = asyncio.run(run())
    checks = {check["id"]: check for check in report["checks"]}
    assert set(checks) == {"storage", "migrations", "worker", "configuration", "grants", "portal_health"}
    assert checks["storage"]["status"] == "pass"
    assert checks["migrations"]["status"] == "pass"
    assert "Schema revision" in checks["migrations"]["detail"]
    assert checks["configuration"]["status"] == "pass"
    assert "expected ArcGIS 11.4" in checks["configuration"]["detail"]
    # No write path is enabled and no write grant exists in the test console,
    # so the grants check warns instead of reporting a misleading pass.
    assert checks["grants"]["status"] == "warn"
    assert "0 exact grants" in checks["grants"]["detail"]
    assert checks["portal_health"]["status"] == "unknown"
    assert "No Portal health check" in checks["portal_health"]["detail"]
    # Unknown evidence keeps the overall report unknown instead of ready.
    assert report["overall"] == "unknown"


def test_readiness_grants_pass_when_a_write_is_configured(portal):
    async def run():
        grant = ConfiguredGroupSharingGrant(
            portal_url=PORTAL, username="alice", item_id="a" * 32, group_id="b" * 32, operation="share"
        )
        async with (
            console(
                group_sharing_enabled=True, group_sharing_read_only=False, group_sharing_grants=[grant]
            ) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            return (await client.get("/api/operations/readiness")).json()

    report = asyncio.run(run())
    checks = {check["id"]: check for check in report["checks"]}
    assert checks["grants"]["status"] == "pass"
    assert "1 exact grants" in checks["grants"]["detail"]


def test_readiness_reports_last_observed_portal_health(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            overview = await client.get("/api/health/overview?refresh=true")
            assert overview.status_code == 200
            return (await client.get("/api/operations/readiness")).json()

    report = asyncio.run(run())
    checks = {check["id"]: check for check in report["checks"]}
    assert checks["portal_health"]["status"] == "pass"
    assert "last observed healthy" in checks["portal_health"]["detail"]
    # The worker is disabled in tests, so the report is attention, not ready.
    assert report["overall"] == "attention"


def test_config_drift_no_snapshot_then_unchanged(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = (await client.get("/api/operations/config-drift")).json()
            created = await post(client, "/api/operations/config-snapshots")
            after = (await client.get("/api/operations/config-drift")).json()
            return before, created, after

    before, created, after = asyncio.run(run())
    assert before["status"] == "no_snapshot"
    assert before["snapshot_id"] is None
    assert before["changed_keys"] == []
    assert created.status_code == 201
    snapshot = created.json()
    assert HEX32.fullmatch(snapshot["id"])
    assert snapshot["actor"] == "alice"
    assert snapshot["key_count"] > 0
    assert after["status"] == "unchanged"
    assert after["snapshot_id"] == snapshot["id"]
    assert after["changed_keys"] == [] and after["added_keys"] == [] and after["removed_keys"] == []


def test_config_drift_is_private_to_the_recording_operator(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client, username="alice")
            await post(client, "/api/operations/config-snapshots")
            await sign_in(client, username="bob")
            return (await client.get("/api/operations/config-drift")).json()

    assert asyncio.run(run())["status"] == "no_snapshot"


def test_config_drift_names_changed_keys_without_values(portal, isolated_operation_storage):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            await post(client, "/api/operations/config-snapshots")
        async with console(health_cache_seconds=60) as app, browser(app) as client:
            await sign_in(client)
            return (await client.get("/api/operations/config-drift")).json()

    report = asyncio.run(run())
    assert report["status"] == "changed"
    assert report["changed_keys"] == ["health_cache_seconds"]
    assert report["added_keys"] == [] and report["removed_keys"] == []
    rows = table(isolated_operation_storage, "SELECT fingerprint FROM config_snapshots")
    assert len(rows) == 1
    stored = json.loads(rows[0][0])
    assert all(HEX64.fullmatch(digest) for digest in stored.values())
    assert "health_cache_seconds" in stored


def test_config_snapshot_requires_csrf(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            return (await client.post("/api/operations/config-snapshots")).status_code

    assert asyncio.run(run()) == 403


def test_config_snapshots_retain_at_most_ten(portal, isolated_operation_storage):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            for _ in range(11):
                response = await post(client, "/api/operations/config-snapshots")
                assert response.status_code == 201

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT COUNT(*) FROM config_snapshots") == [(10,)]
