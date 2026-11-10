"""Expiry evidence derived locally from the one leaf certificate a verified gateway connection presented.

No network request: the dates come from the peer certificate of a handshake that already passed
hostname and chain verification. The conclusion is decided at the read time and stored; it is
never recomputed later against another clock.
"""

import re
from datetime import UTC, datetime

from app.inventory.certificate_expiry import expiry_band
from app.inventory.models import Observation

CERTIFICATE_SOURCE = "network/configured-gateway/tls-certificate"
SCOPE = (
    "Covers only the leaf certificate presented on this verified connection; chain, revocation, "
    "rotation and other certificates are not inspected."
)
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# OpenSSL's peer-certificate text, e.g. "Jan  1 00:00:00 2030 GMT" (space-padded day).
_TIME = re.compile(
    r"([A-Z][a-z]{2}) ( [1-9]|[0-3][0-9]) ([0-9]{2}):([0-9]{2}):([0-9]{2}) ([0-9]{4}) GMT", re.ASCII
)


def certificate_time(value: object) -> datetime | None:
    """A strict UTC instant, or None for anything that is not an actual calendar time.

    datetime construction rejects Feb 29 outside leap years, Feb 30, second 60 and out-of-range
    fields that a normalizing parser could silently roll over."""
    if not isinstance(value, str) or len(value) > 32:
        return None
    match = _TIME.fullmatch(value)
    if match is None or match[1] not in _MONTHS:
        return None
    day, hour, minute, second, year = (int(match[index]) for index in range(2, 7))
    try:
        return datetime(year, _MONTHS.index(match[1]) + 1, day, hour, minute, second, tzinfo=UTC)
    except ValueError:
        return None


def not_observed(read_at: datetime) -> Observation:
    return Observation(
        source=CERTIFICATE_SOURCE,
        checked_at=read_at,
        availability="unavailable",
        failure="CERTIFICATE_NOT_OBSERVED",
        message="Certificate expiry was not observed because a verified TLS connection was not established.",
    )


def certificate_evidence(certificate: object, read_at: datetime) -> tuple[dict[str, str], Observation]:
    """Display facts (ISO UTC or Unknown, never raw text) and the expiry check for one peer certificate."""
    fields = certificate if isinstance(certificate, dict) else {}
    start, end = certificate_time(fields.get("notBefore")), certificate_time(fields.get("notAfter"))
    unknown = {"TLS valid from": "Unknown", "TLS valid until": "Unknown"}
    if start is None or end is None:
        return unknown, Observation(
            source=CERTIFICATE_SOURCE,
            checked_at=read_at,
            availability="unavailable",
            failure="CERTIFICATE_DATES_UNAVAILABLE",
            message=f"Validity dates of the presented certificate could not be read; its expiry is unknown. {SCOPE}",
        )
    # Verification accepted this certificate as current; dates saying otherwise are not expiry proof.
    if start > end or start > read_at or end <= read_at:
        return unknown, Observation(
            source=CERTIFICATE_SOURCE,
            checked_at=read_at,
            availability="unavailable",
            failure="CERTIFICATE_DATES_INCONSISTENT",
            message=(
                "The presented certificate dates contradict the verified connection at its read time; "
                f"its expiry is unknown. {SCOPE}"
            ),
        )
    band = expiry_band(end - read_at)
    health, failure, message = (
        ("degraded", "CERTIFICATE_EXPIRY_CRITICAL", "expires in less than 7 days (critical threshold).")
        if band == "critical"
        else ("degraded", "CERTIFICATE_EXPIRY_WARNING", "expires in less than 30 days (warning threshold).")
        if band == "warning"
        else ("healthy", None, "expires in 30 days or more.")
    )
    return {"TLS valid from": start.isoformat(), "TLS valid until": end.isoformat()}, Observation(
        source=CERTIFICATE_SOURCE,
        checked_at=read_at,
        health=health,
        failure=failure,
        message=f"At its read time, the presented certificate {message} {SCOPE}",
    )
