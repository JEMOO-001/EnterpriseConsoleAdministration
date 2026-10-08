"""The actual gateway inspector with synthetic DNS/socket boundaries; no live host or port scanning."""

import asyncio
import ssl
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from app.inventory.collector import CollectorCredential
from app.inventory.gateways import GatewayInspector
from app.inventory.registry import InventoryTarget
from app.operations.catalog import ErrorClass
from tests.test_inventory_client import Recorder

TARGET = InventoryTarget(
    key="gateway", kind="gateway", label="Gateway fixture", public_url="https://gateway.test:8443/portal"
)


class Connection:
    def version(self):
        return "TLSv1.3"

    def getpeercert(self):
        return {"notBefore": "Jan 01 00:00:00 2026 GMT", "notAfter": "Jan 01 00:00:00 2030 GMT"}


class Writer:
    def __init__(self):
        self.closed = False

    def get_extra_info(self, name):
        assert name == "ssl_object"
        return Connection()

    def close(self):
        self.closed = True

    async def wait_closed(self):
        assert self.closed


@pytest.mark.parametrize("failure", [None, "dns", "tls", "connection"])
def test_gateway_scope_verifies_tls_and_records_failure_before_span_close(monkeypatch, failure):
    async def run():
        calls = []

        async def resolve(host, port, **options):
            calls.append(("DNS", host, port))
            if failure == "dns":
                raise OSError("private-upstream-sentinel")
            return [(2, 1, 6, "", ("192.0.2.1", port))]

        writer = Writer()

        async def connect(host, port, **options):
            calls.append(("TLS", host, port))
            assert options["server_hostname"] == "gateway.test"
            assert options["ssl"].check_hostname and options["ssl"].verify_mode == ssl.CERT_REQUIRED
            if failure == "tls":
                raise ssl.SSLCertVerificationError("private-upstream-sentinel")
            if failure == "connection":
                raise OSError("private-upstream-sentinel")
            return object(), writer

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
        monkeypatch.setattr("app.inventory.gateways.asyncio.open_connection", connect)
        gate = asyncio.Semaphore(1)
        recorder = Recorder(gate)
        credential = CollectorCredential(
            SecretStr("synthetic-unused"), datetime.now(UTC) + timedelta(hours=1)
        )
        admitted = []
        resource = await GatewayInspector(ssl.create_default_context(), gate, credential, recorder).inspect(
            TARGET, admit=lambda: admitted.append(True)
        )
        assert len(admitted) == len(recorder.steps) == (1 if failure == "dns" else 2)
        assert not gate.locked()
        assert "private-upstream-sentinel" not in resource.model_dump_json()
        if failure == "dns":
            assert calls == [("DNS", "gateway.test", 8443)]
            assert resource.observations[0].health == "down"
            assert recorder.steps[0].classified == ErrorClass.NETWORK
        else:
            assert calls == [("DNS", "gateway.test", 8443), ("TLS", "gateway.test", 8443)]
            assert resource.observations[0].health == "healthy"
            assert (
                resource.observations[1].health
                == {None: "healthy", "tls": "degraded", "connection": "down"}[failure]
            )
            assert (
                recorder.steps[1].classified
                == {None: None, "tls": ErrorClass.TLS, "connection": ErrorClass.NETWORK}[failure]
            )
        assert writer.closed == (failure is None)
        assert resource.facts["Application/IIS health"].startswith("Unknown")

    asyncio.run(run())


def test_gateway_inspector_refuses_unverified_tls_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with pytest.raises(ValueError):
        GatewayInspector(context, asyncio.Semaphore(1), None)
