"""Project bounded, private IIS snapshot evidence into safe Logs Center events."""

import hashlib
import re
from datetime import UTC, datetime, timedelta

from app.agent.models import IisRecord
from app.inventory.models import Observation
from app.monitoring.hosts.host_models import HOST_FAILURE_MESSAGES, HostMetricResult
from app.monitoring.logs.log_codes import parse_log_codes
from app.monitoring.logs.log_models import DiagnosticLog, LogLevel, LogQuery, LogSourceResult
from app.monitoring.logs.log_projection import LEVELS


class IisLogProjector:
    """No reads or accumulation: each result covers one validated agent snapshot."""

    MAX_SCANNED = 600
    _TARGET_KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_:-]{0,47}")
    _COVERAGE = (
        "IIS evidence is a limited agent snapshot of explicitly configured files; "
        "file, byte, row and retained-record bounds do not establish complete coverage "
        "of the requested historical window."
    )
    _DEDUP = (
        "Identical retained records are collapsed; unique requests and occurrence totals "
        "cannot be established from this snapshot. Repeated queries do not add observations."
    )

    @staticmethod
    def validate_query(query: LogQuery) -> None:
        if parse_log_codes(query.codes).canonical:
            raise ValueError("IIS snapshot logs do not support native log code filters.")
        if any((query.machine, query.service, query.user, query.request_id, query.component)):
            raise ValueError("IIS snapshot logs support only level, safe text and UTC time filters.")
        start, end = query.from_time, query.to_time
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("IIS log query times require a timezone.")
        start, end = start.astimezone(UTC), end.astimezone(UTC)
        now = datetime.now(UTC)
        if not timedelta(0) < end - start <= timedelta(hours=24):
            raise ValueError("IIS log queries require an increasing window of at most 24 hours.")
        if end > now or start < now - timedelta(days=90):
            raise ValueError("IIS log queries require a past window within the last 90 days.")

    @classmethod
    def project(cls, report: HostMetricResult, query: LogQuery, target_key: str) -> LogSourceResult:
        cls.validate_query(query)
        if cls._TARGET_KEY.fullmatch(target_key) is None:
            raise ValueError("A bounded private IIS target selector is required.")
        result = LogSourceResult(target=target_key, limitations=[cls._COVERAGE, cls._DEDUP])
        source = f"iis:{report.source_ref}"
        checked_at = report.checked_at.astimezone(UTC)
        if report.availability not in {"available", "partial"} or report.telemetry is None:
            result.observations.append(
                Observation(
                    source=source,
                    checked_at=checked_at,
                    availability="not_configured"
                    if report.availability == "setup_required"
                    else "unavailable",
                    failure=report.failure,
                    # Name the cause (timeout, auth, invalid response, ...) from the
                    # failure code's fixed message, never the result's free text.
                    message=HOST_FAILURE_MESSAGES[report.failure]
                    if report.failure is not None
                    else "The configured IIS agent snapshot is not available.",
                )
            )
            return result
        iis = report.telemetry.iis
        if iis is None:
            result.observations.append(
                Observation(
                    source=source,
                    checked_at=checked_at,
                    availability="not_configured",
                    failure="IIS_NOT_REPORTED",
                    message=(
                        "The agent snapshot contains no IIS evidence; "
                        "IIS reporting may be disabled on the agent."
                    ),
                )
            )
            return result
        if not iis.files:
            result.observations.append(
                Observation(
                    source=source,
                    checked_at=checked_at,
                    availability="not_configured",
                    failure="IIS_SOURCES_NOT_CONFIGURED",
                    message="The agent snapshot contains no configured IIS file evidence.",
                )
            )
            return result

        files = sorted(iis.files, key=lambda file: file.resource_id)
        readable = [file for file in files if file.completeness != "unavailable"]
        result.observations.append(
            Observation(
                source=source,
                checked_at=iis.checked_at,
                availability="limited" if readable else "unavailable",
                failure=None if readable else "IIS_FILES_UNAVAILABLE",
                message=(
                    "Configured IIS file evidence is a limited snapshot; host health remains unknown."
                    if readable
                    else "None of the configured IIS files supplied readable evidence."
                ),
            )
        )
        for file in files:
            result.observations.append(
                Observation(
                    source=f"{source}:{file.resource_id}",
                    checked_at=iis.checked_at,
                    availability="unavailable" if file.completeness == "unavailable" else "limited",
                    failure="IIS_FILE_UNAVAILABLE" if file.completeness == "unavailable" else None,
                    message=(
                        "The configured IIS file could not supply readable evidence."
                        if file.completeness == "unavailable"
                        # A partial file keeps its first fixed issue reason visible
                        # instead of looking like a successful bounded read.
                        else file.issues[0].message
                        if file.issues
                        else "The configured IIS file supplied bounded snapshot evidence."
                    ),
                )
            )
            for issue in file.issues:
                result.limitations.append(f"{file.resource_id}: {issue.message}")
        retained = sum(len(file.records) for file in readable)
        result.limitations.append(
            f"The snapshot reports {len(files)} configured files, {sum(file.bytes_read for file in files)} "
            f"bytes read, {sum(file.rows_seen for file in files)} rows seen and {retained} retained records. "
            "Scanned counts retained records examined here, rather than rows read by the agent."
        )
        result.limitations.append(
            "Missing native numeric values remain unknown; zero durations and status detail codes are preserved. "
            "Text searches match only the safe projected wording."
        )
        if retained > cls.MAX_SCANNED:
            result.limitations.append(
                f"The {cls.MAX_SCANNED}-record projection bound was reached. Only a prefix of records "
                "in private file-alias order was examined; this is not a global newest-event selection."
            )

        start, end = query.from_time.astimezone(UTC), query.to_time.astimezone(UTC)
        seen: set[str] = set()
        duplicates = 0
        for file in readable:
            for record in file.records:
                if result.scanned >= cls.MAX_SCANNED:
                    break
                result.scanned += 1
                event = cls._event(record, target_key, source)
                if event.key in seen:
                    duplicates += 1
                    continue
                seen.add(event.key)
                if not start <= event.time <= end or LEVELS.index(event.level) > LEVELS.index(query.level):
                    continue
                if query.text and query.text.casefold() not in event.message.casefold():
                    continue
                result.logs.append(event)
            if result.scanned >= cls.MAX_SCANNED:
                break
        if duplicates:
            result.limitations.append(
                f"{duplicates} identical retained records were omitted; their request multiplicity is unknown."
            )
        result.logs.sort(key=lambda log: (-log.time.timestamp(), log.key))
        return result

    @staticmethod
    def _event(record: IisRecord, target: str, source: str) -> DiagnosticLog:
        status = record.status
        level: LogLevel = "INFO"
        if status is None:
            level, pattern, sentence = (
                "WARNING",
                "iis_http_status_unknown",
                "An IIS request has no usable HTTP status.",
            )
        elif status >= 500:
            level, pattern, sentence = (
                "SEVERE",
                "iis_http_server_error",
                "An IIS HTTP server error was recorded.",
            )
        elif status in {401, 403}:
            level, pattern, sentence = (
                "WARNING",
                "iis_http_access_denied",
                "An IIS HTTP access denial was recorded.",
            )
        elif status == 404:
            level, pattern, sentence = (
                "WARNING",
                "iis_http_not_found",
                "An IIS HTTP resource-not-found response was recorded.",
            )
        elif status == 408:
            level, pattern, sentence = (
                "WARNING",
                "iis_http_timeout",
                "An IIS HTTP request timeout was recorded.",
            )
        elif status >= 400:
            level, pattern, sentence = (
                "WARNING",
                "iis_http_client_error",
                "An IIS HTTP client error was recorded.",
            )
        elif record.win32_status is not None and record.win32_status != 0:
            level, pattern, sentence = (
                "WARNING",
                "iis_win32_error",
                "An IIS request with a Win32 error was recorded.",
            )
        elif status >= 300:
            pattern, sentence = "iis_http_redirect", "An IIS HTTP redirection was recorded."
        elif status >= 200:
            pattern, sentence = "iis_http_success", "An IIS successful HTTP response was recorded."
        else:
            pattern, sentence = "iis_http_informational", "An IIS informational HTTP response was recorded."
        details = (
            f"HTTP status {status}." if status is not None else "HTTP status is unknown.",
            f"HTTP substatus {record.substatus}."
            if record.substatus is not None
            else "HTTP substatus is unknown.",
            f"Win32 status {record.win32_status}."
            if record.win32_status is not None
            else "Win32 status is unknown.",
        )
        canonical = "|".join(
            str(value)
            for value in (
                target,
                source,
                record.resource_id,
                record.timestamp.isoformat(),
                status,
                record.substatus,
                record.win32_status,
                record.duration_ms,
            )
        )
        key = hashlib.sha256(canonical.encode()).hexdigest()[:32]
        return DiagnosticLog(
            key=f"{target}:{key}",
            target=target,
            time=record.timestamp,
            level=level,
            code=status,
            source=f"{source}:{record.resource_id}",
            machine_ref=None,
            request_ref=None,
            pattern=pattern,
            message=" ".join((sentence, *details)),
            pattern_inferred=False,
            elapsed_value=record.duration_ms,
            elapsed_unit="ms",
        )
