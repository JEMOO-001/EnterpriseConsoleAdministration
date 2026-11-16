import { ConsoleReadError, boundedSignal, consoleResult } from './session-read.ts'
import { cohortVersion } from './cohort-types.ts'
import { validCohortAlias, validCohortTrace } from './cohort-projection.ts'
import { cohortProbesApi } from './cohort-probes.ts'
import type { CohortReport } from './cohort-types.ts'

export type CaptureOperationStatus =
  'running' | 'succeeded' | 'failed' | 'cancelled' | 'interrupted'
export interface CohortHistoryItem {
  trace_id: string
  probe: string
  source: string
  started_at: string
  finished_at: string | null
  status: CaptureOperationStatus
}
export interface CohortHistory {
  version: typeof cohortVersion
  hour_start: string
  hour_end: string
  checked_at: string
  retention_days: number
  items: CohortHistoryItem[]
  truncated: boolean
  unverified_records: boolean
  time_basis: 'console_capture_started_at'
  query_evidence: 'not_evaluated'
  target_association: 'not_established'
  coverage: 'not_established'
}

const invalid = 'The saved capture history could not be verified.'
const unavailable =
  'Saved capture history is unavailable. Choose a completed hour within retained history.'
const statuses: CaptureOperationStatus[] = [
  'running',
  'succeeded',
  'failed',
  'cancelled',
  'interrupted',
]
function refuse(): never {
  throw new Error(invalid)
}
function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function utc(value: unknown): { text: string; micros: bigint } {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  if (!match || Number(match[1].slice(0, 4)) < 1) refuse()
  const ms = Date.parse(`${match[1]}Z`)
  if (!Number.isFinite(ms) || new Date(ms).toISOString().slice(0, 19) !== match[1]) refuse()
  return { text: value, micros: BigInt(ms) * 1000n + BigInt((match[2] ?? '').padEnd(6, '0')) }
}

/** Public read selection only. Captures in the current hour are not complete-hour history. */
export function cohortHistoryHour(value: string, now = Date.now()): string {
  const time = utc(value)
  if (!Number.isFinite(now)) refuse()
  const current = BigInt(Math.trunc(now)) * 1000n
  if (
    time.micros % 3_600_000_000n !== 0n ||
    time.micros + 3_600_000_000n > current ||
    time.micros < current - 30n * 86_400_000_000n
  )
    throw new Error('Choose a completed UTC hour within the last 30 days and configured retention.')
  return new Date(Number(time.micros / 1000n)).toISOString()
}

export function projectCohortHistory(value: unknown, selectedHour: string): CohortHistory {
  const body = object(value)
  const start = utc(selectedHour).micros
  const end = start + 3_600_000_000n
  const checked = utc(body.checked_at)
  if (
    body.version !== cohortVersion ||
    utc(body.hour_start).micros !== start ||
    utc(body.hour_end).micros !== end ||
    start % 3_600_000_000n !== 0n ||
    checked.micros < end ||
    typeof body.retention_days !== 'number' ||
    !Number.isInteger(body.retention_days) ||
    body.retention_days < 1 ||
    body.retention_days > 30 ||
    start < checked.micros - BigInt(body.retention_days) * 86_400_000_000n ||
    !Array.isArray(body.items) ||
    body.items.length > 200 ||
    typeof body.truncated !== 'boolean' ||
    typeof body.unverified_records !== 'boolean' ||
    body.time_basis !== 'console_capture_started_at' ||
    body.query_evidence !== 'not_evaluated' ||
    body.target_association !== 'not_established' ||
    body.coverage !== 'not_established'
  )
    refuse()
  const seen = new Set<string>()
  let previous: { at: bigint; id: string } | null = null
  const items = body.items.map((raw): CohortHistoryItem => {
    const item = object(raw)
    if (
      typeof item.trace_id !== 'string' ||
      !validCohortTrace(item.trace_id) ||
      seen.has(item.trace_id) ||
      typeof item.probe !== 'string' ||
      !validCohortAlias(item.probe) ||
      typeof item.source !== 'string' ||
      !validCohortAlias(item.source) ||
      !statuses.includes(item.status as CaptureOperationStatus)
    )
      refuse()
    const started = utc(item.started_at)
    const finished = item.finished_at === null ? null : utc(item.finished_at)
    if (
      started.micros < start ||
      started.micros >= end ||
      (item.status === 'running') !== (finished === null) ||
      (finished !== null &&
        (finished.micros < started.micros || finished.micros > checked.micros)) ||
      (previous !== null &&
        (started.micros < previous.at ||
          (started.micros === previous.at && item.trace_id <= previous.id)))
    )
      refuse()
    seen.add(item.trace_id)
    previous = { at: started.micros, id: item.trace_id }
    return {
      trace_id: item.trace_id,
      probe: item.probe,
      source: item.source,
      started_at: started.text,
      finished_at: finished?.text ?? null,
      status: item.status as CaptureOperationStatus,
    }
  })
  return {
    version: cohortVersion,
    hour_start: utc(body.hour_start).text,
    hour_end: utc(body.hour_end).text,
    checked_at: checked.text,
    retention_days: body.retention_days,
    items,
    truncated: body.truncated,
    unverified_records: body.unverified_records,
    time_basis: 'console_capture_started_at',
    query_evidence: 'not_evaluated',
    target_association: 'not_established',
    coverage: 'not_established',
  }
}

export const cohortHistoryApi = {
  async readSaved(item: CohortHistoryItem, signal: AbortSignal): Promise<CohortReport> {
    const bounded = boundedSignal(signal)
    bounded.throwIfAborted()
    const started = utc(item.started_at).micros
    const report = await cohortProbesApi.read(item.trace_id, item.probe, item.source, bounded)
    bounded.throwIfAborted()
    if (utc(report.started_at).micros !== started) refuse()
    return report
  },
  async read(hour: string, signal: AbortSignal): Promise<CohortHistory> {
    const bounded = boundedSignal(signal)
    bounded.throwIfAborted()
    const selected = cohortHistoryHour(hour)
    let response: Response
    try {
      response = await fetch(
        `/api/performance/cohort-probes/history?${new URLSearchParams({ hour_start: selected })}`,
        {
          method: 'GET',
          signal: bounded,
          credentials: 'same-origin',
          cache: 'no-store',
          headers: { Accept: 'application/json', 'X-Console-Request': '1' },
        },
      )
    } catch {
      bounded.throwIfAborted()
      throw new Error(unavailable)
    }
    bounded.throwIfAborted()
    let body: unknown
    try {
      body = await consoleResult<unknown>(response, {
        activity: false,
        fallbackMessage: unavailable,
      })
    } catch (error) {
      bounded.throwIfAborted()
      if (error instanceof ConsoleReadError)
        throw new ConsoleReadError(
          error.status,
          error.status === 401
            ? 'Your Console session ended. Sign in to browse private capture history.'
            : unavailable,
        )
      throw new Error(invalid)
    }
    bounded.throwIfAborted()
    const result = projectCohortHistory(body, selected)
    bounded.throwIfAborted()
    return result
  },
}
