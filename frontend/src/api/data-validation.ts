import { authApi } from './auth.ts'
import { boundedSignal } from './session-read.ts'

export type ValidationOperation = 'validate_all' | 'machine'
export type DeclaredKind = 'relational' | 'tile_cache' | 'spatiotemporal' | 'graph' | 'object'
export type ValidationState = 'preview' | 'claimed' | 'abandoned' | 'intent_recorded' | 'settled'
export type ValidationProgress =
  | 'awaiting_apply'
  | 'preview_expired'
  | 'claim_pending'
  | 'claim_unresolved'
  | 'no_intent_recorded'
  | 'observing'
  | 'outcome_not_established'
  | 'settled'
export type ValidationOutcome =
  'response_admitted' | 'native_error' | 'refused' | 'fence_refused' | 'unknown'

export interface DataValidationServerOption {
  key: string
  label: string
  operations: ValidationOperation[]
}
export interface DataValidationMachineOption {
  key: string
  label: string
  source: string
  source_label: string
  kind: DeclaredKind
  kind_label: string
}
export interface DataValidationOptions {
  enabled: boolean
  servers: DataValidationServerOption[]
  machines: DataValidationMachineOption[]
}
export interface DataValidationRequest {
  operation: ValidationOperation
  source: string
  selector: string | null
}
export interface DataValidationPreview {
  id: string
  operation: ValidationOperation
  source: string
  selector: string | null
  kind: DeclaredKind | null
  source_label: string
  selector_label: string | null
  native_request: string
  scope: string
  single_attempt: true
  automatic_retry: false
  request_timeout_seconds: 60
  wait_limit_seconds: 150
  captured_at: string
  created_at: string
  expires_at: string
}
export interface DataValidationFacts {
  acknowledgement: 'acknowledged' | 'not_reported' | 'unrecognized'
  association:
    | 'not_applicable'
    | 'machine_listed'
    | 'node_listed'
    | 'reported_unavailable'
    | 'not_listed'
    | 'withheld'
  role: string | null
  machine_status: string | null
  machine_health: string | null
  store_health: string | null
  cluster_status: string | null
}
export interface DataValidationStatus {
  id: string
  operation: ValidationOperation
  source: string
  selector: string | null
  kind: DeclaredKind | null
  source_label: string | null
  selector_label: string | null
  state: ValidationState
  progress: ValidationProgress
  created_at: string
  expires_at: string
  claimed_at: string | null
  intent_at: string | null
  settled_at: string | null
  observed_at: string | null
  abandon_reason: string | null
  send_fence: 'passed' | 'not_passed' | null
  outcome: ValidationOutcome | null
  unknown_reason: string | null
  native_code: number | null
  http_status: number | null
  duration_ms: number | null
  facts: DataValidationFacts | null
  preview_trace: string | null
  apply_trace: string | null
}
export type DataValidationResponse<T> = { data: T; traceId: string | null }

/** Fixed display text for the immutable declared kind recorded with an action. */
export const kindLabels: Record<DeclaredKind, string> = {
  relational: 'Relational (declared)',
  tile_cache: 'Tile cache (declared)',
  spatiotemporal: 'Spatiotemporal (declared)',
  graph: 'Graph (declared)',
  object: 'Object (declared)',
}

const base = '/api/inventory/data-validation'
const invalidResponse =
  'The Console did not return valid Data Store validation evidence. Read the saved status before taking another action.'
const unconfirmed =
  'The Console could not confirm this Data Store validation request. Read its saved status before taking another action.'
// Fixed text for known Console refusals. Response detail text is never rendered.
const refusals: Record<string, string> = {
  DATA_VALIDATION_DISABLED: 'Data Store validation is disabled on this Console.',
  DATA_VALIDATION_NOT_AUTHORIZED: 'Your account has no Console grant for this validation.',
  DATA_VALIDATION_NATIVE_AUTHORITY_UNVERIFIED:
    'Current administrator permission or the Server registration could not be verified. Nothing was sent.',
  DATA_VALIDATION_SELECTION_UNVERIFIED:
    'The configured Data Store is not one current managed registration on this Server. Nothing was sent.',
  DATA_VALIDATION_CONFIGURATION_CHANGED:
    'The configured validation scope changed. Read a new preview.',
  DATA_VALIDATION_ADMISSION_EXPIRED:
    'Permission checks expired before sending. Read a new preview.',
  DATA_VALIDATION_ADMISSION_TIMEOUT: 'Permission checks did not finish in time. Nothing was sent.',
  DATA_VALIDATION_REQUEST_TIMEOUT:
    'The request exceeded its wait limit. Read its saved status before doing anything else.',
  DATA_VALIDATION_PREVIEW_USED: 'This preview was already used. Read its saved status.',
  DATA_VALIDATION_PREVIEW_EXPIRED: 'This preview expired. Read a new preview.',
  DATA_VALIDATION_PREVIEW_LIMIT: 'Too many previews are open. Wait for one to expire.',
  DATA_VALIDATION_TARGET_BUSY:
    'Another validation on this Server is in progress. Read its saved status.',
  DATA_VALIDATION_TARGET_RECENT:
    'This Server was asked to validate less than a minute ago. Wait before another run.',
  DATA_VALIDATION_ACTION_LIMIT: 'Too many validations are retained. Read their saved status.',
  DATA_VALIDATION_CLOCK_CHANGED:
    'The server clock changed. Read the saved status or a new preview.',
  DATA_VALIDATION_CLAIM_LOST: 'This request could no longer be sent. Read its saved status.',
  NOT_FOUND: 'The saved validation was not found for this account and session.',
  STORAGE_UNAVAILABLE: 'Console storage is unavailable. Check the Console database.',
  SESSION_EXPIRED: 'Your session ended. Sign in again.',
}
const operations = ['validate_all', 'machine']
const kinds = ['relational', 'tile_cache', 'spatiotemporal', 'graph', 'object']
const states = ['preview', 'claimed', 'abandoned', 'intent_recorded', 'settled']
const outcomes = ['response_admitted', 'native_error', 'refused', 'fence_refused', 'unknown']
const abandonReasons = [
  'admission_refused',
  'configuration_changed',
  'session_ended',
  'cancelled',
  'timeout',
  'storage',
  'console_failure',
  'stale_claim',
]
const unknownReasons = [
  'timeout',
  'connection',
  'http_response',
  'invalid_response',
  'response_limit',
  'cancelled',
  'response_withheld',
  'console_failure',
  'clock_changed',
]
const acknowledgements = ['acknowledged', 'not_reported', 'unrecognized']
const closed = ['not_reported', 'unrecognized']
const roles = ['PRIMARY', 'STANDBY', 'CLUSTER_MEMBER', ...closed]
const machineStatuses = ['Started', 'Stopped', ...closed]
const healths = ['Healthy', 'HealthyWithWarning', 'Unhealthy', ...closed]
const clusters = ['GREEN', 'YELLOW', 'RED', ...closed]
// Associations each declared kind can establish; mirrors the backend's retained-fact policy.
const associationsByKind: Record<DeclaredKind, string[]> = {
  relational: ['machine_listed', 'not_listed', 'withheld'],
  tile_cache: ['machine_listed', 'reported_unavailable', 'not_listed', 'withheld'],
  spatiotemporal: ['node_listed', 'not_listed', 'withheld'],
  graph: ['machine_listed', 'not_listed', 'withheld'],
  object: ['machine_listed', 'not_listed', 'withheld'],
}
const progressByState: Record<ValidationState, string[]> = {
  preview: ['awaiting_apply', 'preview_expired'],
  claimed: ['claim_pending', 'claim_unresolved'],
  abandoned: ['no_intent_recorded'],
  intent_recorded: ['observing', 'outcome_not_established'],
  settled: ['settled'],
}
const previewKeys = [
  'id',
  'operation',
  'source',
  'selector',
  'kind',
  'source_label',
  'selector_label',
  'native_request',
  'scope',
  'single_attempt',
  'automatic_retry',
  'request_timeout_seconds',
  'wait_limit_seconds',
  'captured_at',
  'created_at',
  'expires_at',
]
const statusKeys = [
  'id',
  'operation',
  'source',
  'selector',
  'kind',
  'source_label',
  'selector_label',
  'state',
  'progress',
  'created_at',
  'expires_at',
  'claimed_at',
  'intent_at',
  'settled_at',
  'observed_at',
  'abandon_reason',
  'send_fence',
  'outcome',
  'unknown_reason',
  'native_code',
  'http_status',
  'duration_ms',
  'facts',
  'preview_trace',
  'apply_trace',
]
const factKeys = [
  'acknowledgement',
  'association',
  'role',
  'machine_status',
  'machine_health',
  'store_health',
  'cluster_status',
]
const PREVIEW_MICROS = 120_000_000n
const CLAIM_MICROS = 120_000_000n

// JavaScript `$` without the m flag matches only at the end of the whole input, so these are
// whole-input matches; the typeof guard prevents RegExp coercion of non-strings.
export const validAlias = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-z][a-z0-9_-]{0,47}$/.test(value)
export const validActionId = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-f0-9]{32}$/.test(value)
const validCsrf = (value: unknown): value is string =>
  typeof value === 'string' && /^[A-Za-z0-9_-]{1,256}$/.test(value)
const member = (value: unknown, values: string[]) =>
  typeof value === 'string' && values.includes(value)
const optional = (value: unknown, values: string[]) => value === null || member(value, values)
const label = (value: unknown): value is string =>
  typeof value === 'string' && value.length >= 1 && value.length <= 80
const integer = (value: unknown, minimum: number, maximum: number) =>
  value === null ||
  (typeof value === 'number' && Number.isInteger(value) && value >= minimum && value <= maximum)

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

/** Exact UTC instant with microsecond ordering; calendar normalization is refused. */
function utc(value: unknown): bigint {
  requireEvidence(typeof value === 'string')
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  requireEvidence(match && Number(match[1].slice(0, 4)) >= 1)
  const ms = Date.parse(`${match[1]}Z`)
  requireEvidence(Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 19) === match[1])
  return BigInt(ms) * 1000n + BigInt((match[2] ?? '').padEnd(6, '0'))
}

const maybeUtc = (value: unknown) => (value === null ? null : utc(value))

function scope(body: Record<string, unknown>) {
  requireEvidence(validActionId(body.id) && member(body.operation, operations))
  requireEvidence(validAlias(body.source))
  requireEvidence(
    body.operation === 'machine'
      ? validAlias(body.selector) && member(body.kind, kinds)
      : body.selector === null && body.kind === null && body.selector_label === null,
  )
}

function sameScope(body: Record<string, unknown>, request: DataValidationRequest) {
  requireEvidence(
    body.operation === request.operation &&
      body.source === request.source &&
      body.selector === request.selector,
  )
}

export function parseOptions(value: unknown): DataValidationOptions {
  const body = object(value, ['enabled', 'servers', 'machines'])
  requireEvidence(typeof body.enabled === 'boolean')
  requireEvidence(Array.isArray(body.servers) && body.servers.length <= 50)
  requireEvidence(Array.isArray(body.machines) && body.machines.length <= 32)
  requireEvidence(body.enabled || (body.servers.length === 0 && body.machines.length === 0))
  const servers = new Map<string, Record<string, unknown>>()
  for (const server of body.servers) {
    const item = object(server, ['key', 'label', 'operations'])
    requireEvidence(validAlias(item.key) && !servers.has(item.key) && label(item.label))
    requireEvidence(
      Array.isArray(item.operations) &&
        item.operations.length >= 1 &&
        new Set(item.operations).size === item.operations.length &&
        item.operations.every((operation) => member(operation, operations)),
    )
    servers.set(item.key, item)
  }
  const machines = new Set<string>()
  for (const machine of body.machines) {
    const item = object(machine, ['key', 'label', 'source', 'source_label', 'kind', 'kind_label'])
    requireEvidence(validAlias(item.key) && !machines.has(item.key) && label(item.label))
    const server = validAlias(item.source) ? servers.get(item.source) : undefined
    requireEvidence(
      server &&
        (server.operations as string[]).includes('machine') &&
        item.source_label === server.label,
    )
    requireEvidence(member(item.kind, kinds) && label(item.kind_label))
    machines.add(item.key)
  }
  // Sound: body was narrowed by object() and every requireEvidence check above
  // (keys, labels, aliases, membership); the cast is the final step, not a bypass.
  return body as unknown as DataValidationOptions
}

export function parsePreview(
  value: unknown,
  request?: DataValidationRequest,
): DataValidationPreview {
  const body = object(value, previewKeys)
  scope(body)
  if (request) sameScope(body, request)
  requireEvidence(label(body.source_label))
  requireEvidence(body.operation === 'machine' ? label(body.selector_label) : true)
  requireEvidence(typeof body.native_request === 'string' && typeof body.scope === 'string')
  requireEvidence(body.single_attempt === true && body.automatic_retry === false)
  requireEvidence(body.request_timeout_seconds === 60 && body.wait_limit_seconds === 150)
  const captured = utc(body.captured_at),
    created = utc(body.created_at),
    expires = utc(body.expires_at)
  requireEvidence(captured <= created && expires - created === PREVIEW_MICROS)
  // Sound: body was narrowed by object() and every requireEvidence check above
  // (scope, labels, times, fixed timeouts); the cast is the final step, not a bypass.
  return body as unknown as DataValidationPreview
}

function facts(value: unknown, operation: unknown, kind: unknown) {
  if (value === null) return
  const body = object(value, factKeys)
  requireEvidence(member(body.acknowledgement, acknowledgements))
  requireEvidence(optional(body.role, roles) && optional(body.machine_status, machineStatuses))
  requireEvidence(optional(body.machine_health, healths) && optional(body.store_health, healths))
  requireEvidence(optional(body.cluster_status, clusters))
  if (operation === 'validate_all') {
    requireEvidence(body.association === 'not_applicable')
    requireEvidence(factKeys.slice(2).every((key) => body[key] === null))
    return
  }
  requireEvidence(member(body.association, associationsByKind[kind as DeclaredKind] ?? []))
  if (body.association !== 'machine_listed')
    requireEvidence(
      body.role === null && body.machine_status === null && body.machine_health === null,
    )
  if (body.association === 'not_listed' || body.association === 'withheld')
    requireEvidence(body.store_health === null && body.cluster_status === null)
  if (kind !== 'spatiotemporal') requireEvidence(body.cluster_status === null)
}

export function parseStatus(value: unknown, id?: string): DataValidationStatus {
  const body = object(value, statusKeys)
  scope(body)
  if (id !== undefined) requireEvidence(body.id === id)
  requireEvidence(body.source_label === null || label(body.source_label))
  requireEvidence(body.selector_label === null || label(body.selector_label))
  requireEvidence(member(body.state, states))
  const state = body.state as ValidationState
  requireEvidence(member(body.progress, progressByState[state]))
  requireEvidence(optional(body.outcome, outcomes) && optional(body.abandon_reason, abandonReasons))
  requireEvidence(optional(body.unknown_reason, unknownReasons))
  requireEvidence(optional(body.send_fence, ['passed', 'not_passed']))
  requireEvidence(integer(body.native_code, 0, 99_999) && integer(body.http_status, 100, 599))
  requireEvidence(integer(body.duration_ms, 0, 600_000))
  requireEvidence(body.preview_trace === null || validActionId(body.preview_trace))
  requireEvidence(body.apply_trace === null || validActionId(body.apply_trace))
  const created = utc(body.created_at),
    expires = utc(body.expires_at),
    claimed = maybeUtc(body.claimed_at),
    intent = maybeUtc(body.intent_at),
    settled = maybeUtc(body.settled_at),
    observed = maybeUtc(body.observed_at)
  requireEvidence(expires - created === PREVIEW_MICROS)
  requireEvidence((state === 'preview') === (claimed === null))
  requireEvidence((state === 'intent_recorded' || state === 'settled') === (intent !== null))
  requireEvidence((state === 'abandoned' || state === 'settled') === (settled !== null))
  requireEvidence((state === 'abandoned') === (body.abandon_reason !== null))
  requireEvidence(claimed === null || (created <= claimed && claimed < expires))
  requireEvidence(
    intent === null || (claimed !== null && claimed <= intent && intent < claimed + CLAIM_MICROS),
  )
  requireEvidence(settled === null || settled >= (intent ?? claimed ?? created))
  if (state !== 'settled')
    requireEvidence(
      [
        body.outcome,
        body.send_fence,
        body.unknown_reason,
        body.native_code,
        body.http_status,
        body.duration_ms,
        body.facts,
        body.observed_at,
      ].every((item) => item === null),
    )
  else {
    const outcome = body.outcome
    requireEvidence(outcome !== null && body.send_fence !== null)
    requireEvidence((outcome === 'unknown') === (body.unknown_reason !== null))
    requireEvidence((outcome === 'fence_refused') === (body.send_fence === 'not_passed'))
    requireEvidence((outcome === 'response_admitted') === (body.facts !== null))
    requireEvidence((outcome === 'response_admitted') === (observed !== null))
    if (outcome === 'response_admitted')
      requireEvidence(
        body.http_status === 200 &&
          observed !== null &&
          intent !== null &&
          settled !== null &&
          intent <= observed &&
          observed <= settled,
      )
    if (outcome === 'native_error') requireEvidence(body.native_code !== null)
    if (outcome === 'fence_refused')
      requireEvidence(body.http_status === null && body.native_code === null)
  }
  facts(body.facts, body.operation, body.kind)
  // Sound: body was narrowed by object() and every requireEvidence check above
  // (outcome, codes, facts); the cast is the final step, not a bypass.
  return body as unknown as DataValidationStatus
}

function parseHistory(value: unknown): DataValidationStatus[] {
  const body = object(value, ['actions'])
  requireEvidence(Array.isArray(body.actions) && body.actions.length <= 20)
  const actions = body.actions.map((item) => parseStatus(item))
  requireEvidence(new Set(actions.map((item) => item.id)).size === actions.length)
  return actions
}

/** Fixed text only; a native or proxy detail never reaches the page. */
async function refusal(result: Response, signal: AbortSignal): Promise<Error> {
  let code: unknown
  try {
    code = ((await result.json()) as { code?: unknown }).code
  } catch {
    code = undefined
  }
  signal.throwIfAborted()
  if (result.status === 401) {
    window.dispatchEvent(new Event('console-session-expired'))
    return new Error(refusals.SESSION_EXPIRED)
  }
  if (typeof code === 'string' && Object.hasOwn(refusals, code)) return new Error(refusals[code])
  if (result.status === 422) return new Error('The Console rejected this request as invalid.')
  return new Error(unconfirmed)
}

async function respond<T>(
  result: Response,
  signal: AbortSignal,
  parse: (body: unknown) => T,
  activity: boolean,
): Promise<DataValidationResponse<T>> {
  // A late answer for a replaced scope, including a late 401, never reaches session handling.
  signal.throwIfAborted()
  if (!result.ok) throw await refusal(result, signal)
  let body: unknown
  try {
    body = await result.json()
  } catch {
    signal.throwIfAborted()
    throw new Error(invalidResponse)
  }
  signal.throwIfAborted()
  const data = parse(body)
  if (activity) window.dispatchEvent(new Event('console-content-read'))
  const reference = result.headers.get('x-console-trace-id')
  return { data, traceId: validActionId(reference) ? reference : null }
}

async function read<T>(path: string, signal: AbortSignal, parse: (body: unknown) => T) {
  const bounded = boundedSignal(signal)
  bounded.throwIfAborted()
  return respond(
    await fetch(path, {
      method: 'GET',
      signal: bounded,
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { Accept: 'application/json', 'X-Console-Request': '1' },
    }),
    bounded,
    parse,
    false,
  )
}

async function mutate<T>(
  context: string,
  path: string,
  body: DataValidationRequest | Record<string, never>,
  signal: AbortSignal,
  parse: (body: unknown) => T,
) {
  signal.throwIfAborted()
  const session = await authApi.session(signal)
  signal.throwIfAborted()
  if (session.state !== 'authenticated') {
    window.dispatchEvent(new Event('console-session-expired'))
    throw new Error('Sign in to request Data Store validation.')
  }
  if (typeof context !== 'string' || !context || session.context_id !== context)
    throw new Error('Your signed-in account changed. Review this validation before continuing.')
  if (!validCsrf(session.csrf_token))
    throw new Error('The Console could not verify this session. Sign in again.')
  return respond(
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

export function validRequest(request: unknown): request is DataValidationRequest {
  if (request === null || typeof request !== 'object') return false
  // Sound: the typeof guard above proves request is an object; the
  // member/validAlias checks below validate the destructured fields.
  const { operation, source, selector } = request as Record<string, unknown>
  return (
    member(operation, operations) &&
    validAlias(source) &&
    (operation === 'machine' ? validAlias(selector) : selector === null)
  )
}

export const dataValidationApi = {
  options: (signal: AbortSignal) => read(`${base}/options`, signal, parseOptions),
  history: (signal: AbortSignal) => read(base, signal, parseHistory),
  status: async (id: string, signal: AbortSignal) => {
    if (!validActionId(id)) throw new Error('Choose a valid saved Data Store validation.')
    return read(`${base}/${id}`, signal, (body) => parseStatus(body, id))
  },
  preview: async (context: string, request: DataValidationRequest, signal: AbortSignal) => {
    if (!validRequest(request)) throw new Error('Choose a granted configured validation target.')
    const body = {
      operation: request.operation,
      source: request.source,
      selector: request.selector,
    }
    return mutate(context, `${base}/previews`, body, signal, (value) => parsePreview(value, body))
  },
  apply: async (context: string, preview: DataValidationPreview, signal: AbortSignal) => {
    if (!validActionId(preview?.id))
      throw new Error('Choose a valid Data Store validation preview.')
    return mutate(context, `${base}/${preview.id}/apply`, {}, signal, (body) => {
      const status = parseStatus(body, preview.id)
      // The result must describe exactly the previewed action, not merely the same ID.
      requireEvidence(
        status.operation === preview.operation &&
          status.source === preview.source &&
          status.selector === preview.selector &&
          status.kind === preview.kind &&
          status.source_label === preview.source_label &&
          status.selector_label === preview.selector_label,
      )
      return status
    })
  },
}
