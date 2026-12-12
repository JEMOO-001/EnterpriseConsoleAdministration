"""The writes switch: off by default, stored beside the app settings, changed only from this machine."""

import json
from pathlib import Path

from app.core.app_settings_file import APP_SETTINGS_FILE

SWITCH_FILE: Path = APP_SETTINGS_FILE.with_name("people-writes.json")


def enabled(path: Path | None = None) -> bool:
    try:
        return json.loads((path or SWITCH_FILE).read_text(encoding="utf-8")).get("enabled") is True
    except (OSError, ValueError, AttributeError):
        return False


def set_enabled(value: bool, path: Path | None = None) -> None:
    target = path or SWITCH_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"enabled": bool(value)}), encoding="utf-8")
    temporary.replace(target)
