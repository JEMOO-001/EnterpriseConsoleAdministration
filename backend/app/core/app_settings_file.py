"""Setup values kept in the app's own store (a JSON file in .runtime), so no .env is needed.

Stored: the Portal URL, the session length, and the Server/gateway inventory targets (plain
HTTPS bases, no credentials). No secret is ever written here. Environment variables and .env
still win when present (portable: either way works); the setup API reports when they do.
"""

import json
import os
from pathlib import Path
from typing import Any

from pydantic.fields import FieldInfo
from pydantic_settings import PydanticBaseSettingsSource

ROOT = Path(__file__).resolve().parents[3]
APP_SETTINGS_FILE = ROOT / ".runtime" / "app-settings.json"
ENV_FILE = ROOT / ".env"
ALLOWED_KEYS = ("portal_url", "session_idle_minutes", "session_max_hours", "inventory_targets")
TARGET_FIELDS = ("key", "kind", "label", "public_url", "admin_url")
# Plain shape checks only; Settings validates the values themselves when it loads them.
_INTEGER_RANGES = {"session_idle_minutes": (5, 720), "session_max_hours": (1, 12)}
MAX_STORED_TARGETS = 32


def _clean_target(value: object) -> dict[str, str] | None:
    if not isinstance(value, dict):
        return None
    target = {
        field: value[field] for field in TARGET_FIELDS if isinstance(value.get(field), str) and value[field]
    }
    return target if {"key", "kind", "label", "public_url"} <= target.keys() else None


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    if isinstance(data.get("portal_url"), str) and data["portal_url"]:
        clean["portal_url"] = data["portal_url"]
    for key, (low, high) in _INTEGER_RANGES.items():
        value = data.get(key)
        if type(value) is int and low <= value <= high:
            clean[key] = value
    targets = data.get("inventory_targets")
    if isinstance(targets, list) and len(targets) <= MAX_STORED_TARGETS:
        cleaned = [_clean_target(target) for target in targets]
        if all(target is not None for target in cleaned):
            clean["inventory_targets"] = cleaned
    return clean


def read_app_settings(path: Path | None = None) -> dict[str, Any]:
    target = path or APP_SETTINGS_FILE
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return _clean(data) if isinstance(data, dict) else {}


def write_app_settings(values: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    """Merge the given keys into the store; keys not given keep their saved value."""
    target = path or APP_SETTINGS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    merged = {**read_app_settings(target), **{key: values[key] for key in ALLOWED_KEYS if key in values}}
    clean = _clean(merged)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(clean, indent=2), encoding="utf-8")
    temporary.replace(target)
    return clean


def environment_sets(field: str, env_file: Path | None = None) -> bool:
    """Whether the process environment or .env names this setting, so it wins over the store."""
    name = f"CONSOLE_{field.upper()}"
    if name in os.environ:
        return True
    try:
        lines = (env_file or ENV_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("export "):
            stripped = stripped[7:].lstrip()
        if "=" in stripped and stripped.split("=", 1)[0].strip() == name:
            return True
    return False


class AppSettingsSource(PydanticBaseSettingsSource):
    def get_field_value(
        self, field: FieldInfo, field_name: str
    ) -> tuple[Any, str, bool]:  # pragma: no cover - unused, __call__ is used
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        return read_app_settings()
