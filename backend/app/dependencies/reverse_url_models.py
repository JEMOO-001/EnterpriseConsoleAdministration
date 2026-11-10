"""Explicit URL text checks over one page of an operator's saved source catalog."""

import re
from datetime import datetime
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, model_validator

from app.clients.sharing import scalar_text
from app.dependencies.reverse_models import (
    LOOKUP_PAGE,
    LOOKUP_START_MAX,
    BatchRequest,
    ReverseIndexRun,
    ReverseMatch,
)

SERVICE_PATH = re.compile(
    r"/(?:(?:FeatureServer|MapServer)(?:/[0-9]+)?|ImageServer|SceneServer|VectorTileServer)/?$",
    re.IGNORECASE,
)
URL_LIMITATIONS = (
    "This page checks at most 10 sources already in your private index. Unindexed, hidden or edited "
    "content can be missed; this is not an organization-wide URL index.",
    "Current item metadata url and recognized url, serviceUrl and layerUrl fields (case-insensitive) "
    "are compared. Other custom fields, resources and code are not scanned. Unreadable or "
    "non-comparable addresses keep the page incomplete; a metadata match can remain observed when "
    "configuration is unreadable. Addresses found in sources are first read by the Console's URL "
    "parser, which drops tabs, line breaks, leading "
    "spaces or control characters, and query/fragment text. Scheme and host case and default ports "
    "are then normalized, while the parsed path, its encoding and any trailing slash must match "
    "exactly. Aliases and root/layer relationships are not inferred.",
    "The selected address is not contacted. A match does not prove service availability or effective "
    "access; no match does not prove unused content or safe deletion.",
)


def url_reference_key(value: object) -> tuple[str, str, int, str] | None:
    """A comparison key, never a network destination or a persisted identifier."""
    if (
        not isinstance(value, str)
        or not 0 < len(value) <= 4096
        or not scalar_text(value)
        or any(not char.isprintable() or char.isspace() for char in value)
    ):
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or not SERVICE_PATH.search(parsed.path)
        ):
            return None
        port = parsed.port
        if port is not None and not 1 <= port <= 65535:
            return None
        return (
            parsed.scheme,
            parsed.hostname.lower(),
            port or (443 if parsed.scheme == "https" else 80),
            parsed.path,
        )
    except (ValueError, UnicodeError):
        return None


RAW_TARGET = re.compile(r"https?://[^/]", re.IGNORECASE)


def target_url_key(value: object) -> tuple[str, str, int, str] | None:
    """The selected address must already be in raw canonical form; nothing is repaired.

    Unlike extracted source text, which the shared URL parser normalizes, the operator's target
    is refused when it holds a bare `?`/`#`, a backslash, an empty or repaired authority (for
    example `https:///host` or `https:/host`), an `@` or an empty port (`host:`). Port 0 and other
    invalid ports are refused by the shared key.
    """
    if not isinstance(value, str) or any(character in value for character in "?#\\"):
        return None
    if not RAW_TARGET.match(value):
        return None
    authority = value.split("://", 1)[1].split("/", 1)[0]
    if "@" in authority or authority.endswith(":"):
        return None
    return url_reference_key(value)


class UrlLookupRequest(BatchRequest):
    url: str = Field(min_length=1, max_length=4096)
    start: int = Field(default=0, ge=0, le=LOOKUP_START_MAX)

    @model_validator(mode="after")
    def coherent(self) -> "UrlLookupRequest":
        if self.start % LOOKUP_PAGE or target_url_key(self.url) is None:
            raise ValueError(
                "Choose an absolute service/layer address without credentials, ?, #, backslashes or "
                "an empty port, and a valid page."
            )
        return self


class UrlReferenceReport(BaseModel):
    target_url: str = Field(min_length=1, max_length=4096)
    index: ReverseIndexRun
    matches: list[ReverseMatch] = Field(max_length=LOOKUP_PAGE)
    start: int = Field(ge=0, le=LOOKUP_START_MAX)
    next_start: int | None
    withheld: bool
    partial: bool
    limitations: tuple[str, ...] = URL_LIMITATIONS
    scope: str
    checked_at: datetime

    @model_validator(mode="after")
    def coherent(self) -> "UrlReferenceReport":
        if target_url_key(self.target_url) is None or self.start % LOOKUP_PAGE:
            raise ValueError("The selected address and source page must remain valid.")
        if self.next_start is not None and (
            self.next_start != self.start + LOOKUP_PAGE or self.next_start > LOOKUP_START_MAX
        ):
            raise ValueError("The next source page must follow this page.")
        ids = [match.source.id for match in self.matches]
        if len(set(ids)) != len(ids) or any(match.state != "confirmed_now" for match in self.matches):
            raise ValueError("Only distinct currently observed URL matches are returned.")
        return self
