"""Exact expiry thresholds shared by two inventory evidence readers.

Each reader first establishes its own date validity and evidence scope. A threshold
alone does not establish TLS trust or the health of any application.
"""

from datetime import timedelta
from typing import Literal


def expiry_band(remaining: timedelta) -> Literal["normal", "warning", "critical"]:
    if remaining <= timedelta(0):
        raise ValueError("Expiry thresholds require a positive remaining validity window.")
    if remaining < timedelta(days=7):
        return "critical"
    return "warning" if remaining < timedelta(days=30) else "normal"
