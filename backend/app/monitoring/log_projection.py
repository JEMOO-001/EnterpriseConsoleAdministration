"""Project diagnostic patterns, never raw log text, URL/SQL/path/credential/subject material."""

import hashlib
import json
import math
import re
from datetime import UTC, datetime

from app.monitoring.log_codes import parse_log_codes
from app.monitoring.log_models import DiagnosticLog, LogPattern, LogQuery

LEVELS = ("SEVERE", "WARNING", "INFO", "FINE", "VERBOSE", "DEBUG")
SOURCES = {
    "sharing": "Sharing",
    "portal admin": "Portal Admin",
    "portal": "Portal",
    "admin": "Admin",
    "rest": "REST",
    "server": "Server",
    "soap": "SOAP",
    "data store": "Data Store",
    "arcgis data store": "Data Store",
}
SERVICE = re.compile(
    r"^[^/\\%?#\x00-\x1f]{1,128}(?:/[^/\\%?#\x00-\x1f]{1,128})?\.(?:MapServer|FeatureServer|ImageServer|GPServer|GeocodeServer|GeometryServer|SceneServer|NAServer|GeoDataServer)$"
)
# Fixed phrases are deliberately independent of arbitrary log values. These classify
# symptoms, not causes or successful recovery. Order chooses the more specific symptom.
PATTERNS = (
    ("database_wait", ("blocking", "deadlock"), "A database blocking or deadlock event was reported."),
    ("timeout", ("timed out", "timeout"), "A request or operation timeout was reported."),
    ("tls", ("ssl", "certificate", "tls"), "A TLS or certificate event was reported."),
    (
        "authentication",
        ("token", "authentication", "log in", "login"),
        "An authentication or token event was reported.",
    ),
    (
        "permission",
        ("permission", "privilege", "forbidden", "access denied"),
        "An access or privilege event was reported.",
    ),
    ("instance", ("instance", "arcsoc"), "A service instance event was reported."),
    ("connection", ("connection", "connectivity", "unreachable"), "A connection event was reported."),
    ("not_found", ("not found", "does not exist"), "A missing resource event was reported."),
)


def log_time(value: object) -> datetime | None:
    if type(value) is not int or not 0 <= value <= 32_503_680_000_000:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, UTC)
    except (ValueError, OverflowError, OSError):
        return None


def pattern(message: object) -> tuple[str, str]:
    if not isinstance(message, str):
        return "event", "An operational event was reported; original text is withheld."
    normalized = message[:8192].casefold()
    return next(
        ((name, sentence) for name, words, sentence in PATTERNS if any(word in normalized for word in words)),
        ("event", "An operational event was reported; original text is withheld."),
    )


def project_log(
    row: object,
    target: str,
    query: LogQuery,
    ordinal: int,
    *,
    elapsed_unit="unverified",
    native_component_filter: bool = False,
) -> DiagnosticLog | None:
    if not isinstance(row, dict):
        return None
    selection = parse_log_codes(query.codes)
    if selection.canonical and not selection.matches(row.get("code")):
        return None
    time = log_time(row.get("time"))
    level = row.get("type")
    if time is None or time < query.from_time or time > query.to_time or level not in LEVELS:
        return None
    if LEVELS.index(level) > LEVELS.index(query.level):
        return None
    # Unsupported subject/service filters are enforced on returned fields, never
    # claimed to have been accepted by a source that lacks the native filter.
    for attribute, requested in (
        ("machine", query.machine),
        ("user", query.user),
    ):
        if requested and row.get(attribute) != requested:
            return None
    if query.service and row.get("service", row.get("source")) != query.service:
        return None
    request_id = row.get("requestID")
    if query.request_id and request_id != query.request_id:
        return None
    name, sentence = pattern(row.get("message"))
    source = SOURCES.get(str(row.get("source", "")).casefold(), "Other")
    # Server's native component filter is separate from the log's source, which
    # may be a service name. Its response does not expose a component field.
    if query.component and not native_component_filter and source.upper() != query.component:
        return None
    reported_source = row.get("source")
    service = (
        reported_source if isinstance(reported_source, str) and SERVICE.fullmatch(reported_source) else None
    )
    if service is not None:
        source = "Service"
    code = row.get("code")
    code = code if type(code) is int and 0 <= code <= 999_999 else None
    if query.text and query.text.casefold() not in f"{sentence} {source} {code or ''}".casefold():
        return None
    machine = row.get("machine")
    elapsed = row.get("elapsed")
    elapsed = (
        float(elapsed)
        if type(elapsed) in (int, float) and 0 <= elapsed <= 86_400_000 and math.isfinite(elapsed)
        else None
    )
    return DiagnosticLog(
        key=f"{target}:{ordinal}",
        target=target,
        time=time,
        level=level,
        code=code,
        source=source,
        machine_ref=opaque_reference(machine, target, "machine"),
        request_ref=opaque_reference(request_id, target, "request"),
        service_ref=opaque_reference(service, target, "service"),
        pattern=name,
        message=sentence,
        # Server11.4 documents milliseconds. Portal units remain unverified until
        # separately established. HTTP query duration is measured independently.
        elapsed_value=elapsed,
        elapsed_unit=elapsed_unit,
    )


def row_fingerprint(row: object) -> str:
    """Ephemeral dedup key; the raw row and this hash are never returned or persisted."""
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def opaque_reference(value: object, target: str, kind: str) -> str | None:
    """Private correlation label, never the raw machine name or request identifier."""
    if not isinstance(value, str) or not value or len(value) > 256 or not value.isprintable():
        return None
    digest = hashlib.sha256(f"{target}:{kind}:{value}".encode()).hexdigest()[:16]
    return f"{kind}-{digest}"


def group_logs(logs: list[DiagnosticLog]) -> list[LogPattern]:
    grouped: dict[tuple, LogPattern] = {}
    for log in logs:
        key = (log.target, log.source, log.level, log.code, log.pattern)
        group = grouped.get(key)
        if group is None:
            grouped[key] = LogPattern(
                target=log.target,
                source=log.source,
                level=log.level,
                code=log.code,
                pattern=log.pattern,
                message=log.message,
                count=1,
                first_at=log.time,
                last_at=log.time,
            )
        else:
            group.count += 1
            group.first_at, group.last_at = min(group.first_at, log.time), max(group.last_at, log.time)
    return sorted(grouped.values(), key=lambda group: (-group.count, group.target, group.source))
