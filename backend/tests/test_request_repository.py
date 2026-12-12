"""The generic request repository: one SQL shape for every claim/request table pair."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import insert

from app.alerts.notices.archive_request_store import ArchiveRequestRepository
from app.alerts.notices.maintenance_request_store import MaintenanceRequestRepository
from app.alerts.notices.notice_archive_store import NoticeArchiveRepository
from app.operations.records import Actor
from app.operations.request_repository import RequestRepository, proposal_witness
from app.storage.schema import alert_previews
from tests.operations_support import PORTAL, console

NOW = datetime(2026, 11, 15, tzinfo=UTC)
ALICE = Actor(PORTAL, "alice")


async def seed_preview(session, identifier):
    """Claims reference their preview row; the repository never creates it."""
    await session.execute(
        insert(alert_previews).values(
            id=identifier,
            portal=ALICE.portal,
            actor_key=ALICE.key,
            actor=ALICE.username,
            session_ref="f" * 64,
            kind="evaluation",
            created_at=NOW,
            expires_at=NOW,
            witness="0" * 64,
            payload="{}",
            result=None,
        )
    )


def proposal(identifier, family=None):
    values = {"id": identifier, "model_dump_json": lambda: '{"id": "%s"}' % identifier}
    if family is not None:
        values["family"] = family
    return SimpleNamespace(**values)


def test_generic_repository_claim_consume_save_record_and_page():
    async def run():
        async with console(worker_enabled=False) as app:
            async with app.state.operations.database.transaction() as session:
                repository = ArchiveRequestRepository()
                assert isinstance(repository, RequestRepository)
                item = proposal("a" * 32)
                await seed_preview(session, item.id)
                assert await repository.claim(session, ALICE, item.id) is None
                assert await repository.record(session, ALICE, item.id) is None
                assert await repository.available(session, ALICE) is True
                assert await repository.capacity(session, ALICE) is True
                await repository.consume(session, ALICE, item, NOW, proposal_witness(item))
                claim = await repository.claim(session, ALICE, item.id)
                assert claim is not None and claim.witness == proposal_witness(item)
                assert claim.requested_at == NOW
                await repository.save(session, ALICE, item, NOW)
                row = await repository.record(session, ALICE, item.id)
                assert row is not None and row.payload == '{"id": "%s"}' % item.id
                page = await repository.page(session, ALICE, 0)
                assert [row.id for row in page] == [item.id]
                assert await repository.page(session, ALICE, 1) == []

    asyncio.run(run())


def test_family_scoped_repository_keeps_families_apart():
    async def run():
        async with console(worker_enabled=False) as app:
            async with app.state.operations.database.transaction() as session:
                repository = MaintenanceRequestRepository()
                item = proposal("b" * 32, family="maintenance")
                await seed_preview(session, item.id)
                with pytest.raises(ValueError):
                    await repository.claim(session, ALICE, item.id)
                await repository.consume(
                    session, ALICE, item, NOW, proposal_witness(item, "maintenance"), family="maintenance"
                )
                assert await repository.claim(session, ALICE, item.id, family="maintenance") is not None
                assert await repository.claim(session, ALICE, item.id, family="job_maintenance") is None
                await repository.save(session, ALICE, item, NOW, family="maintenance")
                assert await repository.record(session, ALICE, item.id, family="maintenance") is not None
                assert await repository.record(session, ALICE, item.id, family="job_maintenance") is None
                assert [row.id for row in await repository.page(session, ALICE, 0, family="maintenance")] == [
                    item.id
                ]
                assert await repository.page(session, ALICE, 0, family="job_maintenance") == []

    asyncio.run(run())


def test_notice_archive_requests_carry_family_only_in_the_requests_table():
    async def run():
        async with console(worker_enabled=False) as app:
            async with app.state.operations.database.transaction() as session:
                repository = NoticeArchiveRepository()
                item = proposal("c" * 32, family="job")
                await seed_preview(session, item.id)
                await repository.consume(session, ALICE, item, NOW, proposal_witness(item))
                assert await repository.claim(session, ALICE, item.id) is not None
                assert await repository.request(session, ALICE, "job", item.id) is not None
                assert await repository.request(session, ALICE, "certificate", item.id) is None

    asyncio.run(run())


def test_proposal_witness_is_stable_and_family_scoped():
    item = proposal("d" * 32)
    assert proposal_witness(item) == proposal_witness(item)
    assert proposal_witness(item, "maintenance") != proposal_witness(item)
    assert proposal_witness(item, "maintenance") != proposal_witness(item, "job_maintenance")
