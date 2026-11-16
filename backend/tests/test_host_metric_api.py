"""Actual Console app/session/router with synthetic agent HTTP responses only."""

import asyncio
import json
import ssl
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.agent.models import (
    AgentTelemetry,
    CpuMeasurement,
    IisFileTelemetry,
    IisRecord,
    IisTelemetry,
    MemoryMeasurement,
    WindowsTelemetry,
)
from app.monitoring.hosts.host_models import (
    ConfiguredHostReadGrant,
    ConfiguredHostSource,
    HostConnectionSettings,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from tests.operations_support import PORTAL, FakePortal, browser, console, route_outbound, sign_in, sign_out

KEY = "agent-a"
SECRET = "synthetic-agent-key-00000000000000000000000000"
PRIVATE = "PRIVATE_AGENT_HOST_PATH_URL_USER_LINE_SENTINEL"
TARGET = "https://private-agent.example"


def payload(*, partial=False):
    sampled_at = datetime.now(UTC)
    cpu = CpuMeasurement(completeness="complete", utilization_percent=12.5, window_seconds=2)
    if partial:
        from app.agent.models import IssueCode, issues

        cpu = CpuMeasurement(completeness="partial", issues=issues(IssueCode.FIRST_CPU_SAMPLE))
    return AgentTelemetry(
        checked_at=sampled_at,
        windows=WindowsTelemetry(
            checked_at=sampled_at,
            cpu=cpu,
            memory=MemoryMeasurement(
                completeness="complete", total_bytes=1000, available_bytes=250, used_bytes=750
            ),
        ),
        iis=IisTelemetry(
            checked_at=sampled_at,
            files=(
                IisFileTelemetry(
                    resource_id="resource-00000001",
                    completeness="complete",
                    rows_seen=1,
                    bytes_read=100,
                    records=(
                        IisRecord(
                            resource_id="resource-00000001",
                            timestamp=sampled_at - timedelta(days=30),
                            duration_ms=1500,
                            status=503,
                            substatus=0,
                            win32_status=0,
                            symptoms=("http_server_error",),
                        ),
                    ),
                ),
            ),
        ),
    ).model_dump(mode="json")


class SyntheticStream(httpx.AsyncByteStream):
    def __init__(self, chunks, *, arrived=None, release=None, fail=False):
        self.chunks, self.arrived, self.release, self.fail = chunks, arrived, release, fail
        self.closed = False

    async def __aiter__(self):
        if self.arrived is not None:
            self.arrived.set()
        if self.release is not None:
            await self.release.wait()
        for chunk in self.chunks:
            yield chunk
        if self.fail:
            raise RuntimeError(PRIVATE + SECRET)

    async def aclose(self):
        self.closed = True


class SyntheticAgent:
    def __init__(self, body=None, *, status=200, headers=None, stream=None, fault=False):
        self.body = payload() if body is None else body
        self.status, self.headers, self.stream, self.fault = status, headers or {}, stream, fault
        self.contacts = []
        self.streams = []

    async def __call__(self, request):
        self.contacts.append(request)
        if self.fault:
            raise httpx.ConnectError(PRIVATE + SECRET, request=request)
        body = self.body if isinstance(self.body, bytes) else json.dumps(self.body).encode()
        stream = self.stream or SyntheticStream([body])
        self.streams.append(stream)
        return httpx.Response(
            self.status, headers={"content-type": "application/json", **self.headers}, stream=stream
        )


def source(*, connected=True):
    return ConfiguredHostSource(
        key=KEY,
        connection=HostConnectionSettings(base_url=TARGET, read_key=SecretStr(SECRET)) if connected else None,
    )


def grant(username="alice", portal=PORTAL):
    return ConfiguredHostReadGrant(source=KEY, portal_url=portal, username=username)


@pytest.fixture
def portal(monkeypatch):
    value = FakePortal()
    route_outbound(monkeypatch, value)
    return value


@asynccontextmanager
async def host_console(*, agent=None, sources=None, grants=None):
    agent = agent or SyntheticAgent()
    context = ssl.create_default_context()
    async with console(
        host_metric_sources=[source()] if sources is None else sources,
        host_metric_read_grants=[grant()] if grants is None else grants,
    ) as app:
        # Production create_app owns routes, safe errors, configuration and runtime.
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(agent),
            verify=context or True,
            follow_redirects=True,
            headers={"Cookie": "tainted-default=" + PRIVATE},
            cookies={"tainted-cookie": PRIVATE},
            auth=(PRIVATE, PRIVATE),
        ) as transport:
            runtime = app.state.host_metrics
            runtime._http = transport
            accesses = []
            original = runtime.configuration

            def configuration(key):
                accesses.append(key)
                return original(key)

            runtime.configuration = configuration
            yield app, runtime, agent, accesses


@pytest.mark.parametrize(
    "path,params",
    [
        ("/api/monitoring/host-sources", {}),
        ("/api/monitoring/host-metrics", {"source": KEY}),
        ("/api/monitoring/host-metrics", {"source": TARGET + "/private?secret=" + SECRET}),
    ],
)
def test_anonymous_cannot_lookup_configuration_or_contact_agent(portal, path, params):
    async def run():
        async with host_console() as (app, runtime, agent, accesses), browser(app) as client:
            response = await client.get(path, params=params)
            assert response.status_code == 403 and response.json()["code"] == "SIGN_IN_REQUIRED"
            assert not accesses and not agent.contacts and not portal.calls
            assert SECRET not in response.text and TARGET not in response.text

    asyncio.run(run())


@pytest.mark.parametrize(
    "username,grants",
    [
        ("bob", [grant()]),
        ("Alice", [grant()]),
        ("alice", [grant(portal="https://foreign.example/portal")]),
        ("alice", []),
    ],
)
def test_exact_portal_case_and_actor_grants_precede_configuration(portal, username, grants):
    async def run():
        async with host_console(grants=grants) as (app, runtime, agent, accesses), browser(app) as client:
            await sign_in(client, username)
            before = len(portal.calls)
            catalog = await client.get("/api/monitoring/host-sources")
            assert catalog.status_code == 200 and catalog.json()["sources"] == []
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            assert response.status_code == 403 and response.json()["code"] == "HOST_READ_DENIED"
            assert not accesses and not agent.contacts and len(portal.calls) == before
            assert KEY not in response.text + catalog.text

    asyncio.run(run())


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"source": TARGET + "/v1/telemetry"},
        {"source": "../private"},
        {"source": KEY, "url": TARGET},
        {"source": KEY, "read_key": SECRET},
        [("source", KEY), ("source", KEY)],
    ],
)
def test_browser_input_only_accepts_one_alias_without_echo_or_contact(portal, params):
    async def run():
        async with host_console() as (app, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert not accesses and not agent.contacts
            assert SECRET not in response.text and TARGET not in response.text

    asyncio.run(run())


def test_actual_route_returns_revalidated_fixed_provenance_without_credentials_or_cookies(portal, caplog):
    async def run():
        async with host_console() as (app, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            catalog = await client.get("/api/monitoring/host-sources")
            assert catalog.json()["sources"] == [
                {"key": KEY, "kind": "windows_iis_agent", "availability": "configured", "failure": None}
            ]
            assert not accesses and not agent.contacts
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            body = response.json()
            assert response.status_code == 200 and body["complete"] and body["availability"] == "available"
            assert body["provenance"] == "configured_authenticated_read_only_agent"
            assert body["scope"] == "local_windows_metrics_and_explicit_iis_files"
            assert body["telemetry"]["windows"]["cpu"]["utilization_percent"] == 12.5
            assert body["telemetry"]["iis"]["files"][0]["records"][0]["duration_ms"] == 1500
            assert response.headers["cache-control"] == "no-store"
            request = agent.contacts[0]
            assert str(request.url) == TARGET + "/v1/telemetry" and request.method == "GET"
            assert request.headers["x-agent-read-key"] == SECRET
            assert "cookie" not in request.headers and "authorization" not in request.headers
            assert not request.url.query and accesses == [KEY] and len(portal.calls) == before
            assert all(
                value not in response.text + catalog.text + caplog.text
                for value in (TARGET, SECRET, PRIVATE, "synthetic-token")
            )
            assert agent.streams[0].closed

    asyncio.run(run())


def test_partial_cpu_is_null_and_fixed_issue_survives_wire_validation(portal):
    async def run():
        async with (
            host_console(agent=SyntheticAgent(payload(partial=True))) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            body = response.json()
            assert body["availability"] == "partial" and not body["complete"]
            assert body["telemetry"]["windows"]["cpu"]["utilization_percent"] is None
            assert body["telemetry"]["windows"]["cpu"]["issues"][0]["code"] == "first_cpu_sample"

    asyncio.run(run())


def test_disabled_sources_return_setup_without_fabricated_cpu_or_iis(portal):
    async def run():
        disabled = AgentTelemetry(checked_at=datetime.now(UTC)).model_dump(mode="json")
        async with (
            host_console(agent=SyntheticAgent(disabled)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            body = response.json()
            assert body["availability"] == "setup_required" and body["failure"] == "SOURCES_DISABLED"
            assert (
                not body["complete"]
                and body["telemetry"]["windows"] is None
                and body["telemetry"]["iis"] is None
            )

    asyncio.run(run())


def test_authorized_missing_setup_is_unknown_without_agent_contact(portal):
    async def run():
        async with (
            host_console(sources=[source(connected=False)]) as (
                app,
                runtime,
                agent,
                accesses,
            ),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            assert response.status_code == 200 and response.json()["availability"] == "setup_required"
            assert response.json()["failure"] == "NOT_CONFIGURED" and response.json()["telemetry"] is None
            assert not agent.contacts and accesses == [KEY]

    asyncio.run(run())


@pytest.mark.parametrize(
    "status,failure,availability",
    [
        (302, "AGENT_HTTP_FAILED", "unavailable"),
        (401, "AGENT_AUTH_FAILED", "setup_required"),
        (403, "AGENT_AUTH_FAILED", "setup_required"),
        (500, "AGENT_HTTP_FAILED", "unavailable"),
    ],
)
def test_agent_http_errors_and_redirects_are_fixed_and_never_followed(portal, status, failure, availability):
    async def run():
        agent = SyntheticAgent(
            status=status,
            headers={"location": "https://foreign.example/" + SECRET},
            body={"private": PRIVATE},
        )
        async with host_console(agent=agent) as (app, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            assert response.json()["failure"] == failure and response.json()["availability"] == availability
            assert response.json()["telemetry"] is None and len(agent.contacts) == 1
            assert PRIVATE not in response.text and SECRET not in response.text
            assert agent.streams[0].closed

    asyncio.run(run())


@pytest.mark.parametrize(
    "body,headers,failure",
    [
        (b"x" * (1024 * 1024 + 1), {}, "RESPONSE_TOO_LARGE"),
        (b"{}", {"content-length": "1048577"}, "RESPONSE_TOO_LARGE"),
        (b"{}", {"content-encoding": "gzip"}, "INVALID_RESPONSE"),
        (b"{}", {"content-type": "text/html"}, "INVALID_RESPONSE"),
        (b'{"checked_at":1,"checked_at":2}', {}, "INVALID_RESPONSE"),
        (b"NaN", {}, "INVALID_RESPONSE"),
        (b"{private raw secret", {}, "INVALID_RESPONSE"),
    ],
    ids=[
        "stream-size",
        "declared-size",
        "encoding",
        "content-type",
        "duplicate-key",
        "non-finite",
        "malformed",
    ],
)
def test_huge_malformed_or_encoded_response_is_bounded_and_private(portal, body, headers, failure):
    async def run():
        async with (
            host_console(agent=SyntheticAgent(body, headers=headers)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            assert response.json()["failure"] == failure and response.json()["telemetry"] is None
            assert not response.json()["complete"] and len(response.content) < 2048
            assert "private raw" not in response.text and agent.streams[0].closed

    asyncio.run(run())


@pytest.mark.parametrize(
    "mutation",
    [
        "extra",
        "message",
        "future",
        "stale",
        "naive",
        "memory",
        "cpu",
        "record_future",
        "record_alias",
        "duplicate_files",
        "complete_null_duration_ms",
        "complete_null_status",
        "complete_null_substatus",
        "complete_null_win32_status",
    ],
)
def test_arbitrary_disclosure_bad_sample_times_and_inconsistent_metrics_are_rejected(portal, mutation):
    body = payload(partial=mutation == "message")
    if mutation == "extra":
        body["provenance"] = PRIVATE
    elif mutation == "message":
        body["windows"]["cpu"]["issues"][0]["message"] = PRIVATE
    elif mutation in {"future", "stale", "naive"}:
        baseline = datetime.fromisoformat(body["checked_at"])
        value = (
            baseline + timedelta(seconds=31) if mutation == "future" else baseline - timedelta(seconds=121)
        )
        body["checked_at"] = (
            value.replace(tzinfo=None).isoformat() if mutation == "naive" else value.isoformat()
        )
    elif mutation == "memory":
        body["windows"]["memory"]["used_bytes"] = 0
    elif mutation == "cpu":
        body["windows"]["cpu"]["utilization_percent"] = "12.5"
    elif mutation == "record_future":
        baseline = datetime.fromisoformat(body["checked_at"])
        body["iis"]["files"][0]["records"][0]["timestamp"] = (baseline + timedelta(seconds=31)).isoformat()
    elif mutation == "record_alias":
        body["iis"]["files"][0]["records"][0]["resource_id"] = "resource-00000002"
    elif mutation.startswith("complete_null_"):
        body["iis"]["files"][0]["records"][0][mutation.removeprefix("complete_null_")] = None
    else:
        body["iis"]["files"].append(body["iis"]["files"][0])

    async def run():
        async with (
            host_console(agent=SyntheticAgent(body)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            assert response.json()["failure"] == "INVALID_RESPONSE" and response.json()["telemetry"] is None
            assert PRIVATE not in response.text

    asyncio.run(run())


def test_transport_fault_does_not_echo_internal_error(portal, caplog):
    async def run():
        async with (
            host_console(agent=SyntheticAgent(fault=True)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            assert response.json()["failure"] == "CONNECTION_FAILED" and response.json()["telemetry"] is None
            assert PRIVATE not in response.text + caplog.text and SECRET not in response.text + caplog.text

    asyncio.run(run())


@pytest.mark.parametrize("expiry", ["signout", "expired"])
def test_session_ending_during_agent_read_withholds_telemetry_and_closes_stream(portal, expiry):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(payload()).encode()], arrived=arrived, release=release)
        async with (
            host_console(agent=SyntheticAgent(stream=stream)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            pending = asyncio.create_task(client.get("/api/monitoring/host-metrics", params={"source": KEY}))
            await arrived.wait()
            if expiry == "signout":
                await sign_out(client)
            else:
                for record in app.state.auth_service._store._records.values():
                    if record.state == "authenticated":
                        app.state.auth_service._store.expire(record.key)
            release.set()
            response = await pending
            assert response.status_code == 401 and "telemetry" not in response.text and stream.closed

    asyncio.run(run())


def test_queue_deadline_covers_admission_before_configuration_or_contact(portal):
    async def run():
        async with host_console() as (app, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            gate = runtime._gate
            # Shared request gate: 8 slots (main.py, #13). Acquiring all
            # of them is what forces the next read to queue.
            for _ in range(8):
                await gate.acquire()
            try:
                assert runtime.DEADLINE_SECONDS == 10
                runtime.DEADLINE_SECONDS = 0.02
                response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
                assert response.json()["failure"] == "TIMEOUT" and not accesses and not agent.contacts
            finally:
                for _ in range(8):
                    gate.release()

    asyncio.run(run())


def test_session_ending_in_queue_prevents_configuration_and_agent_contact(portal):
    async def run():
        async with host_console() as (app, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            gate = runtime._gate
            # Shared request gate: 8 slots (main.py, #13). Acquiring all
            # of them is what forces the next read to queue.
            for _ in range(8):
                await gate.acquire()
            pending = asyncio.create_task(client.get("/api/monitoring/host-metrics", params={"source": KEY}))
            async with asyncio.timeout(2):
                while runtime._admission._value == 4:
                    await asyncio.sleep(0)
            await sign_out(client)
            for _ in range(8):
                gate.release()
            response = await pending
            assert response.status_code == 401 and not accesses and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["stalled", "stream_fault"])
def test_stream_fault_or_deadline_discards_bytes_and_closes_response(portal, failure):
    async def run():
        stream = SyntheticStream(
            [json.dumps(payload()).encode()],
            release=asyncio.Event() if failure == "stalled" else None,
            fail=failure == "stream_fault",
        )
        async with (
            host_console(agent=SyntheticAgent(stream=stream)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            runtime.DEADLINE_SECONDS = 0.02
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            expected = "TIMEOUT" if failure == "stalled" else "CONNECTION_FAILED"
            assert response.json()["failure"] == expected and response.json()["telemetry"] is None
            assert stream.closed and PRIVATE not in response.text and SECRET not in response.text

    asyncio.run(run())


@pytest.mark.parametrize(
    "url",
    [
        "http://private.example",
        "https://user:PRIVATE_SENTINEL@private.example",
        "https://private.example/private",
        "https://private.example/?token=PRIVATE_SENTINEL",
    ],
)
def test_backend_targets_reject_credentials_paths_queries_and_plaintext_privately(url):
    with pytest.raises(ValidationError) as error:
        HostConnectionSettings(base_url=url, read_key=SecretStr(SECRET))
    assert SECRET not in str(error.value) and "PRIVATE_SENTINEL" not in str(error.value)


def test_runtime_without_verified_tls_context_prevents_agent_contact():
    async def run():
        agent = SyntheticAgent()
        async with httpx.AsyncClient(transport=httpx.MockTransport(agent)) as client:
            runtime = HostMetricRuntime([source()], [grant()], client, asyncio.Semaphore(4), tls_context=None)
            result = await runtime.read(KEY, runtime.actor(PORTAL, "alice"), confirm=lambda: None)
            assert result.availability == "setup_required" and result.failure == "TLS_NOT_CONFIGURED"
            assert result.telemetry is None and not agent.contacts

    asyncio.run(run())


def test_partial_iis_missing_numeric_value_preserves_null_without_claiming_completeness(portal):
    from app.agent.models import AgentIssue, IssueCode

    async def run():
        body = payload()
        file = body["iis"]["files"][0]
        file["completeness"] = "partial"
        file["issues"] = [AgentIssue(code=IssueCode.MISSING_VALUE).model_dump(mode="json")]
        file["records"][0]["duration_ms"] = None
        async with (
            host_console(agent=SyntheticAgent(body)) as (app, runtime, agent, accesses),
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/monitoring/host-metrics", params={"source": KEY})
            result = response.json()
            assert result["availability"] == "partial" and not result["complete"]
            assert result["telemetry"]["iis"]["files"][0]["records"][0]["duration_ms"] is None

    asyncio.run(run())


def test_reusable_fixture_uses_actual_app_routes_and_actor_grants_with_safe_native_projection(portal):
    from tests.fixture_host_metrics import (
        COMPLETE_SOURCE,
        PARTIAL_SOURCE,
        fixture_host_configuration,
        fixture_host_runtime,
    )
    from tests.operations_support import ORIGIN

    async def run():
        sources, grants = fixture_host_configuration(PORTAL)
        async with console(host_metric_sources=sources, host_metric_read_grants=grants) as app:
            async with fixture_host_runtime(PORTAL, ORIGIN, app.state.host_metrics._gate) as fixture:
                # Retain the production main-created runtime; replace only native HTTP.
                app.state.host_metrics._http = fixture._http
                async with browser(app) as owner:
                    await sign_in(owner, "fixture-owner")
                    catalog = await owner.get("/api/monitoring/host-sources")
                    assert {entry["key"] for entry in catalog.json()["sources"]} == {
                        COMPLETE_SOURCE,
                        PARTIAL_SOURCE,
                    }
                    complete = await owner.get(
                        "/api/monitoring/host-metrics", params={"source": COMPLETE_SOURCE}
                    )
                    body = complete.json()
                    assert body["availability"] == "available" and body["complete"]
                    assert body["telemetry"]["windows"]["cpu"]["utilization_percent"] == 36
                    assert body["telemetry"]["windows"]["cpu"]["window_seconds"] == 4
                    records = body["telemetry"]["iis"]["files"][0]["records"]
                    assert {(record["status"], record["duration_ms"]) for record in records} == {
                        (200, 0),
                        (403, 0),
                        (500, 1500),
                    }
                    assert (
                        "fixture-private" not in complete.text
                        and "fixture-user" not in complete.text
                        and "10.0.0.1" not in complete.text
                    )
                    partial = await owner.get(
                        "/api/monitoring/host-metrics", params={"source": PARTIAL_SOURCE}
                    )
                    body = partial.json()
                    assert body["availability"] == "partial" and not body["complete"]
                    assert body["telemetry"]["windows"]["memory"]["total_bytes"] is None
                    assert body["telemetry"]["windows"]["disks"][0]["free_bytes"] is None
                async with browser(app) as reader:
                    await sign_in(reader, "fixture-reader")
                    catalog = await reader.get("/api/monitoring/host-sources")
                    assert [entry["key"] for entry in catalog.json()["sources"]] == [PARTIAL_SOURCE]
                    denied = await reader.get(
                        "/api/monitoring/host-metrics", params={"source": COMPLETE_SOURCE}
                    )
                    assert denied.status_code == 403 and denied.json()["code"] == "HOST_READ_DENIED"
                    allowed = await reader.get(
                        "/api/monitoring/host-metrics", params={"source": PARTIAL_SOURCE}
                    )
                    assert allowed.status_code == 200 and allowed.json()["availability"] == "partial"

    asyncio.run(run())
