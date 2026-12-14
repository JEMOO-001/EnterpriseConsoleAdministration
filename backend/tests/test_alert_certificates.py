"""Storage-only historical certificate evidence through synthetic jobs and real snapshots."""

import asyncio
import json
from copy import deepcopy
from datetime import timedelta

import pytest
from sqlalchemy import delete, insert, select, update

from app.alerts.rules.certificate_store import CertificateEvidenceRepository
from app.inventory.gateway_certificate import certificate_evidence
from app.inventory.models import InventoryJobResult, InventoryReport, InventoryResource, Observation
from app.inventory.snapshots import SnapshotService
from app.operations.records import Actor, new_id
from app.storage.schema import inventory_snapshots, jobs
from tests.operations_support import (
    COOKIE,
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    route_outbound,
    sign_in,
    sign_out,
)


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


def openssl_time(value):
    month = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[
        value.month - 1
    ]
    return f"{month} {value.day:2d} {value:%H:%M:%S %Y} GMT"


def gateway(now, days=6, target="edge"):
    # Real production expiry projection over a synthetic previously verified handshake.
    now = now.replace(microsecond=0)
    facts, expiry = certificate_evidence(
        {
            "notBefore": openssl_time(now - timedelta(days=1)),
            "notAfter": openssl_time(now + timedelta(days=days)),
        },
        now,
    )
    return InventoryResource(
        key="gateway:" + target,
        category="gateways",
        target=target,
        name="private-name-marker",
        facts={**facts, "Configured base": "https://secret-marker.invalid/private"},
        observations=[
            Observation(
                source="network/configured-gateway/tls",
                checked_at=now,
                health="healthy",
                message="private-message-marker",
            ),
            expiry,
        ],
    )


async def seed(app, resources=None):
    clock = ManualClock()
    app.state.operations.alerts.clock = clock
    now = clock.now().replace(microsecond=0)
    actor = Actor.of(PORTAL, "alice")
    report = InventoryReport(
        actor="alice",
        portal_url=PORTAL,
        checked_at=now - timedelta(seconds=1),
        duration_ms=1000,
        resources=resources or [gateway(now)],
        catalogs=[],
        limited=False,
        request_count=2,
        scope="private-scope-marker",
        limitations=[],
    )
    saved = await SnapshotService(app.state.operations.database, clock=clock).save(actor, report)
    identifier = new_id()
    result = InventoryJobResult(
        snapshot_id=saved.id,
        checked_at=saved.checked_at,
        resources=len(saved.resources),
        limited=False,
        request_count=2,
    )
    async with app.state.operations.database.transaction() as session:
        await session.execute(
            insert(jobs).values(
                id=identifier,
                kind="enterprise_inventory",
                portal=actor.portal,
                actor_key=actor.key,
                actor=actor.username,
                status="succeeded",
                created_at=now - timedelta(seconds=3),
                started_at=now - timedelta(seconds=2),
                finished_at=now,
                updated_at=now,
                attempt=1,
                cancel_requested=False,
                message="private-job-marker",
                result=result.model_dump_json(),
            )
        )
    return identifier, saved, clock


def url(identifier, start=0):
    return f"/api/alerts/certificate-evidence/{identifier}?start={start}"


def test_exact_saved_link_private_projection_readonly_and_historical_not_recomputed(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            await sign_in(client)
            await sign_in(other, "bob")
            identifier, saved, clock = await seed(app)
            record = next(
                row
                for row in app.state.auth_service._store._records.values()
                if row.identity and row.identity.username == "alice"
            )
            last_seen, calls = record.last_seen, len(peer.calls)
            async with app.state.operations.database.transaction() as session:
                before = (
                    (await session.execute(select(jobs))).all(),
                    (await session.execute(select(inventory_snapshots))).all(),
                )
            response = await client.get(url(identifier))
            assert response.status_code == 200, response.text
            page = response.json()
            assert page["verified_snapshot"] and not page["limited"]
            assert page["snapshot_id"] == saved.id and page["examined"] == 1 and page["next_start"] == -1
            evidence = page["records"][0]
            assert set(evidence) == {"target", "observed_at", "valid_from", "valid_until", "band"}
            assert evidence["target"] == "edge" and evidence["band"] == "critical"
            assert all(
                marker not in response.text
                for marker in (
                    "secret-marker",
                    "private-name-marker",
                    "private-message-marker",
                    "private-job-marker",
                    "private-scope-marker",
                    "Configured base",
                )
            )
            clock.advance(7 * 86400)
            assert (await client.get(url(identifier))).json()["records"][0] == evidence
            assert record.last_seen == last_seen and len(peer.calls) == calls
            assert (await other.get(url(identifier))).status_code == 404
            async with app.state.operations.database.transaction() as session:
                after = (
                    (await session.execute(select(jobs))).all(),
                    (await session.execute(select(inventory_snapshots))).all(),
                )
            assert before == after

    asyncio.run(run())


def test_missing_foreign_expired_or_wrong_snapshot_never_substitutes_latest(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, saved, clock = await seed(app)
            await seed(app)  # A newer valid snapshot cannot repair the selected link.
            async with app.state.operations.database.transaction() as session:
                original = dict(
                    (
                        await session.execute(
                            select(inventory_snapshots).where(inventory_snapshots.c.id == saved.id)
                        )
                    )
                    .one()
                    ._mapping
                )
            for patch in (
                {"actor_key": "bob", "actor": "bob"},
                {"actor_key": "Alice", "actor": "Alice"},
                {"portal": "https://elsewhere.invalid/portal"},
                {"checked_at": clock.now() - timedelta(days=31)},
            ):
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(inventory_snapshots)
                        .where(inventory_snapshots.c.id == saved.id)
                        .values({**original, **patch})
                    )
                response = await client.get(url(identifier))
                assert response.status_code == 200 and response.json()["verified_snapshot"] is False
                assert response.json()["records"] == [] and response.json()["limited"]
            async with app.state.operations.database.transaction() as session:
                await session.execute(delete(inventory_snapshots).where(inventory_snapshots.c.id == saved.id))
            assert (await client.get(url(identifier))).json()["verified_snapshot"] is False

    asyncio.run(run())


def test_corrupt_original_header_and_strict_sizes_never_expose_raw_payload(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, saved, _ = await seed(app)
            original = saved.model_dump(mode="json")
            patches = [
                {"id": "f" * 32},
                {"actor": "bob"},
                {"portal_url": "https://foreign.invalid/portal"},
                {"checked_at": "2000-01-01T00:00:00Z"},
                {"request_count": True},
                {"limited": 0},
                {"resources": original["resources"] * 301},
            ]
            for patch in patches:
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(inventory_snapshots)
                        .where(inventory_snapshots.c.id == saved.id)
                        .values(report=json.dumps({**original, **patch}))
                    )
                response = await client.get(url(identifier))
                assert response.status_code == 200 and not response.json()["verified_snapshot"]
                assert response.json()["limited"] and response.json()["records"] == []
            for payload in ('{"id":"secret-marker","id":"again"}', '{"x":NaN}', "x" * (512 * 1024 + 1)):
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(inventory_snapshots)
                        .where(inventory_snapshots.c.id == saved.id)
                        .values(report=payload)
                    )
                response = await client.get(url(identifier))
                assert response.status_code == 200 and not response.json()["verified_snapshot"]
                assert "secret-marker" not in response.text

    asyncio.run(run())


def test_current_handshake_coherence_and_unknowns_preserve_independent_positive(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, saved, _ = await seed(app)
            original = saved.model_dump(mode="json")
            bad = original["resources"][0]
            variants = []
            for field, value in (
                ("health", "healthy"),
                ("failure", None),
                ("availability", "limited"),
                ("checked_at", "2999-01-01T00:00:00Z"),
            ):
                resource = deepcopy(bad)
                resource["observations"][1][field] = value
                variants.append(resource)
            resource = deepcopy(bad)
            resource["observations"].append(resource["observations"][1])
            variants.append(resource)
            resource = deepcopy(bad)
            resource["observations"][0]["health"] = "unknown"
            variants.append(resource)
            resource = deepcopy(bad)
            resource["facts"]["TLS valid until"] = "2026-01-01T00:00:00.0000001Z"
            variants.append(resource)
            resource = deepcopy(bad)
            resource["observations"] = []
            variants.append(resource)
            for resource in variants:
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(inventory_snapshots)
                        .where(inventory_snapshots.c.id == saved.id)
                        .values(report=json.dumps({**original, "resources": [resource]}))
                    )
                page = (await client.get(url(identifier))).json()
                assert page["verified_snapshot"] and page["limited"]
                assert not page["records"] or page["records"][0]["band"] == "unknown"

    asyncio.run(run())


def test_resource_position_pages_empty_next_and_300_resource_bound(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            clock = ManualClock()
            resources = [
                InventoryResource(
                    key=f"service:{i}",
                    category="services",
                    target="saved",
                    name="saved",
                    facts={},
                    observations=[],
                )
                for i in range(20)
            ]
            resources.append(gateway(clock.now()))
            identifier, _, _ = await seed(app, resources)
            first = (await client.get(url(identifier))).json()
            assert first["records"] == [] and first["examined"] == 20 and first["next_start"] == 20
            assert not first["limited"]
            last = (await client.get(url(identifier, 20))).json()
            assert len(last["records"]) == 1 and last["examined"] == 1 and last["next_start"] == -1
            identifier, _, clock = await seed(
                app, [gateway(clock.now(), target=f"edge{i}") for i in range(300)]
            )
            page = (await client.get(url(identifier, 280))).json()
            assert page["verified_snapshot"] and page["examined"] == len(page["records"]) == 20
            assert page["next_start"] == -1 and not page["limited"]
            for suffix in ("?start=1", "?start=300", "?start=-20", "?start=0&start=20", "?other=1"):
                assert (await client.get(url(identifier).split("?")[0] + suffix)).status_code in (400, 422)
            assert (await client.get(url("bad"))).status_code == 404

    asyncio.run(run())


def test_unusable_job_outcome_and_final_read_revocation(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, saved, _ = await seed(app)
            async with app.state.operations.database.transaction() as session:
                original = dict(
                    (await session.execute(select(jobs).where(jobs.c.id == identifier))).one()._mapping
                )
            for patch in (
                {"result": "secret-marker"},
                {"finished_at": None},
                {"finished_at": original["finished_at"] + timedelta(days=1)},
                {
                    "result": json.dumps(
                        {
                            "snapshot_id": saved.id,
                            "checked_at": saved.checked_at.isoformat(),
                            "resources": True,
                            "limited": False,
                            "request_count": 2,
                        }
                    )
                },
            ):
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(jobs).where(jobs.c.id == identifier).values({**original, **patch})
                    )
                response = await client.get(url(identifier))
                assert response.status_code == 200 and not response.json()["verified_snapshot"]
                assert "secret-marker" not in response.text
            async with app.state.operations.database.transaction() as session:
                await session.execute(update(jobs).where(jobs.c.id == identifier).values(original))
            entered, release = asyncio.Event(), asyncio.Event()
            method = CertificateEvidenceRepository.snapshot

            async def held(self, *args):
                result = await method(self, *args)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(CertificateEvidenceRepository, "snapshot", held)
            read = asyncio.create_task(client.get(url(identifier)))
            await entered.wait()
            await sign_out(client)
            release.set()
            assert (await read).status_code == 401
            client.cookies.set(COOKIE, "unknown-session", domain="127.0.0.1", path="/")
            assert (await client.get(url(identifier))).status_code == 401

    asyncio.run(run())


def test_saved_gateway_exact_thresholds_and_partial_evidence_keep_other_positive(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = ManualClock().now()
            identifier, saved, _ = await seed(
                app,
                [
                    gateway(now, 7, "week"),
                    gateway(now, 30, "month"),
                    gateway(now, 6, "unreadable"),
                ],
            )
            original = saved.model_dump(mode="json")
            original["resources"][2]["facts"]["TLS valid until"] = "Unknown"
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(inventory_snapshots)
                    .where(inventory_snapshots.c.id == saved.id)
                    .values(report=json.dumps(original))
                )
            response = await client.get(url(identifier))
            assert response.status_code == 200, response.text
            page = response.json()
            assert page["verified_snapshot"] and page["limited"] and page["examined"] == 3
            # An unreadable target stays visible as an unknown row (no dates) instead
            # of being dropped; the readable targets keep their exact bands.
            assert [(row["target"], row["band"]) for row in page["records"]] == [
                ("week", "warning"),
                ("month", "normal"),
                ("unreadable", "unknown"),
            ]
            assert page["records"][2]["valid_until"] is None
            assert "Unknown" not in response.text  # Raw fact text is withheld, not echoed.

    asyncio.run(run())


def test_saved_job_scope_state_and_exact_result_bounds_are_not_borrowed(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as anonymous:
            await sign_in(client)
            identifier, saved, _ = await seed(app)
            assert (await anonymous.get(url(identifier))).status_code == 403
            async with app.state.operations.database.transaction() as session:
                original = dict(
                    (await session.execute(select(jobs).where(jobs.c.id == identifier))).one()._mapping
                )
            for patch in (
                {"actor_key": "Alice", "actor": "Alice"},
                {"actor_key": "bob", "actor": "bob"},
                {"portal": "https://other.invalid/portal"},
                {"actor": "bob"},
                {"kind": "portal_health"},
                {"status": "failed"},
                {"status": "interrupted"},
            ):
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(jobs).where(jobs.c.id == identifier).values({**original, **patch})
                    )
                assert (await client.get(url(identifier))).status_code == 404
            result = json.loads(original["result"])
            for patch in (
                {"resources": 301},
                {"resources": 1.0},
                {"request_count": -1},
                {"request_count": 121},
                {"limited": 1},
                {"checked_at": saved.checked_at.isoformat().replace("+00:00", "1+00:00")},
            ):
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(jobs)
                        .where(jobs.c.id == identifier)
                        .values({**original, "result": json.dumps({**result, **patch})})
                    )
                page = (await client.get(url(identifier))).json()
                assert page["verified_snapshot"] is False and page["limited"] and page["records"] == []

    asyncio.run(run())
