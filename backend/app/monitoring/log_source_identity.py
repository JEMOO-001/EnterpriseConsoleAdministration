"""A stable selector for a configured agent identity, independent of its read key."""

import hashlib

from app.inventory.targets import TrustedTarget


def iis_source_selector(source_key: str, base_url_or_none: str | None) -> str:
    identity = TrustedTarget(base_url_or_none).base_url if base_url_or_none is not None else "not-configured"
    digest = hashlib.sha256(f"iis-log-source-v1\0{source_key}\0{identity}".encode()).hexdigest()[:40]
    return f"IIS:{digest}"
