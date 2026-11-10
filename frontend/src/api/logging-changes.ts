import { readPortal } from './session-read.ts'

export const loggingChangeStages = [
  'reserved',
  'dispatching',
  'reported',
  'refused',
  'unknown',
  'restore_dispatching',
  'restore_reported',
  'restore_refused',
  'restore_unknown',
  'restore_claimed',
  'restore_check_failed',
  'restore_manual_required',
  'reservation_abandoned',
  'baseline_confirmed',
  'baseline_unsettled',
  'fine_confirmed',
  'source_conflict',
  'level_conflict',
  'settings_conflict',
] as const

export type LoggingChangeStage = (typeof loggingChangeStages)[number]

export interface LoggingChangeEvent {
  id: string
  action_id: string
  source: string
  stage: LoggingChangeStage
  recorded_at: string
}

export interface LoggingChanges {
  hour_start: string
  hour_end: string
  checked_at: string
  events: LoggingChangeEvent[]
  truncated: boolean
  target_association: 'not_established'
  coverage: 'not_established'
  interpretation: string[]
}

const HOUR = 3_600_000
const RETENTION = 90 * 86_400_000
const invalidResponse =
  'The recorded logging events could not be verified for the selected UTC hour.'
const invalidSelection = 'Choose a completed UTC hour within the last 90 days.'
const validId = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-f0-9]{32}$/.test(value)
const validSource = (value: unknown): value is string =>
  typeof value === 'string' && (value === 'Portal' || /^[a-z][a-z0-9_-]{0,47}$/.test(value))

function refuse(): never {
  throw new Error(invalidResponse)
}

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function utc(value: unknown): { text: string; micros: bigint; milliseconds: number } {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  if (!match) refuse()
  const milliseconds = Date.parse(value)
  if (
    !Number.isFinite(milliseconds) ||
    new Date(milliseconds).toISOString().slice(0, 19) !== match[1]
  )
    refuse()
  return {
    text: value,
    milliseconds,
    micros:
      BigInt(Math.floor(milliseconds / 1000)) * 1_000_000n +
      BigInt((match[2] ?? '').padEnd(6, '0')),
  }
}

/** Accept a normalized UTC selection; the hook supplies the shared hour-field parser. */
export function loggingChangeHour(hour: string, now = new Date(Date.now())): string | null {
  try {
    const selected = utc(hour)
    if (
      !Number.isFinite(now.getTime()) ||
      selected.micros % 3_600_000_000n !== 0n ||
      selected.milliseconds + HOUR > now.getTime() ||
      selected.milliseconds < now.getTime() - RETENTION
    )
      return null
    return new Date(selected.milliseconds).toISOString()
  } catch {
    return null
  }
}

function history(value: unknown, hour: string): LoggingChanges {
  const body = record(value)
  const start = utc(body.hour_start)
  const end = utc(body.hour_end)
  const checked = utc(body.checked_at)
  if (
    start.micros !== utc(hour).micros ||
    end.micros - start.micros !== 3_600_000_000n ||
    checked.micros < end.micros ||
    body.target_association !== 'not_established' ||
    body.coverage !== 'not_established' ||
    typeof body.truncated !== 'boolean' ||
    !Array.isArray(body.events) ||
    body.events.length > 200 ||
    (body.truncated && body.events.length !== 200) ||
    !Array.isArray(body.interpretation) ||
    body.interpretation.length > 8 ||
    body.interpretation.some(
      (note) => typeof note !== 'string' || !note.trim() || note.length > 2048,
    )
  )
    refuse()
  const identifiers = new Set<string>()
  let previous = start.micros
  const events = body.events.map((value): LoggingChangeEvent => {
    const row = record(value)
    const recorded = utc(row.recorded_at)
    if (
      !validId(row.id) ||
      !validId(row.action_id) ||
      !validSource(row.source) ||
      typeof row.stage !== 'string' ||
      !loggingChangeStages.includes(row.stage as LoggingChangeStage) ||
      identifiers.has(row.id) ||
      recorded.micros < start.micros ||
      recorded.micros >= end.micros ||
      recorded.micros < previous
    )
      refuse()
    identifiers.add(row.id)
    previous = recorded.micros
    return {
      id: row.id,
      action_id: row.action_id,
      source: row.source,
      stage: row.stage as LoggingChangeStage,
      recorded_at: recorded.text,
    }
  })
  return {
    hour_start: start.text,
    hour_end: end.text,
    checked_at: checked.text,
    events,
    truncated: body.truncated,
    target_association: 'not_established',
    coverage: 'not_established',
    interpretation: [...body.interpretation] as string[],
  }
}

export function savedLoggingActionPath(event: Pick<LoggingChangeEvent, 'action_id' | 'source'>) {
  if (!validId(event.action_id) || !validSource(event.source)) refuse()
  return `/logs?${new URLSearchParams({ loggingAction: event.action_id, loggingSource: event.source })}`
}

export const loggingChangesApi = {
  async read(hour_start: string, signal: AbortSignal): Promise<LoggingChanges> {
    signal.throwIfAborted()
    const hour = loggingChangeHour(hour_start)
    if (hour === null) throw new Error(invalidSelection)
    let result: unknown
    try {
      result = await readPortal<unknown>(
        `/api/monitoring/history/logging-changes?${new URLSearchParams({ hour_start: hour })}`,
        signal,
      )
    } catch (error) {
      signal.throwIfAborted()
      if (error instanceof SyntaxError) refuse()
      throw error
    }
    signal.throwIfAborted()
    return history(result, hour)
  },
}
