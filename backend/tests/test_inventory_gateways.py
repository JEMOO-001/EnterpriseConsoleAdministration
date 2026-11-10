"""The actual gateway inspector with synthetic DNS/socket boundaries; no live host or port scanning."""

import asyncio
import ssl
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from app.clients.sharing import PortalAuthenticationError
from app.inventory.collector import CollectorCredential
from app.inventory.gateway_certificate import certificate_evidence, certificate_time
from app.inventory.gateways import CERTIFICATE_SOURCE, DNS_SOURCE, TLS_SOURCE, GatewayInspector
from app.inventory.registry import InventoryTarget
from app.operations.catalog import ErrorClass
from tests.operations_support import ManualClock
from tests.test_inventory_client import Recorder, Session

TARGET = InventoryTarget(
    key="gateway", kind="gateway", label="Gateway fixture", public_url="https://gateway.test:8443/portal"
)
START = datetime(2026, 10, 22, 12, 0, tzinfo=UTC)
SENTINEL = "private-upstream-sentinel"
VALID = {"notBefore": "Jan  1 00:00:00 2026 GMT", "notAfter": "Jan  1 00:00:00 2030 GMT"}
ROW = (2, 1, 6, "", ("192.0.2.1", 8443))


class Connection:
    def __init__(self, certificate=VALID, version="TLSv1.3"):
        self._certificate, self._version = certificate, version

    def version(self):
        return self._version

    def getpeercert(self):
        if isinstance(self._certificate, Exception):
            raise self._certificate
        return self._certificate


class Writer:
    def __init__(self, connection=None, on_close=None):
        self.closed = False
        self._connection = connection if connection is not None else Connection()
        self._on_close = on_close

    def get_extra_info(self, name):
        assert name == "ssl_object"
        return None if self._connection == "absent" else self._connection

    def close(self):
        self.closed = True

    async def wait_closed(self):
        assert self.closed
        if self._on_close:
            self._on_close()


def live_credential():
    return CollectorCredential(SecretStr("synthetic-unused"), datetime.now(UTC) + timedelta(hours=1))


class Inspection:
    """One real inspector run with recorded admits, retained rows, spans and DNS/TLS calls."""

    def __init__(self, monkeypatch, resolve=None, connect=None, *, gate=None, credential=None, clock=None):
        self.calls, self.admitted, self.retained = [], [], []
        self.gate = gate or asyncio.Semaphore(1)
        self.recorder = Recorder(self.gate)
        self.credential = credential or live_credential()
        self.clock = clock or ManualClock(START)
        self.writer = Writer()

        async def default_resolve(host, port, **options):
            return [ROW]

        async def default_connect(host, port, **options):
            return object(), self.writer

        async def resolving(host, port, **options):
            self.calls.append(("DNS", host, port))
            return await (resolve or default_resolve)(host, port, **options)

        async def connecting(host, port, **options):
            self.calls.append(("TLS", host, port))
            assert options["server_hostname"] == "gateway.test"
            assert options["ssl"].check_hostname and options["ssl"].verify_mode == ssl.CERT_REQUIRED
            return await (connect or default_connect)(host, port, **options)

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolving)
        monkeypatch.setattr("app.inventory.gateways.asyncio.open_connection", connecting)

    async def run(self):
        inspector = GatewayInspector(
            ssl.create_default_context(), self.gate, self.credential, self.recorder, self.clock
        )
        return await inspector.inspect(
            TARGET, admit=lambda: self.admitted.append(True), retain=self.retained.append
        )


@pytest.fixture
def bounds(monkeypatch):
    """The fixed 4s/8s/1s bounds, recorded as requested and scaled down for a fast synthetic run."""
    requested, real = [], asyncio.timeout

    def scaled(seconds):
        requested.append(seconds)
        return real(seconds / 100)

    monkeypatch.setattr("app.inventory.gateways.asyncio.timeout", scaled)
    return requested


# A failed resolution or connection means this check could not establish reachability. Earlier
# versions recorded it as Down; the specification's Unknown-versus-Down rule makes it Unknown.
# Certificate rejection and other handshake failures remain concrete degraded TLS evidence.
OUTCOMES = {
    None: ("healthy", None, None),
    "tls": ("degraded", "TLS_CERTIFICATE_REJECTED", ErrorClass.TLS),
    "handshake": ("degraded", "TLS_HANDSHAKE_FAILED", ErrorClass.TLS),
    "eof": ("unknown", "TLS_UNAVAILABLE", ErrorClass.TLS),
    "connection": ("unknown", "CONNECTION_UNAVAILABLE", ErrorClass.NETWORK),
    "timeout": ("unknown", "CONNECTION_UNAVAILABLE", ErrorClass.NETWORK),
}


@pytest.mark.parametrize("failure", ["dns", *OUTCOMES])
def test_gateway_scope_verifies_tls_and_records_failure_before_span_close(monkeypatch, bounds, failure):
    async def run():
        async def resolve(host, port, **options):
            if failure == "dns":
                raise OSError(SENTINEL)
            return [ROW]

        errors = {
            "tls": ssl.SSLCertVerificationError(SENTINEL),
            "handshake": ssl.SSLError(SENTINEL),
            "eof": ssl.SSLEOFError(SENTINEL),
            "connection": ConnectionRefusedError(SENTINEL),
            "timeout": TimeoutError(SENTINEL),
        }

        async def connect(host, port, **options):
            if failure in errors:
                raise errors[failure]
            return object(), inspection.writer

        inspection = Inspection(monkeypatch, resolve, connect)
        resource = await inspection.run()
        recorder = inspection.recorder
        # The certificate check is derived locally: never a third admit, span or connection.
        assert len(inspection.admitted) == len(recorder.steps) == (1 if failure == "dns" else 2)
        assert not inspection.gate.locked()
        assert SENTINEL not in resource.model_dump_json()
        assert inspection.retained == [resource]
        if failure == "dns":
            assert inspection.calls == [("DNS", "gateway.test", 8443)]
            [dns] = resource.observations
            assert (dns.health, dns.availability, dns.failure) == (
                "unknown",
                "unavailable",
                "DNS_UNAVAILABLE",
            )
            assert recorder.steps[0].classified == ErrorClass.NETWORK
            assert bounds == [4]
        else:
            health, code, classified = OUTCOMES[failure]
            assert inspection.calls == [("DNS", "gateway.test", 8443), ("TLS", "gateway.test", 8443)]
            dns, tls, expiry = resource.observations
            assert [o.source for o in resource.observations] == [DNS_SOURCE, TLS_SOURCE, CERTIFICATE_SOURCE]
            assert dns.health == "healthy"
            assert (tls.health, tls.failure) == (health, code)
            assert recorder.steps[1].classified == classified
            if failure is None:
                assert expiry.health == "healthy" and expiry.failure is None
                assert resource.facts["TLS valid until"] == "2030-01-01T00:00:00+00:00"
                assert resource.facts["TLS protocol"] == "TLSv1.3"
                assert bounds == [4, 8, 1]
            else:
                # No retry and no unverified read: the certificate dates stay unobserved.
                assert (expiry.health, expiry.failure) == ("unknown", "CERTIFICATE_NOT_OBSERVED")
                assert "TLS valid until" not in resource.facts
        assert inspection.writer.closed == (failure is None)
        assert resource.facts["Application/IIS health"].startswith("Unknown")

    asyncio.run(run())


def test_gateway_inspector_refuses_unverified_tls_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with pytest.raises(ValueError):
        GatewayInspector(context, asyncio.Semaphore(1), None)


@pytest.mark.parametrize(
    ("connection", "tls_health", "tls_failure", "expiry_failure"),
    [
        ("absent", "unknown", "TLS_UNVERIFIED", "CERTIFICATE_NOT_OBSERVED"),
        (Connection(certificate=ValueError(SENTINEL)), "healthy", None, "CERTIFICATE_DATES_UNAVAILABLE"),
        (Connection(certificate=None), "healthy", None, "CERTIFICATE_DATES_UNAVAILABLE"),
        (
            Connection(certificate={"notBefore": 1, "notAfter": [SENTINEL]}),
            "healthy",
            None,
            "CERTIFICATE_DATES_UNAVAILABLE",
        ),
        (
            Connection(certificate={"notBefore": VALID["notBefore"], "notAfter": SENTINEL * 40}),
            "healthy",
            None,
            "CERTIFICATE_DATES_UNAVAILABLE",
        ),
    ],
)
def test_missing_session_or_malformed_metadata_is_never_healthy_expiry(
    monkeypatch, bounds, connection, tls_health, tls_failure, expiry_failure
):
    async def run():
        inspection = Inspection(monkeypatch)
        inspection.writer = Writer(connection)
        resource = await inspection.run()
        _, tls, expiry = resource.observations
        assert (tls.health, tls.failure) == (tls_health, tls_failure)
        assert (expiry.health, expiry.availability, expiry.failure) == (
            "unknown",
            "unavailable",
            expiry_failure,
        )
        assert inspection.writer.closed and not inspection.gate.locked()
        assert inspection.recorder.steps[1].classified == (ErrorClass.TLS if tls_failure else None)
        assert SENTINEL not in resource.model_dump_json()
        if tls_failure:
            assert "TLS protocol" not in resource.facts
        else:
            assert resource.facts["TLS valid from"] == resource.facts["TLS valid until"] == "Unknown"

    asyncio.run(run())


def test_protocol_text_is_bounded_and_control_free(monkeypatch, bounds):
    async def run():
        inspection = Inspection(monkeypatch)
        inspection.writer = Writer(Connection(version="TLS\x00v1.3" + "x" * 500))
        resource = await inspection.run()
        assert resource.facts["TLS protocol"] == ("TLSv1.3" + "x" * 500)[:159]

    asyncio.run(run())


def test_duplicate_resolver_rows_count_distinct_addresses_without_exporting_them(monkeypatch, bounds):
    async def run():
        async def resolve(host, port, **options):
            return [ROW, ROW, (23, 1, 6, "", ("2001:db8::1", 8443, 0, 0))]

        resource = await Inspection(monkeypatch, resolve).run()
        assert resource.facts["Distinct resolved addresses"] == "2"
        assert "Resolved address count" not in resource.facts
        assert "192.0.2.1" not in resource.model_dump_json() and "2001:db8" not in resource.model_dump_json()

    asyncio.run(run())


def test_durations_exclude_shared_admission_wait_and_connection_cleanup(monkeypatch):
    async def run():
        clock = ManualClock(START)

        async def resolve(host, port, **options):
            clock.advance(0.25)
            return [ROW]

        async def connect(host, port, **options):
            clock.advance(0.4)
            return object(), inspection.writer

        gate = asyncio.Semaphore(1)
        inspection = Inspection(monkeypatch, resolve, connect, gate=gate, clock=clock)
        inspection.writer = Writer(on_close=lambda: clock.advance(0.6))
        await gate.acquire()
        task = asyncio.create_task(inspection.run())
        await asyncio.sleep(0.01)
        assert inspection.calls == []
        clock.advance(3)  # Time queued behind another holder of the shared slot.
        gate.release()
        resource = await task
        dns, tls, expiry = resource.observations
        assert (dns.duration_ms, tls.duration_ms) == (250, 400)
        assert dns.checked_at == START + timedelta(seconds=3)
        assert tls.checked_at == START + timedelta(seconds=3.25)
        # The expiry conclusion belongs to the moment the verified certificate was read.
        assert expiry.checked_at == START + timedelta(seconds=3.65) and expiry.duration_ms is None

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["dns", "tls"])
def test_shared_slot_wait_is_an_admission_timeout_not_a_network_result(monkeypatch, bounds, stage):
    async def run():
        gate = asyncio.Semaphore(1)
        release = asyncio.Event()

        async def hold():
            async with gate:
                await release.wait()

        async def resolve(host, port, **options):
            # Queues behind DNS, so the slot is taken again before TLS admission.
            holders.append(asyncio.create_task(hold()))
            await asyncio.sleep(0)
            return [ROW]

        holders = []
        inspection = Inspection(monkeypatch, resolve, gate=gate)
        if stage == "dns":
            holders.append(asyncio.create_task(hold()))
            await asyncio.sleep(0)
        resource = await inspection.run()
        release.set()
        await asyncio.gather(*holders)
        assert not gate.locked()
        step = inspection.recorder.steps[-1]
        assert step.classified == ErrorClass.TIMEOUT
        if stage == "dns":
            [dns] = resource.observations
            assert inspection.calls == []
            assert (dns.health, dns.failure, dns.duration_ms) == ("unknown", "DNS_ADMISSION_TIMEOUT", None)
            assert bounds == [4]
        else:
            _, tls, expiry = resource.observations
            assert inspection.calls == [("DNS", "gateway.test", 8443)]
            assert (tls.health, tls.failure, tls.duration_ms) == ("unknown", "TLS_ADMISSION_TIMEOUT", None)
            assert expiry.failure == "CERTIFICATE_NOT_OBSERVED"
            assert bounds == [4, 8]

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["after-resolution", "after-handshake", "final"])
@pytest.mark.parametrize("credential_kind", ["collector", "session"])
def test_lease_revocation_is_raised_and_the_connection_is_closed(monkeypatch, bounds, stage, credential_kind):
    async def run():
        async def resolve(host, port, **options):
            if stage == "after-resolution":
                inspection.credential.reject()
            return [ROW]

        async def connect(host, port, **options):
            if stage == "after-handshake":
                inspection.credential.reject()
            return object(), inspection.writer

        credential = Session().lease if credential_kind == "session" else live_credential()
        inspection = Inspection(monkeypatch, resolve, connect, credential=credential)
        if stage == "final":
            inspection.writer = Writer(on_close=inspection.credential.reject)
        with pytest.raises(PortalAuthenticationError):
            await inspection.run()
        assert not inspection.gate.locked()
        [retained] = inspection.retained
        if stage == "after-resolution":
            assert [call[0] for call in inspection.calls] == ["DNS"]
            assert not inspection.writer.closed
        else:
            assert inspection.writer.closed
        if stage == "final":
            assert inspection.recorder.steps[1].classified is None
            assert len(retained.observations) == 3
        else:
            # Withheld before any TLS conclusion was recorded.
            assert inspection.recorder.steps[1].classified == ErrorClass.SESSION_ENDED
            assert [o.source for o in retained.observations] == [DNS_SOURCE]

    asyncio.run(run())


def test_cancellation_during_connection_releases_the_slot(monkeypatch):
    async def run():
        connecting = asyncio.Event()

        async def connect(host, port, **options):
            connecting.set()
            await asyncio.Event().wait()

        inspection = Inspection(monkeypatch, connect=connect)
        task = asyncio.create_task(inspection.run())
        await connecting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not inspection.gate.locked()
        assert inspection.recorder.steps[1].classified == ErrorClass.CANCELLED
        assert [o.source for o in inspection.retained[0].observations] == [DNS_SOURCE]

    asyncio.run(run())


def test_stalled_connection_cleanup_has_its_own_bound_without_changing_tls_evidence(monkeypatch, bounds):
    async def run():
        inspection = Inspection(monkeypatch)
        closing = asyncio.Event()

        async def stalled_close():
            assert inspection.writer.closed
            closing.set()
            await asyncio.Event().wait()

        inspection.writer.wait_closed = stalled_close
        resource = await inspection.run()
        assert closing.is_set() and inspection.writer.closed and not inspection.gate.locked()
        assert bounds == [4, 8, 1]
        _, tls, expiry = resource.observations
        assert tls.health == expiry.health == "healthy"
        assert tls.duration_ms == 0  # The fixed observation clock did not advance during the read.

    asyncio.run(run())


def _expiry(not_after, read_at, not_before="Jan  1 00:00:00 2026 GMT"):
    return certificate_evidence({"notBefore": not_before, "notAfter": not_after}, read_at)


@pytest.mark.parametrize(
    ("read_at", "health", "failure"),
    [
        (datetime(2026, 10, 22, 12, 0, tzinfo=UTC), "healthy", None),  # exactly 30 days
        (datetime(2026, 10, 22, 12, 0, 0, 1, tzinfo=UTC), "degraded", "CERTIFICATE_EXPIRY_WARNING"),
        (
            datetime(2026, 11, 14, 12, 0, tzinfo=UTC),
            "degraded",
            "CERTIFICATE_EXPIRY_WARNING",
        ),  # exactly 7 days
        (datetime(2026, 11, 14, 12, 0, 0, 1, tzinfo=UTC), "degraded", "CERTIFICATE_EXPIRY_CRITICAL"),
        (datetime(2026, 11, 21, 11, 59, 59, 999999, tzinfo=UTC), "degraded", "CERTIFICATE_EXPIRY_CRITICAL"),
        # Verification accepted the certificate, so dates at or past expiry contradict it.
        (datetime(2026, 11, 21, 12, 0, tzinfo=UTC), "unknown", "CERTIFICATE_DATES_INCONSISTENT"),
        (datetime(2026, 12, 1, tzinfo=UTC), "unknown", "CERTIFICATE_DATES_INCONSISTENT"),
    ],
)
def test_expiry_thresholds_are_exact_at_the_read_time(read_at, health, failure):
    facts, observation = _expiry("Nov 21 12:00:00 2026 GMT", read_at)
    assert (observation.health, observation.failure, observation.checked_at) == (health, failure, read_at)
    expected = "2026-11-21T12:00:00+00:00" if health != "unknown" else "Unknown"
    assert facts["TLS valid until"] == expected
    assert "leaf certificate" in observation.message


@pytest.mark.parametrize(
    ("not_before", "not_after"),
    [
        ("Oct 22 12:00:00 2026 GMT", "Jan  1 00:00:00 2030 GMT"),  # starts after the read time
        ("Jan  2 00:00:00 2030 GMT", "Jan  1 00:00:00 2030 GMT"),  # starts after it ends
    ],
)
def test_dates_contradicting_the_verified_handshake_are_unknown(not_before, not_after):
    facts, observation = _expiry(
        not_after, datetime(2026, 10, 22, 11, 59, 59, 999999, tzinfo=UTC), not_before
    )
    assert (observation.health, observation.failure) == ("unknown", "CERTIFICATE_DATES_INCONSISTENT")
    assert facts == {"TLS valid from": "Unknown", "TLS valid until": "Unknown"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Jan  1 00:00:00 2030 GMT", datetime(2030, 1, 1, tzinfo=UTC)),
        ("Jan 01 00:00:00 2030 GMT", datetime(2030, 1, 1, tzinfo=UTC)),
        ("Feb 29 23:59:59 2028 GMT", datetime(2028, 2, 29, 23, 59, 59, tzinfo=UTC)),
        ("Dec 31 23:59:59 9999 GMT", datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC)),
        ("Feb 29 00:00:00 2027 GMT", None),
        ("Feb 30 00:00:00 2028 GMT", None),
        ("Apr 31 00:00:00 2028 GMT", None),
        ("Dec 31 23:59:60 2026 GMT", None),
        ("Jan  1 24:00:00 2030 GMT", None),
        ("Jan  1 00:60:00 2030 GMT", None),
        ("Jan 32 00:00:00 2030 GMT", None),
        ("Jan  0 00:00:00 2030 GMT", None),
        ("Jan 00 00:00:00 2030 GMT", None),
        ("Jan  1 00:00:00 0000 GMT", None),
        ("Jan 1 00:00:00 2030 GMT", None),
        ("jan  1 00:00:00 2030 GMT", None),
        ("Foo  1 00:00:00 2030 GMT", None),
        ("Jan  1 00:00:00 2030 UTC", None),
        ("Jan  1 00:00:00.5 2030 GMT", None),
        ("Jan  1 00:00:00 2030 GMT ", None),
        ("Jan  １ 00:00:00 2030 GMT", None),
        ("Jan  1 00:00:00 2030 GMT" + " " * 100, None),
        (b"Jan  1 00:00:00 2030 GMT", None),
        (1893456000, None),
        (None, None),
    ],
)
def test_certificate_time_accepts_only_actual_utc_calendar_times(value, expected):
    assert certificate_time(value) == expected
