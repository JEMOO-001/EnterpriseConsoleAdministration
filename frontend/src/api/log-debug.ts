import { authApi } from './auth.ts'
import { consoleResult } from './session-read.ts'

type LogLevel = 'OFF' | 'SEVERE' | 'WARNING' | 'INFO' | 'FINE' | 'VERBOSE' | 'DEBUG'
type Attempt = 'not_started' | 'unrecorded' | 'reported' | 'refused' | 'unknown'
type Evidence =
  | 'baseline_confirmed'
  | 'baseline_unsettled'
  | 'fine_confirmed'
  | 'source_conflict'
  | 'level_conflict'
  | 'settings_conflict'
type ActionState =
  | 'preview'
  | 'reserved'
  | 'dispatching'
  | 'needs_recheck'
  | 'active'
  | 'conflict'
  | 'restored'
  | 'restoring'
  | 'restore_recheck'
  | 'not_applied'
type RecoveryBlock =
  'attempt_limit' | 'configuration_rejected' | 'authority_unverified' | 'invalid_settings'

export interface LogDebugPreview {
  id: string
  source: string
  captured_at: string
  created_at: string
  expires_at: string
  previous_level: LogLevel
  requested_level: 'FINE'
  window_seconds: 900
  max_log_file_age_days: number
  max_error_reports_count: number | null
  directory_preserved: true
  restoration_required: true
  impact: 'Portal-wide logging change' | 'Server-site-wide logging change'
}

export interface LogDebugStatus {
  id: string
  source: string
  state: ActionState
  captured_at: string
  created_at: string
  expires_at: string
  updated_at: string
  previous_level: LogLevel
  requested_level: 'FINE'
  restore_due_at: string | null
  overdue: boolean
  original_attempt: Attempt
  restoration_attempt: Attempt
  evidence_code: Evidence | null
  evidence_at: string | null
  current_level: LogLevel | null
  manual_required: boolean
  recovery_failure_count: number
  next_check_at: string | null
  recovery_block_reason: RecoveryBlock | null
}

export type LogDebugResponse<T> = { data: T; traceId: string | null }

const base = '/api/monitoring/log-debug'
const fallbackMessage =
  'The Console could not confirm this logging request. Read its saved status before taking another action.'
const invalidResponse =
  'The Console did not return valid evidence for the selected logging action. Read its saved status before taking another action.'
const levels = ['OFF', 'SEVERE', 'WARNING', 'INFO', 'FINE', 'VERBOSE', 'DEBUG']
const attempts = ['not_started', 'unrecorded', 'reported', 'refused', 'unknown']
const states = [
  'preview',
  'reserved',
  'dispatching',
  'needs_recheck',
  'active',
  'conflict',
  'restored',
  'restoring',
  'restore_recheck',
  'not_applied',
]
const evidenceCodes = [
  'baseline_confirmed',
  'baseline_unsettled',
  'fine_confirmed',
  'source_conflict',
  'level_conflict',
  'settings_conflict',
]
const blockReasons = [
  'attempt_limit',
  'configuration_rejected',
  'authority_unverified',
  'invalid_settings',
]
const commonKeys = [
  'id',
  'source',
  'captured_at',
  'created_at',
  'expires_at',
  'previous_level',
  'requested_level',
]
const previewKeys = [
  ...commonKeys,
  'window_seconds',
  'max_log_file_age_days',
  'max_error_reports_count',
  'directory_preserved',
  'restoration_required',
  'impact',
]
const statusKeys = [
  ...commonKeys,
  'state',
  'updated_at',
  'restore_due_at',
  'overdue',
  'original_attempt',
  'restoration_attempt',
  'evidence_code',
  'evidence_at',
  'current_level',
  'manual_required',
  'recovery_failure_count',
  'next_check_at',
  'recovery_block_reason',
]

const validId = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-f0-9]{32}$/.test(value)
const validSource = (value: unknown): value is string =>
  typeof value === 'string' && (value === 'Portal' || /^[a-z][a-z0-9_-]{0,47}$/.test(value))
const integer = (value: unknown, maximum = 2_147_483_647) =>
  typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= maximum
const member = (value: unknown, values: string[]) =>
  typeof value === 'string' && values.includes(value)

function requireEvidence(condition: unknown): asserts condition {
  if (!condition) throw new Error(invalidResponse)
}

function object(value: unknown, keys: string[]): Record<string, unknown> {
  requireEvidence(value !== null && typeof value === 'object' && !Array.isArray(value))
  requireEvidence(
    Object.keys(value).length === keys.length && keys.every((key) => Object.hasOwn(value, key)),
  )
  // Sound: the guards above prove value is a non-array object with exactly the
  // required keys; the cast only narrows unknown to a record.
  return value as Record<string, unknown>
}

function time(value: unknown): number {
  requireEvidence(
    typeof value === 'string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$/.test(value),
  )
  const result = Date.parse(value)
  requireEvidence(Number.isFinite(result))
  return result
}

function common(value: Record<string, unknown>, source: string, id?: string) {
  requireEvidence(validId(value.id) && (id === undefined || value.id === id))
  requireEvidence(
    value.source === source &&
      member(value.previous_level, levels) &&
      value.requested_level === 'FINE',
  )
  const captured = time(value.captured_at),
    created = time(value.created_at),
    expires = time(value.expires_at)
  requireEvidence(captured <= created && expires - created === 120_000)
  return { created, expires }
}

function preview(value: unknown, source: string): LogDebugPreview {
  const body = object(value, previewKeys)
  common(body, source)
  requireEvidence(body.previous_level !== 'FINE' && body.window_seconds === 900)
  requireEvidence(
    integer(body.max_log_file_age_days) &&
      (source === 'Portal'
        ? body.max_error_reports_count === null
        : integer(body.max_error_reports_count)),
  )
  requireEvidence(body.directory_preserved === true && body.restoration_required === true)
  requireEvidence(
    body.impact ===
      (source === 'Portal' ? 'Portal-wide logging change' : 'Server-site-wide logging change'),
  )
  // Sound: body was narrowed by object() and every requireEvidence check above
  // (directory, restoration, impact); the cast is the final step, not a bypass.
  return body as unknown as LogDebugPreview
}

function status(value: unknown, source: string, id: string): LogDebugStatus {
  const body = object(value, statusKeys)
  const { created } = common(body, source, id)
  const updated = time(body.updated_at)
  requireEvidence(updated >= created && member(body.state, states))
  requireEvidence(
    member(body.original_attempt, attempts) && member(body.restoration_attempt, attempts),
  )
  requireEvidence(typeof body.overdue === 'boolean' && typeof body.manual_required === 'boolean')
  requireEvidence(integer(body.recovery_failure_count, 3))
  requireEvidence(body.evidence_code === null || member(body.evidence_code, evidenceCodes))
  requireEvidence(body.current_level === null || member(body.current_level, levels))
  requireEvidence(
    body.recovery_block_reason === null || member(body.recovery_block_reason, blockReasons),
  )
  const due = body.restore_due_at === null ? null : time(body.restore_due_at)
  const evidenceAt = body.evidence_at === null ? null : time(body.evidence_at)
  if (body.next_check_at !== null) time(body.next_check_at)
  requireEvidence((body.evidence_code === null) === (evidenceAt === null))
  requireEvidence(evidenceAt === null || evidenceAt <= updated)
  requireEvidence(evidenceAt !== null || body.current_level === null)
  requireEvidence(body.current_level === null || evidenceAt === updated)
  requireEvidence((body.state === 'preview') === (due === null))
  requireEvidence(due === null || (due - created >= 900_000 && due - created <= 1_020_000))
  const terminal = body.state === 'restored' || body.state === 'not_applied'
  const untouched =
    body.state === 'preview' || body.state === 'reserved' || body.state === 'not_applied'
  requireEvidence((body.original_attempt === 'not_started') === untouched)
  requireEvidence((body.original_attempt === 'unrecorded') === (body.state === 'dispatching'))
  requireEvidence((body.restoration_attempt === 'unrecorded') === (body.state === 'restoring'))
  requireEvidence(
    body.restoration_attempt === 'not_started' || body.original_attempt === 'reported',
  )
  requireEvidence(body.restoration_attempt === 'not_started' || (due !== null && updated >= due))
  requireEvidence(!terminal || (!body.overdue && !body.manual_required))
  requireEvidence(
    !untouched ||
      (body.restoration_attempt === 'not_started' &&
        body.evidence_code === null &&
        body.current_level === null),
  )
  const uncertain =
    body.original_attempt === 'unknown' ||
    body.original_attempt === 'refused' ||
    body.restoration_attempt === 'unknown'
  requireEvidence(terminal || !uncertain || body.manual_required)
  requireEvidence(body.recovery_block_reason === null || terminal || body.manual_required)
  requireEvidence(body.next_check_at === null || (!terminal && !body.manual_required))
  if (body.state === 'active')
    requireEvidence(
      body.evidence_code === 'fine_confirmed' &&
        evidenceAt === updated &&
        body.current_level === 'FINE',
    )
  if (body.state === 'restored')
    requireEvidence(
      body.evidence_code === 'baseline_confirmed' &&
        evidenceAt === updated &&
        body.current_level === body.previous_level &&
        ['reported', 'refused'].includes(body.original_attempt as string) &&
        ['not_started', 'reported', 'refused'].includes(body.restoration_attempt as string),
    )
  if (body.state === 'conflict')
    requireEvidence(
      ['source_conflict', 'level_conflict', 'settings_conflict'].includes(
        body.evidence_code as string,
      ) &&
        evidenceAt === updated &&
        body.manual_required,
    )
  if (body.evidence_code === 'source_conflict') requireEvidence(body.current_level === null)
  if (body.evidence_code === 'baseline_unsettled')
    requireEvidence(body.original_attempt === 'unknown' || body.restoration_attempt === 'unknown')
  if (body.state === 'restore_recheck')
    requireEvidence(['reported', 'refused', 'unknown'].includes(body.restoration_attempt as string))
  // Sound: body was narrowed by object() and every requireEvidence check above
  // (evidence code, attempts, state); the cast is the final step, not a bypass.
  return body as unknown as LogDebugStatus
}

function selection(source: string, id?: string) {
  if (!validSource(source) || (id !== undefined && !validId(id)))
    throw new Error('Choose a configured logging source and a valid saved action.')
}

async function response<T>(
  result: Response,
  signal: AbortSignal,
  parse: (body: unknown) => T,
  activity: boolean,
): Promise<LogDebugResponse<T>> {
  let body: unknown
  try {
    body = await consoleResult<unknown>(result, { activity, fallbackMessage })
  } catch (error) {
    signal.throwIfAborted()
    if (result.ok) throw new Error(invalidResponse)
    throw error
  }
  signal.throwIfAborted()
  const reference = result.headers.get('x-console-trace-id')
  return { data: parse(body), traceId: validId(reference) ? reference : null }
}

async function mutate<T>(
  context: string,
  path: string,
  body: { source: string } | Record<string, never>,
  signal: AbortSignal,
  parse: (body: unknown) => T,
): Promise<LogDebugResponse<T>> {
  signal.throwIfAborted()
  const session = await authApi.session(signal)
  signal.throwIfAborted()
  if (session.state !== 'authenticated') {
    window.dispatchEvent(new Event('console-session-expired'))
    throw new Error('Sign in to manage temporary logging.')
  }
  if (typeof context !== 'string' || !context || session.context_id !== context)
    throw new Error('Your signed-in account changed. Review this action before continuing.')
  if (typeof session.csrf_token !== 'string' || !/^[A-Za-z0-9_-]{1,256}$/.test(session.csrf_token))
    throw new Error('The Console could not verify this session. Sign in again.')
  return response(
    await fetch(path, {
      method: 'POST',
      signal,
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        'X-Console-Request': '1',
        'X-CSRF-Token': session.csrf_token,
      },
      body: JSON.stringify(body),
    }),
    signal,
    parse,
    true,
  )
}

export const logDebugApi = {
  preview: async (
    context: string,
    source: string,
    signal: AbortSignal,
  ): Promise<LogDebugResponse<LogDebugPreview>> => {
    selection(source)
    return mutate(context, `${base}/previews`, { source }, signal, (body) => preview(body, source))
  },
  apply: async (
    context: string,
    id: string,
    source: string,
    signal: AbortSignal,
  ): Promise<LogDebugResponse<LogDebugStatus>> => {
    if (!validId(id)) throw new Error('Choose a valid saved logging action.')
    selection(source, id)
    return mutate(context, `${base}/${id}/apply`, {}, signal, (body) => status(body, source, id))
  },
  status: async (
    id: string,
    source: string,
    signal: AbortSignal,
  ): Promise<LogDebugResponse<LogDebugStatus>> => {
    if (!validId(id)) throw new Error('Choose a valid saved logging action.')
    selection(source, id)
    signal.throwIfAborted()
    return response(
      await fetch(`${base}/${id}`, {
        method: 'GET',
        signal,
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { Accept: 'application/json', 'X-Console-Request': '1' },
      }),
      signal,
      (body) => status(body, source, id),
      false,
    )
  },
  recheck: async (
    context: string,
    id: string,
    source: string,
    signal: AbortSignal,
  ): Promise<LogDebugResponse<LogDebugStatus>> => {
    if (!validId(id)) throw new Error('Choose a valid saved logging action.')
    selection(source, id)
    return mutate(context, `${base}/${id}/recheck`, {}, signal, (body) => status(body, source, id))
  },
}
