"""In-app setup store, session length and inventory targets. Synthetic values only."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from app.auth.store import SessionStore
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError
from app.core import app_settings_file as store
from app.core.config import Settings
from app.main import create_app

Files = tuple[Path, Path]
AppTest = Callable[[FastAPI, httpx.AsyncClient], Awaitable[None]]

ORIGIN = "http://127.0.0.1:5173"
SERVER = {
    "key": "hosting",
    "kind": "server",
    "label": "Hosting site",
    "public_url": "https://server.example/arcgis",
    "admin_url": "https://server.example:6443/arcgis/admin",
}
GATEWAY = {
    "key": "portal-gw",
    "kind": "gateway",
    "label": "Portal gateway",
    "public_url": "https://gw.example/portal",
}


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Files:
    settings_file, env_file = tmp_path / "app-settings.json", tmp_path / ".env"
    monkeypatch.setattr(store, "APP_SETTINGS_FILE", settings_file)
    monkeypatch.setattr(store, "ENV_FILE", env_file)
    for name in ("PORTAL_URL", "INVENTORY_TARGETS", "SESSION_IDLE_MINUTES", "SESSION_MAX_HOURS"):
        monkeypatch.delenv(f"CONSOLE_{name}", raising=False)
    return settings_file, env_file


def test_write_merges_keys_and_read_drops_wrong_shapes(files: Files) -> None:
    settings_file, _ = files
    store.write_app_settings({"portal_url": "https://portal.example.com/portal"})
    store.write_app_settings({"session_idle_minutes": 60, "session_max_hours": 8})
    assert store.read_app_settings() == {
        "portal_url": "https://portal.example.com/portal",
        "session_idle_minutes": 60,
        "session_max_hours": 8,
    }
    settings_file.write_text(
        json.dumps(
            {
                "portal_url": 5,
                "session_idle_minutes": 99999,
                "session_max_hours": True,
                "inventory_targets": [{"key": "x"}],
                "portal_token": "never-read",
            }
        ),
        encoding="utf-8",
    )
    assert store.read_app_settings() == {}


def test_environment_sets_reads_process_and_env_file(files: Files, monkeypatch: pytest.MonkeyPatch) -> None:
    _, env_file = files
    assert not store.environment_sets("inventory_targets")
    env_file.write_text("# CONSOLE_PORTAL_URL=x\nexport CONSOLE_INVENTORY_TARGETS=[]\n", encoding="utf-8")
    assert store.environment_sets("inventory_targets")
    assert not store.environment_sets("portal_url")
    monkeypatch.setenv("CONSOLE_SESSION_MAX_HOURS", "2")
    assert store.environment_sets("session_max_hours")


def test_shorter_idle_applies_to_a_current_session_at_once() -> None:
    ticks, wall = [1000.0], 1_800_000_000.0
    sessions = SessionStore(lambda: ticks[0], lambda: wall, idle_seconds=3600, absolute_seconds=8 * 3600)
    _, pending = sessions.issue()
    cookie, record = sessions.establish(
        pending, PortalIdentity("alice", "Alice", "org_user", "org"), SecretStr("synthetic"), wall + 9 * 3600
    )
    assert record.deadline == 1000.0 + 8 * 3600
    ticks[0] += 20 * 60
    assert sessions.find(cookie).state == "authenticated"
    sessions.configure(idle_seconds=15 * 60)
    lease = sessions.lease(record)
    with pytest.raises(PortalAuthenticationError):
        lease.confirm()


def test_portal_token_lifetime_still_caps_the_session() -> None:
    sessions = SessionStore(lambda: 0.0, lambda: 1_800_000_000.0, absolute_seconds=12 * 3600)
    _, pending = sessions.issue()
    _, record = sessions.establish(
        pending, PortalIdentity("a", "A", "org_user", "o"), SecretStr("synthetic"), 1_800_000_000.0 + 3600
    )
    assert record.deadline == 3600 - SessionStore.CLOCK_MARGIN_SECONDS


def test_session_limits_are_bounded() -> None:
    with pytest.raises(ValueError):
        SessionStore(idle_seconds=5)


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1",
        headers={"X-Console-Request": "1", "Origin": ORIGIN, "Sec-Fetch-Site": "same-origin"},
    )


def run_app(test: AppTest) -> None:
    async def body() -> None:
        app = create_app(Settings(_env_file=None, portal_url="https://portal.example.com/portal"))
        async with app.router.lifespan_context(app), client(app) as browser:
            await test(app, browser)

    asyncio.run(body())


def test_session_preset_applies_without_restart(files: Files) -> None:
    async def test(app: FastAPI, browser: httpx.AsyncClient) -> None:
        status = (await browser.get("/api/setup/status")).json()
        assert status["session"] == {
            "idle_minutes": 15,
            "max_hours": 1,
            "preset": "short",
            "source": "default",
        }
        saved = await browser.put("/api/setup/session", json={"preset": "workday"})
        assert saved.status_code == 200
        assert saved.json()["session"] == {
            "idle_minutes": 60,
            "max_hours": 8,
            "preset": "workday",
            "source": "app-store",
        }
        assert app.state.auth_service.session_length == (60, 8)
        assert (await browser.put("/api/setup/session", json={"preset": "forever"})).status_code == 422

    run_app(test)
    assert store.read_app_settings() == {"session_idle_minutes": 60, "session_max_hours": 8}


def test_targets_are_validated_saved_and_need_a_restart(files: Files) -> None:
    async def test(app: FastAPI, browser: httpx.AsyncClient) -> None:
        bad = await browser.put(
            "/api/setup/targets", json={"targets": [{**SERVER, "admin_url": None}, GATEWAY]}
        )
        assert bad.status_code == 422 and "server.example" not in bad.text
        assert store.read_app_settings() == {}
        saved = await browser.put("/api/setup/targets", json={"targets": [SERVER, GATEWAY]})
        assert saved.status_code == 200
        body = saved.json()
        assert [target["key"] for target in body["saved_targets"]] == ["hosting", "portal-gw"]
        assert body["targets"] == [] and body["restart_needed"] is True

    run_app(test)
    # A restart reads them as ordinary validated settings.
    assert [target.key for target in Settings(_env_file=None).inventory_targets] == ["hosting", "portal-gw"]


def test_env_file_wins_and_is_reported(files: Files) -> None:
    _, env_file = files
    env_file.write_text("CONSOLE_INVENTORY_TARGETS=[]\n", encoding="utf-8")

    async def test(app: FastAPI, browser: httpx.AsyncClient) -> None:
        saved = await browser.put("/api/setup/targets", json={"targets": [GATEWAY]})
        assert saved.json()["environment_overrides"] == ["inventory_targets"]

    run_app(test)


def test_changes_are_refused_from_another_origin(files: Files) -> None:
    async def test(app: FastAPI, browser: httpx.AsyncClient) -> None:
        refused = await browser.put(
            "/api/setup/session", json={"preset": "browser"}, headers={"Origin": "https://evil.example"}
        )
        assert refused.status_code == 403
        assert app.state.auth_service.session_length == (15, 1)

    run_app(test)


def test_changes_are_refused_from_a_local_network_browser(files: Files) -> None:
    async def test(app: FastAPI, browser: httpx.AsyncClient) -> None:
        refused = await browser.put(
            "/api/setup/session", json={"preset": "browser"}, headers={"Origin": "http://192.168.1.20:5173"}
        )
        assert refused.status_code == 403
        assert store.read_app_settings() == {}

    run_app(test)
