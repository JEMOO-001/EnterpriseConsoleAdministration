"""Observation seam for outbound Portal requests.

Clients report only facts about the exchange: an allowlisted endpoint template, a validated
32-hex target, the HTTP status, and the ArcGIS error code. Observers decide what to record; an
asynchronous context lets them persist a step before the request is sent and after it ends.
"""

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Protocol


def arcgis_error_code(body: object) -> int | None:
    """The integer error code of an ArcGIS error body; the message and details are never kept."""
    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return code if type(code) is int and 0 <= code <= 99_999 else None


@dataclass
class RequestSpan:
    method: str
    endpoint: str
    target: str | None = None
    http_status: int | None = None
    arcgis_code: int | None = None
    # Set by clients that convert a failed exchange into a result instead of raising.
    failure: str | None = None
    # The shared admission slot was acquired and an HTTP exchange was attempted.
    # This does not establish a measured DNS/TCP/TLS interval or a contacted peer.
    exchange_started: bool = False


class RequestObserver(Protocol):
    def request(
        self, method: str, endpoint: str, target: str | None = None
    ) -> AbstractAsyncContextManager[RequestSpan]:
        """Wrap one outbound exchange; exceptions raised inside describe its failure."""


class LastSpan:
    """Keeps the most recent span, for a caller that interprets each exchange itself."""

    def __init__(self):
        self.span: RequestSpan | None = None

    @asynccontextmanager
    async def request(
        self, method: str, endpoint: str, target: str | None = None
    ) -> AsyncIterator[RequestSpan]:
        self.span = RequestSpan(method, endpoint, target)
        yield self.span


@asynccontextmanager
async def unobserved(method: str, endpoint: str, target: str | None = None) -> AsyncIterator[RequestSpan]:
    yield RequestSpan(method, endpoint, target)
