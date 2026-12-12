"""Closed metric projection; report metadata, names and resource paths stay private."""

import math

from app.monitoring.logs.log_projection import log_time, opaque_reference
from app.monitoring.usage.usage_models import ReportDescriptor, UsagePoint, UsageReportResult, UsageSeries

METRICS = {
    "RequestCount": "requests",
    "RequestsFailed": "requests",
    "RequestsTimedOut": "requests",
    "RequestMaxResponseTime": "seconds",
    "RequestAvgResponseTime": "seconds",
    "ServiceRunningInstancesMax": "instances",
}
PERIODS = ("LAST_DAY", "LAST_WEEK", "LAST_MONTH", "CUSTOM")
MAX_POINTS = 288
MAX_SERIES = 40


def report_name(value: object) -> str | None:
    if type(value) is int and 0 <= value < 10**18:
        value = str(value)
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 128
        or not value.isprintable()
        or value in (".", "..", "add", "settings")
        or any(char in value for char in "/\\%?#")
    ):
        return None
    return value


def descriptor(body: dict, target: str) -> ReportDescriptor:
    name = report_name(body.get("reportname"))
    if name is None:
        raise ValueError("The report identifier is not usable.")
    supported: set[str] = set()
    queries = body.get("queries")
    if isinstance(queries, list):
        for query in queries[:40]:
            values = query.get("metrics") if isinstance(query, dict) else None
            if isinstance(values, list):
                supported.update(
                    value for value in values[:40] if isinstance(value, str) and value in METRICS
                )
    interval = body.get("aggregationInterval")
    return ReportDescriptor(
        report_ref=opaque_reference(name, target, "report"),
        period=body.get("since") if body.get("since") in PERIODS else "unverified",
        metrics=sorted(supported),
        requested_interval_minutes=interval if type(interval) is int and 1 <= interval <= 525600 else None,
    )


def declared_series(body: dict, target: str) -> tuple[set[tuple[str, str]], bool]:
    """Expected pairs from a bounded definition, without retaining raw resource paths."""
    queries = body.get("queries")
    if not isinstance(queries, list):
        return set(), False
    expected: set[tuple[str, str]] = set()
    complete = len(queries) <= 40
    for query in queries[:40]:
        resources = query.get("resourceURIs") if isinstance(query, dict) else None
        metrics = query.get("metrics") if isinstance(query, dict) else None
        if not isinstance(resources, list) or not isinstance(metrics, list):
            complete = False
            continue
        complete = complete and len(resources) <= 40 and len(metrics) <= 40
        for resource in resources[:40]:
            if (
                not isinstance(resource, str)
                or not resource.startswith("services/")
                or len(resource) > 256
                or not resource.isprintable()
            ):
                complete = False
                continue
            for metric in metrics[:40]:
                if not isinstance(metric, str) or metric not in METRICS:
                    complete = False
                    continue
                pair = (opaque_reference(resource, target, "resource"), metric)
                if pair not in expected and len(expected) == MAX_SERIES:
                    return expected, False
                expected.add(pair)
    return expected, complete


def project_usage(body: dict, target: str, result: UsageReportResult, expected: set[tuple[str, str]]) -> None:
    report = body.get("report")
    if not isinstance(report, dict) or result.report is None:
        raise ValueError("The report data structure is not usable.")
    name = report_name(report.get("reportname"))
    if name is None or opaque_reference(name, target, "report") != result.report.report_ref:
        raise ValueError("The report data identity did not match the requested report.")
    raw_times, batches = report.get("time-slices"), report.get("report-data")
    if not isinstance(raw_times, list) or not isinstance(batches, list):
        raise ValueError("The report data structure is not usable.")
    if len(raw_times) > 10000 or len(batches) > 40:
        raise ValueError("The report data exceeded its structural bounds.")
    times = [log_time(value) for value in raw_times]
    if any(value is None for value in times) or any(b <= a for a, b in zip(times, times[1:], strict=False)):
        raise ValueError("Report slice endings must be valid increasing timestamps.")
    if len(times) > MAX_POINTS:
        result.limitations.append("Only the most recent 288 report slices are retained.")
    start = max(0, len(times) - MAX_POINTS)
    seen: set[tuple[str, str]] = set()
    scanned = 0
    for batch in batches:
        if not isinstance(batch, list):
            result.limitations.append("A malformed report query batch was omitted.")
            continue
        for series in batch:
            scanned += 1
            if scanned > MAX_SERIES:
                result.limitations.append("Report inspection is limited to 40 metric-resource series.")
                result.complete = False
                return
            if not isinstance(series, dict):
                result.limitations.append("A malformed metric series was omitted.")
                continue
            metric, resource, values = (
                series.get("metric-type"),
                series.get("resourceURI"),
                series.get("data"),
            )
            if not isinstance(metric, str) or metric not in METRICS:
                result.limitations.append(
                    "An unsupported metric was omitted; 11.5 user statistics are not supported on 11.4."
                )
                continue
            if (
                not isinstance(resource, str)
                or not resource.startswith("services/")
                or len(resource) > 256
                or not resource.isprintable()
                or not isinstance(values, list)
                or len(values) != len(times)
            ):
                result.limitations.append("A malformed resource or misaligned metric series was omitted.")
                continue
            reference = opaque_reference(resource, target, "resource")
            # Duplicate resource/metric queries are distinct report queries, not
            # additive observations. Never sum them into an inflated total.
            identity = (reference, metric)
            if identity not in expected:
                result.limitations.append(
                    "A metric-resource series outside the observed report definition was omitted."
                )
                continue
            if identity in seen:
                result.limitations.append(
                    "A repeated resource/metric query was omitted; overlapping queries are not summed."
                )
                continue
            seen.add(identity)
            points = []
            for time, raw in zip(times[start:], values[start:], strict=True):
                valid = type(raw) in (int, float) and 0 <= raw <= 10**15 and math.isfinite(raw)
                if valid and METRICS[metric] in ("requests", "instances"):
                    valid = raw == int(raw)
                points.append(
                    UsagePoint(
                        end_at=time,
                        value=float(raw) if valid else None,
                        missing=None if valid else "not_reported" if raw is None else "invalid_value",
                    )
                )
                if raw is not None and not valid:
                    limitation = "Invalid numeric samples remain missing; no substitute zero is inserted."
                    if limitation not in result.limitations:
                        result.limitations.append(limitation)
            result.series.append(
                UsageSeries(resource_ref=reference, metric=metric, unit=METRICS[metric], points=points)
            )
    if seen != expected:
        result.limitations.append("Some metric-resource series declared by the report were not observed.")
    result.complete = not result.limitations
