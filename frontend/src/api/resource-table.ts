import { projectHourStatistics, type UsageHourStatistics } from './hour-statistics.ts'
import { ConsoleReadError, boundedSignal, consoleResult } from './session-read.ts'
import { projectResourceAverage, type ResourceAverageHour } from './resource-average.ts'

export interface ResourceHourSelection {
  source: string
  report_ref: string
  hour_start: string
}
export interface ResourceHourRow {
  resource_ref: string
  statistics: UsageHourStatistics
  average_visible: boolean
  average: ResourceAverageHour | null
}
export interface ResourceHourReport extends ResourceHourSelection {
  hour_end: string
  source_checked_at: string
  checked_at: string
  rows: ResourceHourRow[]
  native_report_complete: boolean
  visibility_changed: boolean
  coverage: 'not_established'
  ranking_scope: 'returned_currently_visible_resources'
  continuity: 'unknown'
}
const HOUR = 3_600_000_000n
const DAY = 24n * HOUR
function refuse(): never {
  throw new Error('The resource hour table could not be verified. Refresh the selected report.')
}
function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function utc(value: unknown): { text: string; micros: bigint } {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  if (!match) refuse()
  const milliseconds = Date.parse(`${match[1]}Z`)
  if (
    !Number.isFinite(milliseconds) ||
    new Date(milliseconds).toISOString().slice(0, 19) !== match[1]
  )
    refuse()
  return {
    text: value,
    micros: BigInt(milliseconds) * 1000n + BigInt((match[2] ?? '').padEnd(6, '0')),
  }
}

export function resourceHourSelection(
  value: unknown,
  now = Date.now(),
): ResourceHourSelection | null {
  try {
    const item = object(value)
    if (
      Object.keys(item).sort().join(',') !== 'hour_start,report_ref,source' ||
      typeof item.source !== 'string' ||
      !/^[a-z][a-z0-9_-]{0,47}$/.test(item.source) ||
      typeof item.report_ref !== 'string' ||
      !/^report-[a-f0-9]{16}$/.test(item.report_ref) ||
      !Number.isSafeInteger(now)
    )
      return null
    const start = utc(item.hour_start)
    const current = BigInt(now) * 1000n
    if (
      start.micros % HOUR !== 0n ||
      start.micros + HOUR > current ||
      start.micros < current - 90n * DAY
    )
      return null
    return { source: item.source, report_ref: item.report_ref, hour_start: start.text }
  } catch {
    return null
  }
}

export function projectResourceHour(
  value: unknown,
  expected: ResourceHourSelection,
  now = Date.now(),
): ResourceHourReport {
  const selection = resourceHourSelection(expected, now)
  if (selection === null) refuse()
  const report = object(value)
  const start = utc(selection.hour_start).micros
  const end = start + HOUR
  const sourceAt = utc(report.source_checked_at)
  const readAt = utc(report.checked_at)
  if (
    report.source !== selection.source ||
    report.report_ref !== selection.report_ref ||
    utc(report.hour_start).micros !== start ||
    utc(report.hour_end).micros !== end ||
    sourceAt.micros < end ||
    readAt.micros < sourceAt.micros ||
    report.coverage !== 'not_established' ||
    report.ranking_scope !== 'returned_currently_visible_resources' ||
    report.continuity !== 'unknown' ||
    typeof report.native_report_complete !== 'boolean' ||
    typeof report.visibility_changed !== 'boolean' ||
    !Array.isArray(report.rows) ||
    report.rows.length > 40
  )
    refuse()
  let previous = ''
  const rows = report.rows.map((raw): ResourceHourRow => {
    const row = object(raw)
    if (
      typeof row.resource_ref !== 'string' ||
      !/^resource-[a-f0-9]{16}$/.test(row.resource_ref) ||
      row.resource_ref <= previous ||
      typeof row.average_visible !== 'boolean'
    )
      refuse()
    previous = row.resource_ref
    const statistics = projectHourStatistics(
      row.statistics,
      { ...selection, resource_ref: row.resource_ref },
      sourceAt.text,
      readAt.text,
    )
    if (
      utc(statistics.checked_at).micros !== readAt.micros ||
      (!row.average_visible &&
        !statistics.items.some((item) => item.state !== 'not_currently_visible')) ||
      (!row.average_visible && row.average !== undefined && row.average !== null)
    )
      refuse()
    const average = projectResourceAverage(row.average, selection.hour_start, readAt.text)
    return {
      resource_ref: row.resource_ref,
      statistics,
      average_visible: row.average_visible,
      average,
    }
  })
  if (
    rows.reduce(
      (count, row) =>
        count +
        row.statistics.items.filter((item) => item.state !== 'not_currently_visible').length +
        Number(row.average_visible),
      0,
    ) > 40
  )
    refuse()
  return {
    ...selection,
    hour_end: utc(report.hour_end).text,
    source_checked_at: sourceAt.text,
    checked_at: readAt.text,
    rows,
    native_report_complete: report.native_report_complete,
    visibility_changed: report.visibility_changed,
    coverage: 'not_established',
    ranking_scope: 'returned_currently_visible_resources',
    continuity: 'unknown',
  }
}

export const resourceTableApi = {
  read: async (
    selection: ResourceHourSelection,
    signal: AbortSignal,
  ): Promise<ResourceHourReport> => {
    const bounded = boundedSignal(signal)
    bounded.throwIfAborted()
    const parsed = resourceHourSelection(selection)
    if (parsed === null)
      throw new Error('Choose an existing report and a completed UTC hour within the last 90 days.')
    const params = new URLSearchParams({ ...parsed })
    const response = await fetch(`/api/monitoring/history/resource-hour?${params}`, {
      method: 'GET',
      credentials: 'same-origin',
      cache: 'no-store',
      signal: bounded,
      headers: { Accept: 'application/json', 'X-Console-Request': '1' },
    })
    bounded.throwIfAborted()
    let body: unknown
    try {
      body = await consoleResult<unknown>(response, { activity: false })
    } catch (error) {
      bounded.throwIfAborted()
      if (error instanceof ConsoleReadError) throw error
      refuse()
    }
    bounded.throwIfAborted()
    return projectResourceHour(body, parsed)
  },
}
