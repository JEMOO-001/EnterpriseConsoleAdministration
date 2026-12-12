"""Shared operation error types.

This module is a leaf: it imports nothing from ``app.operations`` (or
``app.alerts``), so ``catalog``, ``job_store`` and ``policy`` can all import
from it without forming an import cycle. ``ErrorClass`` used to live in
``catalog`` and ``OperationsError`` in ``policy``; both are re-exported from
those modules so existing importers keep working.
"""

from enum import StrEnum


class ErrorClass(StrEnum):
    NETWORK = "NETWORK"
    TLS = "TLS"
    AUTH_TOKEN = "AUTH_TOKEN"
    SESSION_ENDED = "SESSION_ENDED"
    PERMISSION = "PERMISSION"
    NOT_FOUND = "NOT_FOUND"
    NOT_VISIBLE = "NOT_VISIBLE"
    PORTAL_API_ERROR = "PORTAL_API_ERROR"
    SERVER_ERROR = "SERVER_ERROR"
    HTTP_RESPONSE = "HTTP_RESPONSE"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    RESPONSE_LIMIT = "RESPONSE_LIMIT"
    VALIDATION = "VALIDATION"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"
    STORAGE = "STORAGE"
    CONSOLE_INTERNAL = "CONSOLE_INTERNAL"
    SOURCE_UNVERIFIED = "SOURCE_UNVERIFIED"


class OperationsError(Exception):
    """A safe refusal with its HTTP status; never carries submitted values or storage details."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


__all__ = ["ErrorClass", "OperationsError"]
