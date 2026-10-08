import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Event

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agent import (
    AgentTelemetry,
    IisW3cReader,
    LocalAgentReader,
    NativeWindowsMetricsDriver,
    WindowsMetricsReader,
    create_agent_app,
)
from app.agent.models import IisFileTelemetry, IisRecord, IisTelemetry

NOW = datetime(2026, 10, 8, tzinfo=timezone.utc)
KEY = "synthetic-agent-read-key-00000000000000000000"


class CountingReader:
    def __init__(self, value=None):
        self.calls = 0
        self.value = value if value is not None else AgentTelemetry(checked_at=NOW)

    def read(self):
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"x-agent-read-key": "wrong"},
        {"x-agent-read-key": "x" * 257},
        {"authorization": "Bearer " + KEY},
        {"cookie": "agent=" + KEY},
        [("x-agent-read-key", KEY), ("x-agent-read-key", KEY)],
    ],
)
def test_acl_rejects_before_reader_and_does_not_echo_credentials(headers):
    reader = CountingReader()
    with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
        response = client.get("/v1/telemetry", headers=headers)
    assert response.status_code == 401
    assert reader.calls == 0
    assert KEY not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("header", ["origin", "cookie"])
def test_browser_headers_are_rejected_even_with_the_read_key(header):
    reader = CountingReader()
    with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
        response = client.get(
            "/v1/telemetry", headers={"x-agent-read-key": KEY, header: "private-browser-value"}
        )
    assert response.status_code == 403
    assert reader.calls == 0
    assert "private-browser-value" not in response.text


def test_one_route_no_documentation_queries_body_or_write_operations():
    reader = CountingReader()
    with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
        for path in ("/docs", "/openapi.json", "/v1/telemetry/", "/v1/commands", "/private-path"):
            assert client.get(path, headers={"x-agent-read-key": KEY}).status_code == 404
        assert client.post("/v1/telemetry", headers={"x-agent-read-key": KEY}).status_code == 405
        assert (
            client.get("/v1/telemetry?path=private-path", headers={"x-agent-read-key": KEY}).status_code
            == 400
        )
        assert (
            client.request(
                "GET", "/v1/telemetry", headers={"x-agent-read-key": KEY}, content="private-body"
            ).status_code
            == 400
        )
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert reader.calls == 1
    assert response.status_code == 200
    assert response.json()["checked_at"] == "2026-10-08T00:00:00Z"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "value",
    [
        RuntimeError("private-token raw-host-log D:/secret/root"),
        {"private": "private-token"},
        AgentTelemetry.model_construct(checked_at=NOW, windows={"private": "private-token"}),
    ],
)
def test_unexpected_errors_and_invalid_reader_results_are_safe(value):
    reader = CountingReader(value)
    with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert response.status_code == 503
    assert response.json()["code"] == "telemetry_unavailable"
    assert "private" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_source_unavailable_is_a_successful_safe_partial_snapshot():
    reader = LocalAgentReader(
        windows=WindowsMetricsReader(NativeWindowsMetricsDriver(platform="posix"), clock=lambda: NOW),
        iis=IisW3cReader((), clock=lambda: NOW),
        clock=lambda: NOW,
    )
    with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert response.status_code == 200
    body = response.json()
    assert body["windows"]["cpu"]["utilization_percent"] is None
    assert body["windows"]["cpu"]["completeness"] == "unavailable"
    assert body["windows"]["cpu"]["issues"][0]["code"] == "platform_unsupported"
    assert body["iis"]["files"] == []


def test_response_size_bound_returns_fixed_error():
    record = IisRecord(resource_id="resource-00000001", timestamp=NOW, status=200, duration_ms=1)
    result = AgentTelemetry(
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
    with TestClient(
        create_agent_app(CountingReader(result), SecretStr(KEY), max_response_bytes=1024)
    ) as client:
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert response.status_code == 503
    assert response.json()["code"] == "response_limit"
    assert len(response.content) < 1024


def test_unannounced_streaming_body_is_bounded_before_source_read():
    reader = CountingReader()
    app = create_agent_app(reader, SecretStr(KEY))
    sent = []
    consumed = 0

    async def receive():
        nonlocal consumed
        consumed += 1
        return {"type": "http.request", "body": b"x" * 300, "more_body": True}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "method": "GET",
        "path": "/v1/telemetry",
        "raw_path": b"/v1/telemetry",
        "query_string": b"",
        "headers": [(b"x-agent-read-key", KEY.encode())],
        "scheme": "https",
        "server": ("test", 443),
        "client": ("test", 1),
        "http_version": "1.1",
    }
    asyncio.run(app(scope, receive, send))
    assert consumed == 2
    assert reader.calls == 0
    assert sent[0]["status"] == 413


def test_concurrent_read_is_rejected_without_starting_another_source_read():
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
        TestClient(create_agent_app(reader, SecretStr(KEY))) as client,
        ThreadPoolExecutor(max_workers=1) as executor,
    ):
        first = executor.submit(client.get, "/v1/telemetry", headers={"x-agent-read-key": KEY})
        try:
            assert started.wait(timeout=2)
            second = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
            assert second.status_code == 503
            assert second.json()["code"] == "agent_busy"
            assert reader.calls == 1
        finally:
            release.set()
        assert first.result(timeout=2).status_code == 200


@pytest.mark.parametrize("credential", ["", "short", "x" * 257, "x" * 32 + "\n", "é" * 32])
def test_factory_rejects_invalid_credential_without_echo(credential):
    with pytest.raises(ValueError) as error:
        create_agent_app(CountingReader(), SecretStr(credential))
    if credential:
        assert credential not in str(error.value)
