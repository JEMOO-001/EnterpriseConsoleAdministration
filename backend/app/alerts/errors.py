"""Shared alert refusal helper.

``refused`` used to live in ``alerts/service.py``; every sibling that raised
it then imported the service module, while the service imported the siblings
back -- the 8-module import cycle in ``alerts/``. This module is a leaf (it
only imports the operation error type), so siblings and the service alike can
import from it without a cycle.
"""

from app.operations.errors import OperationsError


def refused(
    code: str = "ALERT_CHANGED",
    message: str = "The saved evidence or alert changed. Load status and preview again.",
) -> OperationsError:
    return OperationsError(409, code, message)


__all__ = ["refused"]
