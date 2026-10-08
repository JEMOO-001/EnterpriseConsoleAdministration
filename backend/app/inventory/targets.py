"""Backend-configured HTTPS destinations; discovery cannot expand their trust."""

import re
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import quote, urlsplit, urlunsplit

_BASE_SEGMENT = re.compile(r"[A-Za-z0-9_~.-]+")
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_AUTHORITY = re.compile(r"(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+)(?::[0-9]+)?")
_INVALID = "Inventory target must be a plain HTTPS base URL."


def _canonical_base(value: str) -> str:
    # Reject characters urlsplit silently strips and encoded path ambiguity before parsing.
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 2048
        or any(ord(char) <= 32 or ord(char) >= 127 or char in "\\%?#" for char in value)
    ):
        raise ValueError(_INVALID)
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
    except ValueError:
        raise ValueError(_INVALID) from None
    if (
        parsed.scheme != "https"
        or not host
        or not _AUTHORITY.fullmatch(parsed.netloc)
        or parsed.username is not None
        or parsed.password is not None
        or port == 0
        or parsed.netloc.endswith(":")
    ):
        raise ValueError(_INVALID)
    try:
        address = ip_address(host)
        host = address.compressed
        authority = f"[{host}]" if address.version == 6 else host
    except ValueError:
        if len(host) > 253 or not all(_HOST_LABEL.fullmatch(label) for label in host.split(".")):
            raise ValueError(_INVALID) from None
        authority = host
    if port is not None and port != 443:
        authority += f":{port}"
    path = parsed.path.removesuffix("/")
    if path and (
        not path.startswith("/")
        or any(not _BASE_SEGMENT.fullmatch(part) or part in (".", "..") for part in path[1:].split("/"))
    ):
        raise ValueError(_INVALID)
    return urlunsplit(("https", authority, path, "", ""))


@dataclass(frozen=True)
class TrustedTarget:
    """An explicit origin, port and base path, provided by backend configuration.

    Constructing this object does not resolve a host or perform a request. Configured
    internal hosts are supported deliberately; discovered addresses only match an
    existing object. HTTP clients must additionally verify TLS and refuse redirects.
    """

    base_url: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "base_url", _canonical_base(self.base_url))

    def matches(self, reported_url: str) -> bool:
        """Match a reported base exactly, never a hostname/path prefix."""
        try:
            return _canonical_base(reported_url) == self.base_url
        except ValueError:
            return False

    def endpoint(self, *segments: str) -> str:
        """Append individual path segments without accepting relative or absolute URLs."""
        if not segments or len(segments) > 16:
            raise ValueError("Inventory endpoint requires bounded path segments.")
        encoded: list[str] = []
        for segment in segments:
            if (
                not isinstance(segment, str)
                or not segment
                or len(segment) > 256
                or segment in (".", "..")
                or any(
                    ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF or char in "/\\%"
                    for char in segment
                )
            ):
                raise ValueError("Inventory endpoint contains an invalid path segment.")
            encoded.append(quote(segment, safe=""))
        return f"{self.base_url}/{'/'.join(encoded)}"
