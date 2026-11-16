"""Fixed synthetic native POSTs joined to real durable dispatch/storage/session boundaries."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.clients.sharing import PortalAuthenticationError
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_baseline import LogDebugBaseline
from app.monitoring.logs.log_debug_writer import NativeLogDebugWriter
from app.operations.policy import OperationsError
from app.storage.database import StorageUnavailable
from app.storage.schema import log_debug_events as events
from tests.test_inventory_client import PORTAL_TOKEN, SERVER_TOKEN, Session, Upstream, inventory
from tests.test_log_debug_storage import ALICE, DIRECTORY, SESSION, counts, inspection, runtime

ADMIN = TrustedTarget("https://gis.example/server/admin")


@asynccontextmanager
async def environment(storage, source="Portal", respond=None, gate=None):
    async with runtime(storage) as (database, store, clock):
        capture = inspection(source)
        preview = await store.create_preview(ALICE, SESSION, capture, confirm=lambda: None)
        await store.reserve(ALICE, preview.id, SESSION, capture, confirm=lambda: None)
        session = Session()

        async def reply(request):
            # Real intent and audit have committed before the native peer receives bytes.
            assert await counts(database) == (1, 1, 2)
            if respond is not None:
                result = respond(request, session)
                return await result if asyncio.iscoroutine(result) else result
            return httpx.Response(200, json={"status": "success", "settings": {"logDir": DIRECTORY}})

        upstream = Upstream(reply)
        async with inventory(upstream, session, gate=gate) as (client, recorder):
            writer = NativeLogDebugWriter(client, store, ALICE, SESSION, session.lease.confirm, clock=clock)
            options = (
                {} if source == "Portal" else {"server_admin": ADMIN, "server_token": SecretStr(SERVER_TOKEN)}
            )
            yield database, store, capture, preview, session, upstream, writer, options, recorder, client


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_fixed_fine_post_preserves_settings_body_credentials_and_durable_recheck(
    isolated_operation_storage, source
):
    async def run():
        async with environment(isolated_operation_storage, source) as (
            database,
            store,
            capture,
            preview,
            session,
            upstream,
            writer,
            options,
            recorder,
            _,
        ):
            result = await writer.apply(preview.id, capture, **options)
            assert result.outcome == "reported" and result.http_status == 200
            assert all(
                value not in result.model_dump_json() for value in (DIRECTORY, PORTAL_TOKEN, SERVER_TOKEN)
            )
            assert len(upstream.requests) == 1 and session.live
            request = upstream.requests[0]
            expected = (
                "https://portal.example/portal/portaladmin/logs/settings/edit"
                if source == "Portal"
                else ADMIN.endpoint("logs", "settings", "edit")
            )
            assert request.method == "POST" and str(request.url) == expected
            fields = parse_qs(request.content.decode())
            assert fields == {
                "f": ["json"],
                "token": [PORTAL_TOKEN if source == "Portal" else SERVER_TOKEN],
                "logLevel": ["FINE"],
                "logDir": [DIRECTORY],
                "maxLogFileAge": ["0"],
                **({"maxErrorReportsCount": ["0"]} if source != "Portal" else {}),
            }
            assert "x-esri-authorization" not in request.headers and request.headers.get("cookie", "") == ""
            assert recorder.steps[0].span.endpoint == (
                "portaladmin/logs/settings/edit" if source == "Portal" else "serveradmin/logs/settings/edit"
            )
            assert await counts(database) == (1, 1, 3)
            assert (await store.owned(ALICE, preview.id, confirm=lambda: None)).state == "needs_recheck"
            with pytest.raises(OperationsError):
                await writer.apply(preview.id, capture, **options)
            assert len(upstream.requests) == 1  # No native replay or blind retry.

    asyncio.run(run())


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"status": "error", "code": 403, "messages": [DIRECTORY]}),
        httpx.Response(200, json={"error": {"code": 500, "message": DIRECTORY}}),
        httpx.Response(200, json={"status": "SUCCESS"}),
        httpx.Response(200, json={"success": True}),
        httpx.Response(200, content=b"not json"),
        httpx.Response(302, headers={"location": "https://attacker.example/steal"}),
        httpx.Response(500, content=DIRECTORY.encode()),
    ],
)
def test_failed_or_ambiguous_native_response_requires_recheck_without_retry_or_private_error(
    isolated_operation_storage, response
):
    async def run():
        async with environment(isolated_operation_storage, respond=lambda *_: response) as (
            database,
            store,
            capture,
            preview,
            _,
            upstream,
            writer,
            _,
            _,
            _,
        ):
            with pytest.raises(OperationsError) as error:
                await writer.apply(preview.id, capture)
            assert error.value.code == "LOG_DEBUG_WRITE_RECHECK_REQUIRED"
            assert DIRECTORY not in str(error.value) and "retry" not in str(error.value)
            assert len(upstream.requests) == 1 and await counts(database) == (1, 1, 3)
            assert (await store.owned(ALICE, preview.id, confirm=lambda: None)).state == "needs_recheck"
            async with database.transaction() as sql:
                stages = (await sql.execute(select(events.c.stage))).scalars().all()
                assert "unknown" in stages

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_rejected_native_credential_only_expires_its_own_portal_session(isolated_operation_storage, source):
    async def run():
        response = httpx.Response(200, json={"error": {"code": 498, "message": DIRECTORY}})
        async with environment(isolated_operation_storage, source, respond=lambda *_: response) as (
            database,
            _,
            capture,
            preview,
            session,
            upstream,
            writer,
            options,
            _,
            _,
        ):
            with pytest.raises(PortalAuthenticationError if source == "Portal" else OperationsError):
                await writer.apply(preview.id, capture, **options)
            assert session.live == (source != "Portal")
            assert len(upstream.requests) == 1 and await counts(database) == (1, 1, 3)

    asyncio.run(run())


def test_signout_after_committed_intent_prevents_send_and_records_uncertainty(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage) as (
            database,
            store,
            capture,
            preview,
            session,
            upstream,
            writer,
            _,
            _,
            _,
        ):
            original = store.begin_dispatch

            async def ended(*args, **kwargs):
                receipt = await original(*args, **kwargs)
                session.sign_out()
                return receipt

            store.begin_dispatch = ended
            with pytest.raises(PortalAuthenticationError):
                await writer.apply(preview.id, capture)
            assert upstream.requests == [] and await counts(database) == (1, 1, 3)

    asyncio.run(run())


def test_late_success_after_signout_is_withheld_and_recovery_still_persists(isolated_operation_storage):
    async def run():
        def ended(request, session):
            session.sign_out()
            return httpx.Response(200, json={"status": "success"})

        async with environment(isolated_operation_storage, respond=ended) as (
            database,
            _,
            capture,
            preview,
            _,
            upstream,
            writer,
            _,
            _,
            _,
        ):
            with pytest.raises(PortalAuthenticationError):
                await writer.apply(preview.id, capture)
            assert len(upstream.requests) == 1 and await counts(database) == (1, 1, 3)

    asyncio.run(run())


def test_expiry_during_shared_admission_never_commits_intent_or_sends(isolated_operation_storage):
    async def run():
        gate = asyncio.Semaphore(1)
        async with environment(isolated_operation_storage, gate=gate) as (
            database,
            _,
            capture,
            preview,
            session,
            upstream,
            writer,
            _,
            _,
            client,
        ):
            waiting = asyncio.Event()
            original = client._session.confirm

            def announced():
                waiting.set()
                original()

            client._session.confirm = announced
            await gate.acquire()
            task = asyncio.create_task(writer.apply(preview.id, capture))
            try:
                async with asyncio.timeout(5):
                    await waiting.wait()
                session.expire()
                gate.release()
                with pytest.raises(PortalAuthenticationError):
                    await task
                assert upstream.requests == [] and await counts(database) == (1, 1, 1)
            finally:
                if gate.locked():
                    gate.release()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_cancelled_native_exchange_is_not_shielded_and_keeps_recheck_obligation(isolated_operation_storage):
    async def run():
        entered = asyncio.Event()

        async def held(*_):
            entered.set()
            await asyncio.Event().wait()

        async with environment(isolated_operation_storage, respond=held) as (
            database,
            store,
            capture,
            preview,
            _,
            upstream,
            writer,
            _,
            _,
            _,
        ):
            task = asyncio.create_task(writer.apply(preview.id, capture))
            try:
                async with asyncio.timeout(5):
                    await entered.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert len(upstream.requests) == 1 and await counts(database) == (1, 1, 3)
                assert (await store.owned(ALICE, preview.id, confirm=lambda: None)).state == "needs_recheck"
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_physical_target_mismatch_or_portal_token_to_server_refuses_before_intent(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage, "hosting") as (
            database,
            _,
            capture,
            preview,
            _,
            upstream,
            writer,
            options,
            _,
            _,
        ):
            with pytest.raises(OperationsError):
                await writer.apply(
                    preview.id,
                    capture,
                    **{**options, "server_admin": TrustedTarget("https://other.example/admin")},
                )
            with pytest.raises(ValueError):
                await writer.apply(
                    preview.id, capture, **{**options, "server_token": SecretStr(PORTAL_TOKEN)}
                )
            assert upstream.requests == [] and await counts(database) == (1, 1, 1)

    asyncio.run(run())


@pytest.mark.parametrize("invalid", [{"token": "override"}, {"f": "html"}, {"arbitrary": "field"}])
def test_fixed_transport_refuses_reserved_or_unknown_form_overrides(isolated_operation_storage, invalid):
    async def run():
        async with environment(isolated_operation_storage) as (
            _,
            _,
            capture,
            _,
            _,
            upstream,
            _,
            _,
            _,
            client,
        ):

            async def begin():
                pytest.fail("Invalid native form reached admission.")

            with pytest.raises(ValueError):
                await client.portal_log_settings_edit(
                    {**capture.baseline.native_fields("FINE"), **invalid}, before_dispatch=begin
                )
            with pytest.raises(ValueError):
                await client.portal_log_settings_edit(
                    capture.baseline.native_fields("FINE"), before_dispatch=None
                )
            assert upstream.requests == []

    asyncio.run(run())


def test_failed_intent_storage_does_not_send_native_request(isolated_operation_storage):
    async def run():
        async with environment(isolated_operation_storage) as (
            database,
            _,
            capture,
            preview,
            _,
            upstream,
            writer,
            _,
            _,
            _,
        ):
            async with database._engine.begin() as connection:
                await connection.exec_driver_sql(
                    "CREATE TRIGGER refuse_intent BEFORE INSERT ON log_debug_events BEGIN SELECT RAISE(ABORT, 'synthetic refusal'); END"
                )
            with pytest.raises(StorageUnavailable):
                await writer.apply(preview.id, capture)
            assert upstream.requests == []
            assert await database.open() and await counts(database) == (1, 1, 1)

    asyncio.run(run())


def test_late_remote_apply_after_cancel_and_baseline_get_keeps_recovery_owned(isolated_operation_storage):
    async def run():
        entered, finish = asyncio.Event(), asyncio.Event()
        native = {"logLevel": "OFF", "logDir": DIRECTORY, "maxLogFileAge": 0}
        remote = None

        async def delayed(*_):
            nonlocal remote

            async def complete_remote_request():
                entered.set()
                await finish.wait()
                native["logLevel"] = "FINE"

            # A separately owned synthetic server operation survives cancellation of its HTTP client.
            remote = asyncio.create_task(complete_remote_request())
            await entered.wait()
            await asyncio.Event().wait()

        async with environment(isolated_operation_storage, respond=delayed) as (
            database,
            store,
            capture,
            preview,
            _,
            upstream,
            writer,
            _,
            _,
            client,
        ):
            task = asyncio.create_task(writer.apply(preview.id, capture))
            try:
                async with asyncio.timeout(5):
                    await entered.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                record = await store.owned(ALICE, preview.id, confirm=lambda: None)

                def settings(request):
                    assert request.method == "GET" and request.url.path == "/portal/portaladmin/logs/settings"
                    return httpx.Response(200, json={"settings": native.copy()})

                upstream._respond = settings

                async def fresh():
                    writer._clock.at += timedelta(seconds=1)
                    response = await client.portal_read(
                        ("portaladmin", "logs", "settings"), "portaladmin/logs/settings"
                    )
                    return replace(
                        capture,
                        baseline=LogDebugBaseline.from_native("Portal", response.body["settings"]),
                        checked_at=writer._clock.now(),
                    )

                original = await store.reconcile(
                    ALICE, preview.id, record.version, await fresh(), confirm=lambda: None
                )
                assert original.record.state == "needs_recheck" and await counts(database) == (1, 1, 4)
                finish.set()
                async with asyncio.timeout(5):
                    await remote
                late = await store.reconcile(
                    ALICE, preview.id, original.record.version, await fresh(), confirm=lambda: None
                )
                assert late.record.state == "active" and not late.comparison.dispatch_settled
                assert await counts(database) == (1, 1, 5)
                assert [request.method for request in upstream.requests] == ["POST", "GET", "GET"]
            finally:
                finish.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                if remote is not None:
                    if not remote.done():
                        remote.cancel()
                    await asyncio.gather(remote, return_exceptions=True)

    asyncio.run(run())
