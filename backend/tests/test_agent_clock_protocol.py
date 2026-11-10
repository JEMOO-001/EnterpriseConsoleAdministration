"""Synthetic agent boundary: optional nonce-bound response clock headers, never a body change."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from threading import Event

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agent import AgentTelemetry, create_agent_app
from app.agent.clock_protocol import parse_response_time, response_time_text
from app.agent.http_boundary import AgentHttpBoundary
from app.agent.models import IisFileTelemetry, IisRecord, IisTelemetry

NOW = datetime(2026, 10, 21, 8, tzinfo=UTC)
STAMP = datetime(2026, 10, 21, 8, 0, 0, 120_007, tzinfo=UTC)
KEY = "synthetic-agent-read-key-00000000000000000000"
NONCE = "0123456789abcdef0123456789abcdef"
OTHER = "fedcba9876543210fedcba9876543210"
RESERVED = ("x-agent-clock-nonce", "x-agent-response-time")


class CountingReader:
    def __init__(self, value=None, *, events=None):
        self.calls = 0
        self.value = value if value is not None else AgentTelemetry(checked_at=NOW)
        self.events = events

    def read(self):
        self.calls += 1
        if self.events is not None:
            self.events.append("read")
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


def get(client, nonce=None, **headers):
    values = {"x-agent-read-key": KEY, **headers}
    if nonce is not None:
        values["x-agent-clock-nonce"] = nonce
    return client.get("/v1/telemetry", headers=values)


def reserved(response) -> list[str]:
    return [name for name in response.headers if name.lower() in RESERVED]


def test_response_time_text_is_fixed_exact_and_round_trips():
    assert response_time_text(STAMP) == "2026-10-21T08:00:00.120007Z"
    assert response_time_text(NOW) == "2026-10-21T08:00:00.000000Z"
    shifted = STAMP.astimezone(timezone(timedelta(hours=-5)))
    assert response_time_text(shifted) == "2026-10-21T08:00:00.120007Z"
    assert parse_response_time("2026-10-21T08:00:00.120007Z") == STAMP
    for invalid in (
        STAMP.replace(tzinfo=None),
        "2026-10-21T08:00:00.120007Z",
        None,
    ):
        with pytest.raises(ValueError):
            response_time_text(invalid)
    for text in (
        "2026-10-21T08:00:00.12000Z",
        "2026-10-21T08:00:00.1200070Z",
        "2026-10-21T08:00:00Z",
        "2026-10-21T08:00:00.120007+00:00",
        "2026-10-21 08:00:00.120007Z",
        "2026-02-30T08:00:00.000000Z",
        "2026-10-21T24:00:00.000000Z",
        "2026-10-21T08:00:60.000000Z",
        "0000-01-01T00:00:00.000000Z",
        "２026-10-21T08:00:00.000000Z",
        " 2026-10-21T08:00:00.000000Z",
        "2026-10-21T08:00:00.000000Z\n",
    ):
        with pytest.raises(ValueError):
            parse_response_time(text)


def test_request_without_nonce_keeps_the_legacy_response_shape():
    reader = CountingReader()
    with TestClient(create_agent_app(reader, SecretStr(KEY), clock=lambda: STAMP)) as client:
        legacy = get(client)
        bound = get(client, NONCE)
    assert legacy.status_code == bound.status_code == 200
    assert legacy.content == bound.content == AgentTelemetry(checked_at=NOW).model_dump_json().encode()
    assert not reserved(legacy)
    assert sorted(legacy.headers) == sorted(
        ["content-length", "content-type", "cache-control", "pragma", "x-content-type-options"]
    )
    assert legacy.headers["cache-control"] == "no-store"
    # The native sample time in the body never changes; the stamp is a separate header.
    assert bound.json()["checked_at"] == "2026-10-21T08:00:00Z"
    assert bound.headers.get_list("x-agent-clock-nonce") == [NONCE]
    assert bound.headers.get_list("x-agent-response-time") == ["2026-10-21T08:00:00.120007Z"]
    assert bound.headers["cache-control"] == "no-store" and bound.headers["pragma"] == "no-cache"
    assert reader.calls == 2


def test_stamp_is_read_after_the_reader_returns():
    events = []

    def clock():
        events.append("stamp")
        return STAMP

    reader = CountingReader(events=events)
    with TestClient(create_agent_app(reader, SecretStr(KEY), clock=clock)) as client:
        response = get(client, NONCE)
    assert response.status_code == 200 and events == ["read", "stamp"]


@pytest.mark.parametrize(
    "nonce",
    [
        NONCE.upper(),
        NONCE[:-1],
        NONCE + "0",
        "g" * 32,
        "",
        f"{NONCE},{OTHER}",
        f"{NONCE}, {OTHER}",
        "a" * 4096,
        [NONCE, NONCE],
        [NONCE, OTHER],
    ],
    ids=[
        "uppercase",
        "short",
        "long",
        "non-hex",
        "empty",
        "comma",
        "comma-space",
        "oversized",
        "duplicate",
        "two-values",
    ],
)
def test_invalid_nonce_is_rejected_after_authority_and_before_reader_work(nonce):
    reader = CountingReader()
    stamps = []
    app = create_agent_app(reader, SecretStr(KEY), clock=lambda: stamps.append(1) or STAMP)
    values = [("x-agent-read-key", KEY)] + [
        ("x-agent-clock-nonce", value) for value in (nonce if isinstance(nonce, list) else [nonce])
    ]
    with TestClient(app) as client:
        response = client.get("/v1/telemetry", headers=values)
    assert response.status_code == 400 and response.json()["code"] == "invalid_request"
    assert reader.calls == 0 and not stamps and not reserved(response)
    assert response.headers["cache-control"] == "no-store"
    assert NONCE not in response.text and OTHER not in response.text


def test_authority_and_request_rejections_precede_nonce_validation():
    reader = CountingReader()
    with TestClient(create_agent_app(reader, SecretStr(KEY), clock=lambda: STAMP)) as client:
        bad = "NOT-A-NONCE"
        assert client.get("/v1/telemetry", headers={"x-agent-clock-nonce": bad}).status_code == 401
        assert get(client, bad, origin="https://browser.example").status_code == 403
        assert (
            client.post(
                "/v1/telemetry", headers={"x-agent-read-key": KEY, "x-agent-clock-nonce": bad}
            ).status_code
            == 405
        )
        query = client.get("/v1/telemetry?x=1", headers={"x-agent-read-key": KEY, "x-agent-clock-nonce": bad})
        assert query.status_code == 400 and "parameters" in query.json()["detail"]
        assert client.get("/private", headers={"x-agent-read-key": KEY}).status_code == 404
        # A valid nonce does not relax the body rule.
        body = client.request(
            "GET",
            "/v1/telemetry",
            headers={"x-agent-read-key": KEY, "x-agent-clock-nonce": NONCE},
            content="private",
        )
        assert body.status_code == 400 and not reserved(body)
    assert reader.calls == 0


@pytest.mark.parametrize(
    "case",
    ["unauthorized", "not_found", "reader_error", "invalid_result", "response_limit"],
)
def test_rejections_and_unavailable_responses_never_carry_a_stamp(case):
    stamps = []

    def clock():
        stamps.append(1)
        return STAMP

    value = RuntimeError("private") if case == "reader_error" else None
    if case == "invalid_result":
        value = AgentTelemetry.model_construct(checked_at=NOW, windows={"private": "x"})
    if case == "response_limit":
        record = IisRecord(resource_id="resource-00000001", timestamp=NOW, status=200, duration_ms=1)
        value = AgentTelemetry(
            checked_at=NOW,
            iis=IisTelemetry(
                checked_at=NOW,
                files=(
                    IisFileTelemetry(
                        resource_id="resource-00000001", completeness="complete", records=(record,) * 200
                    ),
                ),
            ),
        )
    app = create_agent_app(CountingReader(value), SecretStr(KEY), max_response_bytes=1024, clock=clock)
    with TestClient(app) as client:
        if case == "unauthorized":
            response = client.get("/v1/telemetry", headers={"x-agent-clock-nonce": NONCE})
        elif case == "not_found":
            response = client.get(
                "/v1/other", headers={"x-agent-read-key": KEY, "x-agent-clock-nonce": NONCE}
            )
        else:
            response = get(client, NONCE)
    assert response.status_code in {401, 404, 503}
    assert not reserved(response) and not stamps
    assert response.headers["cache-control"] == "no-store"


def test_busy_response_has_no_stamp_and_concurrent_reads_never_share_a_nonce():
    started, release = Event(), Event()

    class BlockingReader(CountingReader):
        def read(self):
            self.calls += 1
            started.set()
            if not release.wait(timeout=5):
                raise RuntimeError("Synthetic read was not released.")
            return self.value

    reader = BlockingReader()
    with (
        TestClient(create_agent_app(reader, SecretStr(KEY), clock=lambda: STAMP)) as client,
        ThreadPoolExecutor(max_workers=1) as executor,
    ):
        first = executor.submit(get, client, NONCE)
        try:
            assert started.wait(timeout=2)
            busy = get(client, OTHER)
            assert busy.status_code == 503 and busy.json()["code"] == "agent_busy"
            assert not reserved(busy) and OTHER not in busy.text
        finally:
            release.set()
        response = first.result(timeout=2)
        assert response.status_code == 200
        assert response.headers.get_list("x-agent-clock-nonce") == [NONCE]
        later = get(client, OTHER)
        assert later.headers.get_list("x-agent-clock-nonce") == [OTHER]
        legacy = get(client)
        assert not reserved(legacy)
    assert reader.calls == 3


def scope(*headers):
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "method": "GET",
        "path": "/v1/telemetry",
        "raw_path": b"/v1/telemetry",
        "query_string": b"",
        "headers": [(b"x-agent-read-key", KEY.encode()), *headers],
        "scheme": "https",
        "server": ("test", 443),
        "client": ("test", 1),
        "http_version": "1.1",
    }


async def call(boundary, request_scope):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    await boundary(request_scope, receive, send)
    return sent[0]


def test_inner_application_cannot_spoof_reserved_headers_in_any_case():
    async def inner(request_scope, receive, send):
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"X-Agent-Clock-Nonce", OTHER.encode()),
                    (b"X-AGENT-RESPONSE-TIME", b"1999-01-01T00:00:00.000000Z"),
                    (b"x-agent-response-time", b"2000-01-01T00:00:00.000000Z"),
                    (b"Cache-Control", b"public"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b"{}"})

    async def run():
        boundary = AgentHttpBoundary(inner, credential=KEY.encode(), clock=lambda: STAMP)
        legacy = await call(boundary, scope())
        bound = await call(boundary, scope((b"x-agent-clock-nonce", NONCE.encode())))
        return legacy, bound

    legacy, bound = asyncio.run(run())
    names = [name.lower() for name, _ in legacy["headers"]]
    assert not any(name in {b"x-agent-clock-nonce", b"x-agent-response-time"} for name in names)
    assert (b"cache-control", b"no-store") in legacy["headers"]
    assert b"public" not in [value for _, value in legacy["headers"]]
    pairs = [(name.lower(), value) for name, value in bound["headers"]]
    assert [value for name, value in pairs if name == b"x-agent-clock-nonce"] == [NONCE.encode()]
    assert [value for name, value in pairs if name == b"x-agent-response-time"] == [
        b"2026-10-21T08:00:00.120007Z"
    ]


def test_interleaved_calls_keep_request_local_nonces():
    async def run():
        events = {NONCE: asyncio.Event(), OTHER: asyncio.Event()}

        async def inner(request_scope, receive, send):
            nonce = dict(request_scope["headers"])[b"x-agent-clock-nonce"].decode()
            # The first request waits until the second has completed, interleaving both calls.
            if nonce == NONCE:
                await asyncio.wait_for(events[OTHER].wait(), 2)
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"{}"})
            events[nonce].set()

        boundary = AgentHttpBoundary(inner, credential=KEY.encode(), clock=lambda: STAMP)
        return await asyncio.gather(
            call(boundary, scope((b"x-agent-clock-nonce", NONCE.encode()))),
            call(boundary, scope((b"x-agent-clock-nonce", OTHER.encode()))),
        )

    first, second = asyncio.run(run())
    for message, expected in ((first, NONCE), (second, OTHER)):
        values = [value for name, value in message["headers"] if name == b"x-agent-clock-nonce"]
        assert values == [expected.encode()]


@pytest.mark.parametrize(
    "clock",
    [
        lambda: (_ for _ in ()).throw(RuntimeError("private clock fault")),
        lambda: STAMP.replace(tzinfo=None),
        lambda: "2026-10-21T08:00:00.120007Z",
        lambda: None,
    ],
    ids=["raises", "naive", "text", "none"],
)
def test_clock_fault_omits_the_pair_and_keeps_the_telemetry_response(clock):
    reader = CountingReader()
    with TestClient(create_agent_app(reader, SecretStr(KEY), clock=clock)) as client:
        response = get(client, NONCE)
    assert response.status_code == 200 and not reserved(response)
    assert response.content == AgentTelemetry(checked_at=NOW).model_dump_json().encode()
    assert "private" not in response.text and response.headers["cache-control"] == "no-store"
