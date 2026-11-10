import {
  hourEvidenceDescriptions,
  hourEvidenceSelection,
  type HourInvestigationResult,
} from '../../api/hour-investigation.ts'
import {
  loggingChangeStages,
  savedLoggingActionPath,
  type LoggingChangeStage,
} from '../../api/logging-changes.ts'
import { metricCaptureHistory } from '../../api/metric-history-validation.ts'
import { comparisonBoundaryMatches } from '../../api/baseline-boundary.ts'
import { projectHourStatistics, type UsageHourStatistics } from '../../api/hour-statistics.ts'

export interface HourEvidenceInterval {
  start_at: string
  end_at: string
  value_seconds: number | null
  eligible: boolean
  retained_at: string | null
}
export type HourEvidencePoint =
  | {
      id: string
      lane: 'server_log'
      at: string
      axis: 'native_event_time'
      source: string
      level: 'WARNING' | 'SEVERE'
      code: number | null
      elapsed_ms: number | null
    }
  | {
      id: string
      lane: 'metric_capture'
      at: string
      axis: 'console_capture_time'
      source: string
      kind: 'host' | 'database'
      sampled_at: string | null
      sample_outside_hour: boolean | null
      availability: string
      source_complete: boolean
      cpu_percent: number | null
      database_values: {
        name: string
        exact_value: string | null
        unit: string
        kind: 'counter' | 'gauge'
      }[]
    }
  | {
      id: string
      lane: 'console_audit'
      at: string
      axis: 'console_recorded_time'
      source: string
      stage: LoggingChangeStage
      action_path: string
    }

export interface HourEvidenceRows {
  hour_statistics?: UsageHourStatistics | null
  hour_start: string
  hour_end: string
  checked_at: string
  baseline_since: string | null
  boundary_basis: 'operator_declared' | 'not_supplied'
  interval: HourEvidenceInterval | null
  points: HourEvidencePoint[]
  gaps: { section: 'native' | 'metric' | 'audit'; description: string }[]
  native_trace_id: string | null
  native_logs_scanned: number | null
  native_logs_partial: boolean | null
  audit_truncated: boolean | null
  read_times: { native: string | null; metric: string | null; audit: string | null }
}

function refuse(): never {
  throw new Error('The selected-hour evidence fields could not be verified.')
}
function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function utc(value: unknown): { text: string; micros: bigint } {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  const millis = Date.parse(value)
  if (
    !match ||
    !Number.isFinite(millis) ||
    new Date(millis).toISOString().slice(0, 19) !== match[1]
  )
    refuse()
  return {
    text: value,
    micros:
      BigInt(Math.floor(millis / 1000)) * 1_000_000n + BigInt((match[2] ?? '').padEnd(6, '0')),
  }
}
function numeric(value: unknown, maximum: number, integer = false): number | null {
  return value === null
    ? null
    : typeof value === 'number' &&
        Number.isFinite(value) &&
        value >= 0 &&
        value <= maximum &&
        (!integer || Number.isInteger(value))
      ? value
      : refuse()
}
function inHour(value: unknown, start: bigint, end: bigint): string {
  const time = utc(value)
  return time.micros >= start && time.micros < end ? time.text : refuse()
}
const hex = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-f0-9]{32}$/.test(value)
const alias = (value: unknown): value is string =>
  typeof value === 'string' && (value === 'Portal' || /^[a-z][a-z0-9_-]{0,47}$/.test(value))

/** Render only this allowlist. Returned endpoint objects and arbitrary messages never become rows. */
export function buildHourEvidenceRows(result: HourInvestigationResult): HourEvidenceRows {
  const selected = hourEvidenceSelection(result.selection, Date.parse(utc(result.checked_at).text))
  if (selected === null) refuse()
  const start = utc(selected.hour_start)
  const end = start.micros + 3_600_000_000n
  const rows: HourEvidenceRows = {
    hour_statistics: null,
    hour_start: selected.hour_start,
    hour_end: new Date(Date.parse(selected.hour_start) + 3_600_000).toISOString(),
    checked_at: result.checked_at,
    baseline_since: selected.baseline_since ?? null,
    boundary_basis: selected.baseline_since ? 'operator_declared' : 'not_supplied',
    interval: null,
    points: [],
    gaps: [],
    native_trace_id: null,
    native_logs_scanned: null,
    native_logs_partial: null,
    audit_truncated: null,
    read_times: { native: null, metric: null, audit: null },
  }
  if (result.native.state === 'available') {
    try {
      const native = object(result.native.data)
      const report = object(native.report)
      const comparison = object(report.comparison)
      const value = object(comparison.selected)
      const logs = object(report.logs)
      const observed = object(logs.result)
      if (
        comparison.source !== selected.source ||
        comparison.report_ref !== selected.report_ref ||
        comparison.resource_ref !== selected.resource_ref ||
        comparison.metric !== 'RequestAvgResponseTime' ||
        comparison.unit !== 'seconds' ||
        comparison.resolution !== 'hourly' ||
        comparison.continuity !== 'unknown' ||
        !comparisonBoundaryMatches(
          comparison,
          selected.baseline_since ?? null,
          selected.hour_start,
        ) ||
        report.source_association !== 'unknown' ||
        utc(comparison.hour_start).micros !== start.micros ||
        utc(comparison.hour_end).micros !== end ||
        utc(value.start_at).micros !== start.micros ||
        utc(value.end_at).micros !== end ||
        typeof value.eligible !== 'boolean' ||
        observed.target !== selected.source ||
        utc(logs.from_time).micros !== start.micros ||
        utc(logs.to_time).micros !== end ||
        typeof observed.complete !== 'boolean' ||
        !Number.isInteger(observed.scanned) ||
        Number(observed.scanned) < 0 ||
        Number(observed.scanned) > 600 ||
        !Array.isArray(observed.logs) ||
        observed.logs.length > 600 ||
        observed.logs.length > Number(observed.scanned)
      )
        refuse()
      const seconds = numeric(value.value_seconds, 10 ** 15)
      if (value.eligible !== (seconds !== null)) refuse()
      const retained = value.observed_at === null ? null : utc(value.observed_at)
      if ((value.eligible && retained === null) || (retained !== null && retained.micros < end))
        refuse()
      utc(comparison.source_checked_at)
      utc(logs.checked_at)
      const nativeRead = utc(report.checked_at).text
      const nativePoints = observed.logs.map((raw, index): HourEvidencePoint => {
        const log = object(raw)
        if (
          log.target !== selected.source ||
          (log.level !== 'WARNING' && log.level !== 'SEVERE') ||
          (log.elapsed_unit !== 'ms' && log.elapsed_unit !== 'unverified')
        )
          refuse()
        const elapsed = numeric(log.elapsed_value, 86_400_000)
        return {
          id: `server:${index}`,
          lane: 'server_log',
          at: inHour(log.time, start.micros, end),
          axis: 'native_event_time',
          source: selected.source,
          level: log.level as 'WARNING' | 'SEVERE',
          code: numeric(log.code, 999_999, true),
          elapsed_ms: log.elapsed_unit === 'ms' ? elapsed : null,
        }
      })
      rows.interval = {
        start_at: utc(value.start_at).text,
        end_at: utc(value.end_at).text,
        value_seconds: seconds,
        eligible: value.eligible,
        retained_at: retained?.text ?? null,
      }
      rows.points.push(...nativePoints)
      rows.native_trace_id = hex(native.traceId) ? native.traceId : null
      rows.native_logs_scanned = Number(observed.scanned)
      rows.native_logs_partial = !observed.complete
      rows.read_times.native = nativeRead
      if (report.hour_statistics !== undefined && report.hour_statistics !== null) {
        try {
          rows.hour_statistics = projectHourStatistics(
            report.hour_statistics,
            selected,
            utc(comparison.source_checked_at).text,
            nativeRead,
          )
        } catch {
          // An invalid optional statistics section cannot replace or invalidate
          // independently verified average/log evidence; render its fixed gap.
          rows.hour_statistics = null
        }
      }
      if (!observed.complete)
        rows.gaps.push({
          section: 'native',
          description:
            'The Server log read was partial. Missing events and empty results do not establish health.',
        })
      if (!value.eligible)
        rows.gaps.push({
          section: 'native',
          description: 'A complete retained native hourly average is unavailable.',
        })
    } catch {
      rows.gaps.push({ section: 'native', description: hourEvidenceDescriptions.native })
    }
  } else rows.gaps.push({ section: 'native', description: hourEvidenceDescriptions.native })

  if (result.metric.state === 'available') {
    try {
      if (selected.metric === null) refuse()
      const metric = metricCaptureHistory(
        result.metric.data,
        selected.metric.kind,
        selected.metric.source,
        selected.hour_start,
      )
      if (utc(metric.hour_start).micros !== start.micros || utc(metric.hour_end).micros !== end)
        refuse()
      const metricRead = utc(metric.checked_at).text
      const metricPoints = metric.snapshots.map((capture): HourEvidencePoint => {
        const sampled = capture.sampled_at === null ? null : utc(capture.sampled_at)
        utc(capture.checked_at)
        if (capture.windows !== null) utc(capture.windows.checked_at)
        if (capture.stats_reset_at !== null) utc(capture.stats_reset_at)
        return {
          id: `metric:${capture.id}`,
          lane: 'metric_capture',
          at: inHour(capture.collected_at, start.micros, end),
          axis: 'console_capture_time',
          source: selected.metric!.source,
          kind: selected.metric!.kind,
          sampled_at: sampled?.text ?? null,
          sample_outside_hour:
            sampled === null ? null : sampled.micros < start.micros || sampled.micros >= end,
          availability: capture.availability,
          source_complete: capture.source_complete,
          cpu_percent: capture.windows?.cpu.utilization_percent ?? null,
          database_values: capture.database_metrics.map((item) => ({
            name: item.name,
            exact_value: item.exact_value,
            unit: item.unit,
            kind: item.kind,
          })),
        }
      })
      rows.points.push(...metricPoints)
      rows.read_times.metric = metricRead
      if (!metricPoints.length)
        rows.gaps.push({
          section: 'metric',
          description:
            'No retained captures were returned for this capture hour. Continuous coverage is not established.',
        })
    } catch {
      rows.gaps.push({ section: 'metric', description: hourEvidenceDescriptions.metric })
    }
  } else {
    const description =
      result.metric.state === 'not_selected'
        ? hourEvidenceDescriptions.not_selected
        : result.metric.state === 'outside_retention'
          ? hourEvidenceDescriptions.outside_retention
          : hourEvidenceDescriptions.metric
    rows.gaps.push({ section: 'metric', description })
  }
  if (result.audit.state === 'available') {
    try {
      const audit = result.audit.data
      if (
        utc(audit.hour_start).micros !== start.micros ||
        utc(audit.hour_end).micros !== end ||
        audit.target_association !== 'not_established' ||
        audit.coverage !== 'not_established' ||
        typeof audit.truncated !== 'boolean' ||
        !Array.isArray(audit.events) ||
        audit.events.length > 200 ||
        (audit.truncated && audit.events.length !== 200)
      )
        refuse()
      const auditRead = utc(audit.checked_at).text
      const ids = new Set<string>()
      const auditPoints = audit.events.map((event): HourEvidencePoint => {
        if (
          !hex(event.id) ||
          !hex(event.action_id) ||
          !alias(event.source) ||
          !loggingChangeStages.includes(event.stage) ||
          ids.has(event.id)
        )
          refuse()
        ids.add(event.id)
        return {
          id: `audit:${event.id}`,
          lane: 'console_audit',
          at: inHour(event.recorded_at, start.micros, end),
          axis: 'console_recorded_time',
          source: event.source,
          stage: event.stage,
          action_path: savedLoggingActionPath(event),
        }
      })
      rows.points.push(...auditPoints)
      rows.audit_truncated = audit.truncated
      rows.read_times.audit = auditRead
      if (audit.truncated)
        rows.gaps.push({
          section: 'audit',
          description:
            'Recorded Console events are truncated at 200. Other operators and outside changes are excluded.',
        })
      if (!auditPoints.length)
        rows.gaps.push({
          section: 'audit',
          description:
            'No private Console events were returned. Other operators and outside changes are excluded.',
        })
    } catch {
      rows.gaps.push({ section: 'audit', description: hourEvidenceDescriptions.audit })
    }
  } else rows.gaps.push({ section: 'audit', description: hourEvidenceDescriptions.audit })
  rows.points = rows.points
    .map((point, index) => ({ point, index, at: utc(point.at).micros }))
    .sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : a.index - b.index))
    .map(({ point }) => point)
  return rows
}
