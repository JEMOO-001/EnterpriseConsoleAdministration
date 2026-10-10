"""Full ASGI cancellation at actual durable trace writes, before/after native reads."""

import asyncio

import pytest

from app.operations.trace_store import TraceRepository
from tests.operations_support import MAP, FakePortal, browser, console, route_outbound, sign_in, table


@pytest.fixture
def portal(monkeypatch):
    fake = FakePortal()
    route_outbound(monkeypatch, fake)
    return fake


@pytest.mark.parametrize("phase", ["trace_start", "step_start", "success_finish"])
def test_cancelled_route_drains_owned_trace_write_and_returns_no_result(
    portal, monkeypatch, isolated_operation_storage, phase
):
    method = {"trace_start": "start", "step_start": "add_steps", "success_finish": "finish"}[phase]
    original = getattr(TraceRepository, method)

    async def run():
        reached, release = asyncio.Event(), asyncio.Event()
        calls = 0

        async def hold(repository, *args, **kwargs):
            nonlocal calls
            result = await original(repository, *args, **kwargs)
            calls += 1
            if calls == 1:
                reached.set()
                await release.wait()
            return result

        monkeypatch.setattr(TraceRepository, method, hold)
        async with asyncio.timeout(15), console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            task = asyncio.create_task(client.get(f"/api/content/{MAP}"))
            try:
                await asyncio.wait_for(reached.wait(), 2)
                task.cancel()
                await asyncio.sleep(0)
                release.set()
                async with asyncio.timeout(3):
                    with pytest.raises(asyncio.CancelledError):
                        await task
                assert app.state.operations.database._engine.pool.checkedout() == 0
                assert app.state.connections._request_gate._value == 4
                if phase != "success_finish":
                    assert len(portal.calls) == before
                else:
                    assert len(portal.calls) == before + 2
                expected = (
                    ("succeeded", None, 2)
                    if phase == "success_finish"
                    else ("interrupted", "INTERRUPTED", int(phase == "step_start"))
                )
                assert table(
                    isolated_operation_storage, "SELECT status, error_class, step_count FROM traces"
                ) == [expected]
                if phase == "step_start":
                    assert table(
                        isolated_operation_storage, "SELECT status, error_class FROM trace_steps"
                    ) == [("interrupted", "INTERRUPTED")]
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                async with asyncio.timeout(3):
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
