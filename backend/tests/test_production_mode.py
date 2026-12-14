"""Production run mode: the public https origin, serving the built frontend, and the start plan."""

import asyncio
import importlib.util
from pathlib import Path
from types import ModuleType

import httpx
import pytest
from fastapi import FastAPI

from app.auth.browser import BrowserBoundary
from app.core.config import Settings
from app.main import create_app
from app.static_site import FrontendNotBuilt, mount_frontend
from tests.operations_support import PORTAL

PUBLIC = "https://console.example.com:8443"


def load_script() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "scripts" / "backend.py"
    spec = importlib.util.spec_from_file_location("backend_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", ""),
        ("https://console.example.com", "https://console.example.com"),
        ("https://Console.Example.com:443", "https://console.example.com"),
        ("https://console.example.com:8443", PUBLIC),
    ],
)
def test_public_origin_is_normalized(value: str, expected: str) -> None:
    assert Settings(_env_file=None, public_origin=value).public_origin == expected


@pytest.mark.parametrize(
    "value",
    [
        "http://console.example.com",
        "https://console.example.com/app",
        "https://user:pw@console.example.com",
        "https://console.example.com?x=1",
        "console.example.com",
    ],
)
def test_public_origin_must_be_a_plain_https_origin(value: str) -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, public_origin=value)


def test_the_public_origin_and_this_machine_are_accepted_and_nothing_else() -> None:
    boundary = BrowserBoundary("http://127.0.0.1:5173", PUBLIC)
    assert boundary._secure is True and boundary.origin == PUBLIC
    assert boundary._accepts_origin(PUBLIC)
    assert boundary._accepts_origin("https://127.0.0.1:8443")  # setup from the Console machine
    assert not boundary._accepts_origin("https://192.168.1.20:8443")  # no LAN range in public mode
    assert not boundary._accepts_origin("https://evil.example.com:8443")
    assert not boundary._accepts_origin("http://console.example.com:8443")
    assert not boundary._accepts_origin(None)


def test_without_a_public_origin_nothing_changes() -> None:
    boundary = BrowserBoundary("http://127.0.0.1:5173")
    assert boundary._secure is False
    assert boundary._accepts_origin("http://192.168.1.20:5173")
    assert not boundary._accepts_origin(PUBLIC)


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>Enterprise Console</title>")
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log(1)")
    outside = tmp_path.parent / "secret.txt"
    outside.write_text("secret")
    return tmp_path


def served(dist: Path) -> httpx.AsyncClient:
    app = FastAPI()

    @app.get("/api/ping")
    async def ping() -> dict:
        return {"ok": True}

    mount_frontend(app, dist)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1")


def test_pages_assets_and_the_router_fallback(dist: Path) -> None:
    async def scenario() -> None:
        async with served(dist) as client:
            home = await client.get("/")
            assert home.status_code == 200 and "Enterprise Console" in home.text
            assert home.headers["cache-control"] == "no-cache"
            asset = await client.get("/assets/app-abc123.js")
            assert asset.text == "console.log(1)" and "immutable" in asset.headers["cache-control"]
            routed = await client.get("/settings/team")
            assert routed.status_code == 200 and "Enterprise Console" in routed.text
            assert (await client.get("/api/ping")).json() == {"ok": True}

    asyncio.run(scenario())


def test_the_api_is_never_answered_with_a_page_and_files_stay_inside_dist(dist: Path) -> None:
    async def scenario() -> None:
        async with served(dist) as client:
            assert (await client.get("/api/nothing")).status_code == 404
            assert (await client.get("/assets/missing.js")).status_code == 404
            for path in (
                "/../secret.txt",
                "/%2e%2e/secret.txt",
                "/assets/../../secret.txt",
                "/..%2fsecret.txt",
            ):
                response = await client.get(path)
                assert "secret" not in response.text

    asyncio.run(scenario())


def test_a_missing_build_is_refused_with_a_clear_message(tmp_path: Path) -> None:
    with pytest.raises(FrontendNotBuilt, match="npm run build"):
        mount_frontend(FastAPI(), tmp_path)


def test_the_whole_app_serves_pages_with_the_strict_policy_and_the_public_host(
    dist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.static_site.DIST", dist)
    app = create_app(Settings(_env_file=None, portal_url=PORTAL, public_origin=PUBLIC, serve_frontend=True))

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://console.example.com:8443") as ok:
            page = await ok.get("/")
            assert page.status_code == 200
            assert "default-src 'self'" in page.headers["content-security-policy"]
            assert page.headers["x-frame-options"] == "DENY"
        async with httpx.AsyncClient(transport=transport, base_url="https://other.example.com") as other:
            assert (await other.get("/")).status_code == 400
        async with httpx.AsyncClient(transport=transport, base_url="http://192.168.1.20") as lan:
            assert (await lan.get("/")).status_code == 400

    asyncio.run(scenario())


def test_production_plan_needs_a_build_an_https_address_and_matching_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = load_script()
    root = tmp_path / "repo"
    (root / "frontend" / "dist").mkdir(parents=True)
    monkeypatch.setattr(script, "ROOT", root)
    for name in (
        "CONSOLE_PUBLIC_ORIGIN",
        "CONSOLE_TLS_CERT_FILE",
        "CONSOLE_TLS_KEY_FILE",
        "CONSOLE_LISTEN_LAN",
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit, match="not built"):
        script.production_plan(False, None)
    (root / "frontend" / "dist" / "index.html").write_text("x")
    with pytest.raises(SystemExit, match="CONSOLE_PUBLIC_ORIGIN"):
        script.production_plan(False, None)
    monkeypatch.setenv("CONSOLE_PUBLIC_ORIGIN", "http://console.example.com")
    with pytest.raises(SystemExit, match="https://"):
        script.production_plan(False, None)
    monkeypatch.setenv("CONSOLE_PUBLIC_ORIGIN", PUBLIC)
    monkeypatch.setenv("CONSOLE_TLS_CERT_FILE", str(tmp_path / "cert.pem"))
    with pytest.raises(SystemExit, match="both"):
        script.production_plan(False, None)
    monkeypatch.setenv("CONSOLE_TLS_KEY_FILE", str(tmp_path / "key.pem"))
    with pytest.raises(SystemExit, match="does not exist"):
        script.production_plan(False, None)
    (tmp_path / "cert.pem").write_text("c")
    (tmp_path / "key.pem").write_text("k")
    host, port, extra = script.production_plan(False, None)
    assert (host, port) == ("0.0.0.0", 8443)
    assert extra == ["--ssl-certfile", str(tmp_path / "cert.pem"), "--ssl-keyfile", str(tmp_path / "key.pem")]
    assert script.production_plan(False, 9443)[1] == 9443


def test_behind_a_reverse_proxy_the_console_stays_on_this_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = load_script()
    root = tmp_path / "repo"
    (root / "frontend" / "dist").mkdir(parents=True)
    (root / "frontend" / "dist" / "index.html").write_text("x")
    monkeypatch.setattr(script, "ROOT", root)
    monkeypatch.setenv("CONSOLE_PUBLIC_ORIGIN", PUBLIC)
    for name in ("CONSOLE_TLS_CERT_FILE", "CONSOLE_TLS_KEY_FILE", "CONSOLE_LISTEN_LAN"):
        monkeypatch.delenv(name, raising=False)
    assert script.production_plan(False, None) == ("127.0.0.1", 8000, [])
    assert script.production_plan(True, None) == ("0.0.0.0", 8000, [])
