"""Roll up evidenced usage intervals without inventing finer native measurements."""

import math
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from app.monitoring.usage.rollup_models import (
    MAX_ROLLUP_BUCKETS,
    MAX_USAGE_VALUE,
    NativeUsageSlice,
    RollupLimitation,
    RollupResolution,
    UsageRollupBucket,
    UsageRollupReport,
    UsageValue,
    utc_time,
)
from app.monitoring.usage.usage_models import UsageMetric, UsageReportResult
from app.monitoring.usage.usage_projection import METRICS

# One series holds hourly native slices over the 14 raw days the store keeps
# (336) plus corrections; 5000 is still ~15x that headroom and bounds every
# merge to a list a rollup build can hold without a pathological import.
MAX_NATIVE_SLICES = 5000
MAX_BUCKET_TOUCHES = 100000
COUNT_METRICS = {"RequestCount", "RequestsFailed", "RequestsTimedOut"}
WeightIndex = dict[tuple[datetime | None, datetime], NativeUsageSlice]


def project_native_usage(report: UsageReportResult) -> list[NativeUsageSlice]:
    """Project an existing report; never join endings from different collections."""
    if report.report is None:
        return []
    if len(report.series) > 40 or any(len(series.points) > 288 for series in report.series):
        raise ValueError("The usage report exceeds native projection bounds.")
    observed_at = utc_time(report.checked_at)
    slices: list[NativeUsageSlice] = []
    for series in report.series:
        previous = None
        for point in series.points:
            end_at = utc_time(point.end_at)
            if previous is not None and end_at <= previous:
                raise ValueError("Native usage endings must increase within each series.")
            value = point.value
            missing = point.missing
            if series.unit != METRICS[series.metric]:
                value, missing = None, "invalid_unit"
            elif value is None:
                missing = missing or "not_reported"
            elif (
                type(value) not in (int, float)
                or not 0 <= value <= MAX_USAGE_VALUE
                or not math.isfinite(value)
                or (series.metric in COUNT_METRICS | {"ServiceRunningInstancesMax"} and value != int(value))
                or missing is not None
            ):
                value, missing = None, "invalid_value"
            elif series.metric in COUNT_METRICS | {"ServiceRunningInstancesMax"}:
                value = int(value)
            slices.append(
                NativeUsageSlice(
                    source=report.target,
                    report_ref=report.report.report_ref,
                    resource_ref=series.resource_ref,
                    metric=series.metric,
                    unit=series.unit,
                    start_at=previous,
                    end_at=end_at,
                    observed_at=observed_at,
                    value=value,
                    missing=missing,
                    report_complete=report.complete,
                )
            )
            previous = end_at
    return merge_native_slices((), slices)


def _slice_key(item: NativeUsageSlice) -> tuple:
    return item.source, item.report_ref, item.resource_ref, item.metric, item.end_at


def merge_native_slices(
    existing: Sequence[NativeUsageSlice], observed: Sequence[NativeUsageSlice]
) -> list[NativeUsageSlice]:
    """Latest observation replaces a slice, including corrections and missing data."""
    if len(existing) + len(observed) > MAX_NATIVE_SLICES * 2:
        raise ValueError("Native usage observations exceed the bounded merge size.")
    latest: dict[tuple, NativeUsageSlice] = {}
    for item in (*existing, *observed):
        key = _slice_key(item)
        previous = latest.get(key)
        if previous is None or item.observed_at > previous.observed_at:
            latest[key] = item
        elif item.observed_at == previous.observed_at and item != previous:
            # Equal-time contradictory captures have no evidenced winner.
            latest[key] = previous.model_copy(
                update={
                    "value": None,
                    "missing": "ambiguous_observation",
                    "start_at": previous.start_at if previous.start_at == item.start_at else None,
                    "report_complete": False,
                    "unit": previous.unit if previous.unit == item.unit else "unverified",
                }
            )
        if len(latest) > MAX_NATIVE_SLICES:
            raise ValueError("Native usage slices exceed the bounded merge size.")
    return sorted(latest.values(), key=_slice_key)


def _series_key(item: NativeUsageSlice) -> tuple:
    return item.source, item.report_ref, item.resource_ref, item.metric


def _microseconds(duration: timedelta) -> int:
    return (duration.days * 86400 + duration.seconds) * 1000000 + duration.microseconds


class UsageRollupBuilder:
    """Build one metric series per call so native resources are never pooled."""

    def build(
        self,
        slices: Sequence[NativeUsageSlice],
        resolution: RollupResolution,
        from_time: datetime,
        to_time: datetime,
        *,
        request_counts: Sequence[NativeUsageSlice] = (),
    ) -> UsageRollupReport:
        start, stop, width, count = self._window(resolution, from_time, to_time)
        merged = merge_native_slices((), slices)
        if not merged or len({_series_key(item) for item in merged}) != 1:
            raise ValueError("Rollups require exactly one evidenced native metric series.")
        identity = merged[0]
        counts = self._weights(identity, request_counts)
        groups: list[list[NativeUsageSlice]] = [[] for _ in range(count)]
        excluded: list[list[tuple[NativeUsageSlice, RollupLimitation]]] = [[] for _ in range(count)]
        touches = 0
        for item in merged:
            if item.start_at is None:
                if start < item.end_at <= stop:
                    index = (item.end_at - start - timedelta(microseconds=1)) // width
                    touches += 1
                    if touches > MAX_BUCKET_TOUCHES:
                        raise ValueError("Native usage intervals exceed the bounded bucket work size.")
                    excluded[index].append((item, "unknown_slice_start"))
                continue
            left, right = max(start, item.start_at), min(stop, item.end_at)
            if left >= right:
                continue
            first = (left - start) // width
            last = (right - start - timedelta(microseconds=1)) // width
            touches += last - first + 1
            if touches > MAX_BUCKET_TOUCHES:
                raise ValueError("Native usage intervals exceed the bounded bucket work size.")
            bucket_start = start + first * width
            if first == last and bucket_start <= item.start_at and item.end_at <= bucket_start + width:
                groups[first].append(item)
            else:
                for index in range(first, last + 1):
                    excluded[index].append((item, "interval_crosses_bucket"))
        buckets = [
            self._bucket(
                start + index * width, width, groups[index], excluded[index], counts, identity.metric
            )
            for index in range(count)
        ]
        return UsageRollupReport(
            **identity.model_dump(include={"source", "report_ref", "resource_ref", "metric"}),
            unit=METRICS[identity.metric],
            resolution=resolution,
            from_time=start,
            to_time=stop,
            complete=all(bucket.complete for bucket in buckets),
            buckets=buckets,
        )

    @staticmethod
    def _window(
        resolution: RollupResolution, from_time: datetime, to_time: datetime
    ) -> tuple[datetime, datetime, timedelta, int]:
        if resolution not in ("five_minutes", "hourly"):
            raise ValueError("Unsupported usage rollup resolution.")
        start, stop = utc_time(from_time), utc_time(to_time)
        minutes = 5 if resolution == "five_minutes" else 60
        width = timedelta(minutes=minutes)
        for value in (start, stop):
            if value.minute % minutes or value.second or value.microsecond:
                raise ValueError("Rollup bounds must align to UTC bucket boundaries.")
        duration = stop - start
        count = duration // width
        if duration <= timedelta(0) or count > MAX_ROLLUP_BUCKETS:
            raise ValueError("Rollup windows must increase within the bounded bucket count.")
        return start, stop, width, count

    @staticmethod
    def _weights(identity: NativeUsageSlice, request_counts: Sequence[NativeUsageSlice]) -> WeightIndex:
        counts = merge_native_slices((), request_counts)
        expected = identity.source, identity.report_ref, identity.resource_ref, "RequestCount"
        if any(_series_key(item) != expected for item in counts):
            raise ValueError("Average weights require the same native report and resource.")
        disjoint, _ = UsageRollupBuilder.disjoint([item for item in counts if item.start_at is not None])
        return {(item.start_at, item.end_at): item for item in disjoint}

    @staticmethod
    def disjoint(
        items: Sequence[NativeUsageSlice],
    ) -> tuple[list[NativeUsageSlice], list[NativeUsageSlice]]:
        """Split slices into non-overlapping and overlapping clusters; the public
        split used by rollup weights and bucketing."""
        accepted: list[NativeUsageSlice] = []
        overlapping: list[NativeUsageSlice] = []
        cluster: list[NativeUsageSlice] = []
        latest_end = None
        for item in sorted(items, key=lambda row: (row.start_at, row.end_at)):
            if cluster and item.start_at >= latest_end:
                (accepted if len(cluster) == 1 else overlapping).extend(cluster)
                cluster = []
            cluster.append(item)
            latest_end = max(latest_end, item.end_at) if len(cluster) > 1 else item.end_at
        (accepted if len(cluster) == 1 else overlapping).extend(cluster)
        return accepted, overlapping

    def _bucket(
        self,
        start: datetime,
        width: timedelta,
        candidates: list[NativeUsageSlice],
        excluded: list[tuple[NativeUsageSlice, RollupLimitation]],
        counts: WeightIndex,
        metric: UsageMetric,
    ) -> UsageRollupBucket:
        accepted, overlapping = self.disjoint(candidates)
        limitations = {reason for _, reason in excluded}
        if overlapping:
            limitations.add("overlapping_native_intervals")
        all_items = candidates + [item for item, _ in excluded]
        missing = sum(item.value is None for item in all_items)
        if missing:
            limitations.add("missing_native_value")
        if any(not item.report_complete for item in all_items):
            limitations.add("incomplete_native_report")
        values = [item for item in accepted if item.value is not None]
        covered = sum(_microseconds(item.end_at - item.start_at) for item in values)
        if not all_items:
            limitations.add("no_native_slices")
        elif covered != _microseconds(width):
            limitations.add("uncovered_bucket_time")
        value, aggregate_limitations = self._aggregate(values, counts, metric)
        limitations.update(aggregate_limitations)
        # Missing averages cannot become a seemingly valid average of the rest.
        if metric == "RequestAvgResponseTime" and missing:
            value = None
        return UsageRollupBucket(
            start_at=start,
            end_at=start + width,
            value=value,
            complete=not limitations and value is not None,
            covered_seconds=covered / 1000000,
            native_slices=len(all_items),
            missing_slices=missing,
            excluded_slices=len(excluded) + len(overlapping),
            limitations=sorted(limitations),
        )

    @staticmethod
    def _aggregate(
        values: Sequence[NativeUsageSlice], counts: WeightIndex, metric: UsageMetric
    ) -> tuple[UsageValue, set[RollupLimitation]]:
        if not values:
            return None, set()
        if metric in COUNT_METRICS:
            total = sum(int(item.value) for item in values)
            return (None, {"numeric_bound_exceeded"}) if total > MAX_USAGE_VALUE else (total, set())
        if metric == "ServiceRunningInstancesMax":
            return max(int(item.value) for item in values), set()
        if metric != "RequestAvgResponseTime":
            return max(item.value for item in values), set()
        with localcontext() as context:
            context.prec = 40
            total_weight = 0
            weighted = Decimal(0)
            for item in values:
                weight = counts.get((item.start_at, item.end_at))
                if weight is None or weight.value is None or weight.unit != "requests":
                    return None, {"request_count_weight_missing"}
                if not weight.report_complete:
                    return None, {"request_count_weight_missing", "incomplete_native_report"}
                total_weight += int(weight.value)
                weighted += Decimal(str(item.value)) * int(weight.value)
            if total_weight > MAX_USAGE_VALUE:
                return None, {"numeric_bound_exceeded"}
            if total_weight == 0:
                return None, {"zero_request_count_weight"}
            return float(weighted / total_weight), set()
