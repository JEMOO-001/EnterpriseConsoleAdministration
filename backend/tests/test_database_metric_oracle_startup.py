"""Actual Windows creation-phase ownership behind the Oracle transport; synthetic peer only."""

import asyncio
import os
import time

import pytest

from app.monitoring.hosts.oracle_transport import OracleReadFailed
from app.monitoring.native_worker_spawn import STARTUP_UNCONFIRMED, NativeWorkerSpawnUnconfirmed
from tests.test_database_metric_oracle_transport import settings, supervisor
from tests.test_database_metric_oracle_transport import spawned as spawned


@pytest.mark.skipif(os.name != "nt", reason="Actual Windows asynchronous child pipe setup.")
@pytest.mark.parametrize("cancel", [False, True])
def test_oracle_stalled_creation_stops_caller_without_credentials_and_reaps_late_child(
    monkeypatch, caplog, spawned, cancel
):
    async def scenario():
        loop = asyncio.get_running_loop()
        entered, release = asyncio.Event(), asyncio.Event()
        original_pipe = loop.connect_write_pipe
        original_write = asyncio.StreamWriter.write
        entries, writes = [], []

        async def gated_pipe(*args, **kwargs):
            entries.append(1)
            entered.set()
            await release.wait()
            return await original_pipe(*args, **kwargs)

        def capture_write(writer, data):
            writes.append(data)
            return original_write(writer, data)

        monkeypatch.setattr(loop, "connect_write_pipe", gated_pipe)
        monkeypatch.setattr(asyncio.StreamWriter, "write", capture_write)
        transport = supervisor(START_SECONDS=0.2)

        async def inspect():
            async with transport(settings()):
                pytest.fail("Stalled creation cannot admit credentials.")

        inspection = asyncio.create_task(inspect())
        try:
            await asyncio.wait_for(entered.wait(), 3)
            began = time.monotonic()
            if cancel:
                inspection.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(inspection, 0.6)
            else:
                with pytest.raises(NativeWorkerSpawnUnconfirmed):
                    await asyncio.wait_for(inspection, 0.6)
            assert time.monotonic() - began < 0.6
            assert not writes and not spawned
            with pytest.raises(NativeWorkerSpawnUnconfirmed):
                async with transport(settings()):
                    pytest.fail("Unconfirmed creation must refuse additional children.")
            assert len(entries) == 1 and STARTUP_UNCONFIRMED in caplog.text
        finally:
            release.set()
            async with asyncio.timeout(3):
                while not spawned:
                    await asyncio.sleep(0.01)
                for _, _, process in spawned:
                    await process.wait()
                while transport._starter.pending_cleanup:
                    await asyncio.sleep(0.01)
            if not inspection.done():
                inspection.cancel()
            try:
                await inspection
            except (asyncio.CancelledError, NativeWorkerSpawnUnconfirmed):
                pass
        assert len(spawned) == 1
        assert spawned[0][2].returncode is not None and spawned[0][2].returncode != 0
        assert not writes and not transport._starter.quarantined
        assert transport._starter.unconfirmed_processes == 0

    asyncio.run(scenario())


def test_oracle_integer_readiness_cannot_admit_credentials(spawned, monkeypatch):
    writes, original = [], asyncio.StreamWriter.write

    def capture(writer, data):
        writes.append(data)
        return original(writer, data)

    monkeypatch.setattr(asyncio.StreamWriter, "write", capture)

    async def scenario():
        transport = supervisor(worker="tests.test_database_metric_sqlserver_worker:invalid_ready_main")
        with pytest.raises(OracleReadFailed):
            async with transport(settings()):
                pytest.fail("An integer is not the fixed boolean readiness message.")
        assert not writes
        assert len(spawned) == 1 and spawned[0][2].returncode is not None

    asyncio.run(scenario())
