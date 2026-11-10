import { authApi } from './auth.ts'
import { ConsoleReadError } from './session-read.ts'
import { readPrivateAlert } from './alerts.ts'
import { object, id, integer, time, refused } from './alert-contract-values.ts'

export const FAILURE_START_MAX = 10000
export const jobKindNames = {
  portal_health: 'Public Portal health collection',
  enterprise_inventory: 'Enterprise inventory collection',
  monitoring_collection: 'Monitoring collection',
  metric_collection: 'Metric collection',
}
export interface JobFailure {
  id: string
  kind: keyof typeof jobKindNames
  attempt: number
  created_at: string
  started_at: string
  finished_at: string
  trace_evidence: 'matched_failed' | 'missing' | 'inconsistent'
  trace_id: string | null
}
export interface JobFailurePage {
  records: JobFailure[]
  start: number
  next_start: number
  examined: number
  limited: boolean
  at_limit: boolean
  checked_at: string
}
function instant(value: string): bigint {
  const fraction = /\.(\d{1,6})/.exec(value)?.[1] ?? ''
  return BigInt(Date.parse(value.slice(0, 19) + 'Z')) * 1000n + BigInt(fraction.padEnd(6, '0'))
}
export function parseJobFailure(value: unknown, checked: string): JobFailure {
  const row = object(value)
  if (
    typeof row.kind !== 'string' ||
    !Object.hasOwn(jobKindNames, row.kind) ||
    typeof row.trace_evidence !== 'string' ||
    !['matched_failed', 'missing', 'inconsistent'].includes(row.trace_evidence)
  )
    throw refused()
  const created = time(row.created_at),
    started = time(row.started_at),
    finished = time(row.finished_at)
  const traceId = row.trace_id === null ? null : id(row.trace_id)
  if (
    instant(created) > instant(started) ||
    instant(started) > instant(finished) ||
    instant(finished) > instant(checked) ||
    (row.trace_evidence === 'matched_failed') !== (traceId !== null)
  )
    throw refused()
  return {
    id: id(row.id),
    kind: row.kind as JobFailure['kind'],
    attempt: integer(row.attempt, 1, 5),
    created_at: created,
    started_at: started,
    finished_at: finished,
    trace_evidence: row.trace_evidence as JobFailure['trace_evidence'],
    trace_id: traceId,
  }
}
export function parseJobFailuresPage(value: unknown, start: number): JobFailurePage {
  const row = object(value)
  if (
    !Array.isArray(row.records) ||
    row.records.length > 20 ||
    typeof row.limited !== 'boolean' ||
    typeof row.at_limit !== 'boolean'
  )
    throw refused()
  const actual = integer(row.start, 0, FAILURE_START_MAX),
    next = row.next_start === -1 ? -1 : integer(row.next_start, 0, FAILURE_START_MAX),
    examined = integer(row.examined, 0, 20),
    checked = time(row.checked_at),
    records = row.records.map((item) => parseJobFailure(item, checked))
  const limited =
    row.at_limit ||
    records.length < examined ||
    records.some((item) => item.trace_evidence !== 'matched_failed')
  if (
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    records.length > examined ||
    ((next !== -1 || row.at_limit) && examined !== 20) ||
    limited !== row.limited ||
    (row.at_limit && (actual !== FAILURE_START_MAX || next !== -1)) ||
    new Set(records.map((item) => item.id)).size !== records.length ||
    records.some((item, index) => {
      if (!index) return false
      const previous = records[index - 1],
        order = instant(previous.finished_at) - instant(item.finished_at)
      return order < 0n || (order === 0n && previous.id < item.id)
    })
  )
    throw refused()
  return {
    records,
    start: actual,
    next_start: next,
    examined,
    limited: row.limited,
    at_limit: row.at_limit,
    checked_at: checked,
  }
}
export const jobFailuresApi = {
  page: async (context: string, start: number, signal: AbortSignal): Promise<JobFailurePage> => {
    integer(start, 0, FAILURE_START_MAX)
    if (start % 20) throw refused()
    const verify = async () => {
      signal.throwIfAborted()
      const session = await authApi.session(signal)
      signal.throwIfAborted()
      if (session.state !== 'authenticated' || session.context_id !== context)
        throw new Error('The signed-in account changed. Load your saved job failures again.')
    }
    await verify()
    const fallback =
      'Saved job failure evidence is unavailable. This does not establish system health.'
    let value: unknown
    try {
      value = await readPrivateAlert<unknown>(
        '/api/alerts/job-failures?start=' + start,
        signal,
        fallback,
      )
    } catch (error) {
      signal.throwIfAborted()
      if (error instanceof ConsoleReadError) throw new ConsoleReadError(error.status, fallback)
      throw new Error(fallback)
    }
    await verify()
    return parseJobFailuresPage(value, start)
  },
}
