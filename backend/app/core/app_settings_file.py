"""Setup values kept in the app's own store (a JSON file in .runtime), so no .env is needed.

Only the Portal URL is stored. No secret is ever written here. Environment variables
and .env still win when present (portable: either way works).
"""

import json
from pathlib import Path
from typing import Any

from pydantic_settings import PydanticBaseSettingsSource

APP_SETTINGS_FILE = Path(__file__).resolve().parents[3] / ".runtime" / "app-settings.json"
ALLOWED_KEYS = ("portal_url",)


def read_app_settings(path: Path | None = None) -> dict[str, Any]:
    target = path or APP_SETTINGS_FILE
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: data[key] for key in ALLOWED_KEYS if isinstance(data.get(key), str) and data[key]}


def write_app_settings(values: dict[str, str], path: Path | None = None) -> None:
    target = path or APP_SETTINGS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = {key: values[key] for key in ALLOWED_KEYS if key in values}
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(clean), encoding="utf-8")
    temporary.replace(target)


class AppSettingsSource(PydanticBaseSettingsSource):
    def get_field_value(self, field, field_name):  # pragma: no cover - unused, __call__ is used
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        return read_app_settings()
