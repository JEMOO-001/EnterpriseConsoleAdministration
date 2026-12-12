import { authApi } from './auth.ts'
import { boundedSignal, consoleResult, readPortal } from './session-read.ts'
import type { PortalItem, Sharing } from './content-types'
import type {
  ReverseBatchResult,
  ReverseIndexRun,
  ReverseIndexStatus,
  ReverseMatch,
  ReverseReferenceReport,
  ReverseRefreshResult,
  UrlReferenceReport,
} from './reverse-reference-types'

const base = '/api/references'
const HEX = /^[a-f0-9]{32}$/
export const LOOKUP_PAGE = 10
// The fixed server contract; a different claim is refused rather than displayed.
const PAGE_SIZE = 50
const MAX_SOURCES = 20_000
const MAX_EDGES = 100_000
const statuses = ['walking', 'walk_finished', 'blocked'] as const
const reasons = ['tie_limit', 'source_cap', 'edge_cap'] as const
const outcomes = ['advanced', 'page_partial', 'finished', 'blocked'] as const
const states = ['confirmed_now', 'not_observed_now', 'unknown_now'] as const
const sharing: Sharing[] = ['public', 'org', 'shared', 'private', 'unknown']

function refuse(): never {
  throw new Error('The reverse-reference result could not be verified.')
}

function record(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function count(value: unknown, max = Number.MAX_SAFE_INTEGER): number {
  return Number.isSafeInteger(value) && (value as number) >= 0 && (value as number) <= max
    ? (value as number)
    : refuse()
}

/** Exact aware UTC instant with microsecond ordering; naive values and calendar normalization are refused. */
function utc(value: unknown): bigint {
  if (typeof value !== 'string') return refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  if (!match || Number(match[1].slice(0, 4)) < 1) return refuse()
  const ms = Date.parse(`${match[1]}Z`)
  if (!Number.isFinite(ms) || new Date(ms).toISOString().slice(0, 19) !== match[1]) return refuse()
  return BigInt(ms) * 1000n + BigInt((match[2] ?? '').padEnd(6, '0'))
}

function time(value: unknown): string {
  utc(value)
  return value as string
}

function hex(value: unknown): string {
  return typeof value === 'string' && HEX.test(value) ? value : refuse()
}

function member<T extends string>(value: unknown, allowed: readonly T[]): T {
  return allowed.includes(value as T) ? (value as T) : refuse()
}

function text(value: unknown, max = 1024): string {
  return typeof value === 'string' &&
    Array.from(value).length <= max &&
    !/[\uD800-\uDFFF]/u.test(value)
    ? value
    : refuse()
}

function texts(value: unknown, max: number): string[] {
  return Array.isArray(value) && value.length <= max
    ? value.map((entry) => text(entry, 4096))
    : refuse()
}

export function parseRun(value: unknown): ReverseIndexRun {
  const row = record(value)
  const sources = record(row.sources)
  const run: ReverseIndexRun = {
    run_id: hex(row.run_id),
    revision: count(row.revision),
    status: member(row.status, statuses),
    blocked_reason: row.blocked_reason === null ? null : member(row.blocked_reason, reasons),
    tie_uncertain: typeof row.tie_uncertain === 'boolean' ? row.tie_uncertain : refuse(),
    pages_completed: count(row.pages_completed),
    sources: {
      parsed: count(sources.parsed, MAX_SOURCES),
      limited: count(sources.limited, MAX_SOURCES),
      unsupported: count(sources.unsupported, MAX_SOURCES),
      unreadable: count(sources.unreadable, MAX_SOURCES),
    },
    edges: count(row.edges, MAX_EDGES),
    started_at: time(row.started_at),
    updated_at: time(row.updated_at),
    finished_at: row.finished_at === null ? null : time(row.finished_at),
  }
  const total = Object.values(run.sources).reduce((sum, value) => sum + value, 0)
  const started = utc(run.started_at)
  const updated = utc(run.updated_at)
  const finished = run.finished_at === null ? null : utc(run.finished_at)
  if (
    total > MAX_SOURCES ||
    (run.status === 'blocked') !== (run.blocked_reason !== null) ||
    (run.status === 'walk_finished') !== (finished !== null) ||
    updated < started ||
    (finished !== null && (finished < started || finished > updated))
  )
    return refuse()
  return run
}

export function parseIndexStatus(value: unknown): ReverseIndexStatus {
  const body = record(value)
  const status: ReverseIndexStatus = {
    run: body.run === null ? null : parseRun(body.run),
    page_size: count(body.page_size),
    max_sources: count(body.max_sources),
    max_edges: count(body.max_edges),
    limitations: texts(body.limitations, 8),
    checked_at: time(body.checked_at),
  }
  if (
    status.page_size !== PAGE_SIZE ||
    status.max_sources !== MAX_SOURCES ||
    status.max_edges !== MAX_EDGES ||
    status.limitations.length === 0
  )
    return refuse()
  return status
}

export function parseBatch(value: unknown, sent: ReverseIndexRun): ReverseBatchResult {
  const body = record(value)
  const run = parseRun(body.run)
  const outcome = member(body.outcome, outcomes)
  if (
    run.run_id !== sent.run_id ||
    run.revision !== sent.revision + 1 ||
    run.started_at !== sent.started_at ||
    utc(run.updated_at) < utc(sent.updated_at) ||
    (outcome === 'blocked') !== (run.status === 'blocked') ||
    (outcome === 'finished' && run.status !== 'walk_finished')
  )
    return refuse()
  return { outcome, run, checked_at: time(body.checked_at) }
}

/**
 * A started or rebuilt index is an empty run that was just created: revision 0, walking, never
 * saved since its start, with no pages, sources, references or tie uncertainty. A rebuild never
 * keeps the old run. A nonempty or older index is refused rather than shown as fresh.
 */
function parseFresh(value: unknown, replaced: ReverseIndexRun | null): ReverseIndexStatus {
  const status = parseIndexStatus(value)
  const run = status.run
  if (
    !run ||
    run.revision !== 0 ||
    run.status !== 'walking' ||
    run.blocked_reason !== null ||
    run.finished_at !== null ||
    run.tie_uncertain ||
    run.pages_completed !== 0 ||
    run.edges !== 0 ||
    Object.values(run.sources).some((total) => total !== 0) ||
    utc(run.updated_at) !== utc(run.started_at) ||
    (replaced !== null && run.run_id === replaced.run_id)
  )
    return refuse()
  return status
}

function parseDeleted(value: unknown): ReverseIndexStatus {
  const status = parseIndexStatus(value)
  return status.run === null ? status : refuse()
}

export function parseRefresh(
  value: unknown,
  sent: ReverseIndexRun,
  sourceId: string,
): ReverseRefreshResult {
  const body = record(value)
  const run = parseRun(body.run)
  const source = hex(body.source_id)
  if (
    source !== sourceId ||
    run.run_id !== sent.run_id ||
    run.revision !== sent.revision + 1 ||
    run.status !== sent.status ||
    run.status === 'blocked' ||
    run.started_at !== sent.started_at ||
    run.finished_at !== sent.finished_at ||
    run.pages_completed !== sent.pages_completed ||
    run.tie_uncertain !== sent.tie_uncertain ||
    utc(run.updated_at) < utc(sent.updated_at) ||
    Object.values(run.sources).reduce((sum, n) => sum + n, 0) !==
      Object.values(sent.sources).reduce((sum, n) => sum + n, 0)
  )
    return refuse()
  return { source_id: source, run, checked_at: time(body.checked_at) }
}

function item(value: unknown): PortalItem {
  const row = record(value)
  return {
    id: hex(row.id),
    title: text(row.title),
    item_type: text(row.item_type, 128),
    owner: text(row.owner, 256),
    sharing: member(row.sharing, sharing),
    modified_ms: row.modified_ms === null ? null : count(row.modified_ms),
    // The reverse index carries no created time or folder; unknown, never guessed.
    created_ms: null,
    folder: null,
    tags: [],
    url: null,
    portal_item_url: text(row.portal_item_url, 4096),
  }
}

function match(value: unknown): ReverseMatch {
  const row = record(value)
  const state = member(row.state, states)
  const paths = texts(row.paths, 3)
  const paths_truncated =
    row.paths_truncated === undefined
      ? false
      : typeof row.paths_truncated === 'boolean'
        ? row.paths_truncated
        : refuse()
  if (
    (state === 'confirmed_now') !== paths.length > 0 ||
    (paths_truncated && (state !== 'confirmed_now' || paths.length !== 3))
  )
    return refuse()
  return {
    source: item(row.source),
    state,
    paths,
    paths_truncated,
    observed_at: time(row.observed_at),
  }
}

export function parseReport(value: unknown, target: string, start: number): ReverseReferenceReport {
  const body = record(value)
  const index = body.index === null ? null : parseRun(body.index)
  const runId = body.run_id === null ? null : hex(body.run_id)
  const matches =
    Array.isArray(body.matches) && body.matches.length <= LOOKUP_PAGE
      ? body.matches.map(match)
      : refuse()
  const report: ReverseReferenceReport = {
    target: item(body.target),
    run_id: runId,
    index,
    matches,
    start: count(body.start),
    next_start: body.next_start === null ? null : count(body.next_start),
    withheld: typeof body.withheld === 'boolean' ? body.withheld : refuse(),
    partial: typeof body.partial === 'boolean' ? body.partial : refuse(),
    limitations: texts(body.limitations, 8),
    scope: text(body.scope, 512),
    checked_at: time(body.checked_at),
  }
  const ids = new Set(matches.map((entry) => entry.source.id))
  if (
    report.target.id !== target ||
    report.start !== start ||
    (runId === null) !== (index === null) ||
    (index !== null && index.run_id !== runId) ||
    (report.next_start !== null && report.next_start !== start + LOOKUP_PAGE) ||
    (index === null && (matches.length > 0 || report.next_start !== null || report.withheld)) ||
    ids.size !== matches.length ||
    ids.has(target)
  )
    return refuse()
  return report
}

/** A coherent reply named a different saved selection; require an explicit status read. */
export class UrlSelectionChanged extends Error {
  constructor() {
    super('Your URL check answered for another index or address. Check the saved index status.')
  }
}

/**
 * The selected address itself was refused locally, before any session or network request: it is
 * not canonical raw service/layer text, or its exact request body exceeds the Console's limit. A
 * local refusal is never presented as an HTTP response.
 */
export class UrlInputRefused extends Error {}

/** The Console's fixed JSON request-body limit (BrowserBoundary.MAX_JSON_BYTES); never raised here. */
const MAX_REQUEST_BYTES = 8192
const SERVICE_SUFFIX =
  /\/(?:(?:FeatureServer|MapServer)(?:\/[0-9]+)?|ImageServer|SceneServer|VectorTileServer)\/?$/i

/**
 * Validate address text without contacting it or interpreting aliases. The raw text must already
 * be canonical, like the server's check: the browser URL parser must not repair it. A bare `?`/`#`,
 * a backslash, an empty or repaired authority (`https:///host`, `https:/host`), an `@`, an empty
 * port (`host:`) and port 0 are refused. This mirrors the server's structural rules for these
 * cases only; it does not claim every parser edge case is identical.
 */
export function validReferenceUrl(value: string): boolean {
  if (!value || Array.from(value).length > 4096 || /[\p{C}\p{Z}\s?#\\]/u.test(value)) return false
  const raw = /^https?:\/\/([^/]+)/i.exec(value)
  if (!raw) return false
  const authority = raw[1]
  if (authority.includes('@') || authority.endsWith(':')) return false
  const port = /:(\d+)$/.exec(
    authority.startsWith('[') ? authority.slice(authority.indexOf(']') + 1) : authority,
  )
  if (port && !(Number(port[1]) >= 1 && Number(port[1]) <= 65535)) return false
  // The original path text after the authority must already have the service shape: the browser
  // parser would otherwise remove dot segments (`/0/..`, `/.`, `%2e%2e`) that the server refuses.
  if (!SERVICE_SUFFIX.test(value.slice(raw[0].length))) return false
  try {
    const url = new URL(value)
    return (
      !url.username &&
      !url.password &&
      !url.search &&
      !url.hash &&
      SERVICE_SUFFIX.test(url.pathname)
    )
  } catch {
    return false
  }
}

export function parseUrlReport(
  value: unknown,
  sent: ReverseIndexRun,
  target: string,
  start: number,
): UrlReferenceReport {
  const body = record(value)
  const index = parseRun(body.index)
  const matches =
    Array.isArray(body.matches) && body.matches.length <= LOOKUP_PAGE
      ? body.matches.map(match)
      : refuse()
  const report: UrlReferenceReport = {
    target_url: text(body.target_url, 4096),
    index,
    matches,
    start: count(body.start, MAX_SOURCES),
    next_start: body.next_start === null ? null : count(body.next_start, MAX_SOURCES),
    withheld: typeof body.withheld === 'boolean' ? body.withheld : refuse(),
    partial: typeof body.partial === 'boolean' ? body.partial : refuse(),
    limitations: texts(body.limitations, 8),
    scope: text(body.scope, 512),
    checked_at: time(body.checked_at),
  }
  if (
    report.target_url !== target ||
    report.start !== start ||
    index.run_id !== sent.run_id ||
    index.revision !== sent.revision
  )
    throw new UrlSelectionChanged()
  if (
    !validReferenceUrl(target) ||
    start % LOOKUP_PAGE ||
    (report.next_start !== null && report.next_start !== start + LOOKUP_PAGE) ||
    new Set(matches.map((entry) => entry.source.id)).size !== matches.length ||
    matches.some((entry) => entry.state !== 'confirmed_now') ||
    !report.limitations.length
  )
    return refuse()
  return report
}

/**
 * One explicit change for the account `context`. An aborted (replaced or disposed) request never
 * reaches session handling: a late old-account 401 or success is withheld, not dispatched. The
 * server may still have committed an aborted request; the caller reads saved status again.
 */
async function change<T>(
  context: string,
  path: string,
  body: Record<string, unknown>,
  signal: AbortSignal,
  parse: (body: unknown) => T,
  activity = true,
): Promise<T> {
  signal.throwIfAborted()
  const session = await authApi.session(signal)
  signal.throwIfAborted()
  if (session.state !== 'authenticated') {
    window.dispatchEvent(new Event('console-session-expired'))
    throw new Error('Sign in to manage your private reverse-reference index.')
  }
  if (!context || session.context_id !== context)
    throw new Error('Your signed-in account changed. Review the index status before continuing.')
  const response = await fetch(path, {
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
  })
  signal.throwIfAborted()
  const result = await consoleResult<unknown>(response, { activity })
  signal.throwIfAborted()
  return parse(result)
}

function bound(run: ReverseIndexRun) {
  return { run_id: run.run_id, revision: run.revision }
}

export const reverseReferencesApi = {
  /** Storage-only status; not session activity and no Portal request. */
  status: async (signal: AbortSignal) => {
    const bounded = boundedSignal(signal)
    bounded.throwIfAborted()
    const response = await fetch(`${base}/index`, {
      signal: bounded,
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { Accept: 'application/json', 'X-Console-Request': '1' },
    })
    bounded.throwIfAborted()
    const body = await consoleResult<unknown>(response, { activity: false })
    bounded.throwIfAborted()
    return parseIndexStatus(body)
  },
  start: (context: string, signal: AbortSignal) =>
    change(context, `${base}/index/start`, {}, signal, (body) => parseFresh(body, null)),
  batch: (context: string, run: ReverseIndexRun, signal: AbortSignal) =>
    change(context, `${base}/index/batch`, bound(run), signal, (body) => parseBatch(body, run)),
  refresh: async (context: string, run: ReverseIndexRun, sourceId: string, signal: AbortSignal) => {
    if (typeof sourceId !== 'string' || !HEX.test(sourceId))
      throw new Error('Choose a valid indexed app or map.')
    return change(
      context,
      `${base}/index/refresh`,
      { ...bound(run), source_id: sourceId },
      signal,
      (body) => parseRefresh(body, run, sourceId),
    )
  },
  rebuild: (context: string, run: ReverseIndexRun, signal: AbortSignal) =>
    change(context, `${base}/index/rebuild`, { ...bound(run), confirm: true }, signal, (body) =>
      parseFresh(body, run),
    ),
  remove: (context: string, run: ReverseIndexRun, signal: AbortSignal) =>
    change(context, `${base}/index/delete`, { ...bound(run), confirm: true }, signal, parseDeleted),
  lookupUrl: async (
    context: string,
    run: ReverseIndexRun,
    url: string,
    start: number,
    signal: AbortSignal,
  ) => {
    parseRun(run)
    // A page position is not part of the address, so it is never reported as an address refusal.
    if (!Number.isSafeInteger(start) || start < 0 || start > MAX_SOURCES || start % LOOKUP_PAGE)
      throw new Error('Choose a valid source page.')
    if (!validReferenceUrl(url))
      throw new UrlInputRefused(
        'Choose an absolute service/layer address without credentials, ?, #, backslashes, dot segments or an empty port.',
      )
    const body = { ...bound(run), url, start }
    // The exact object `change` serializes; measured before any session or lookup request.
    if (new TextEncoder().encode(JSON.stringify(body)).length > MAX_REQUEST_BYTES)
      throw new UrlInputRefused(
        `This address is too long to check: the request would exceed the Console's ${MAX_REQUEST_BYTES.toLocaleString('en-US')}-byte limit. Nothing was sent.`,
      )
    return change(
      context,
      `${base}/url-lookup`,
      body,
      signal,
      (result) => parseUrlReport(result, run, url, start),
      false,
    )
  },
  lookup: async (id: string, start: number, signal: AbortSignal) => {
    if (!HEX.test(id) || !Number.isSafeInteger(start) || start < 0 || start % LOOKUP_PAGE)
      throw new Error('Choose a valid item and result page.')
    const body = await readPortal<unknown>(`${base}/${id}?start=${start}`, signal)
    signal.throwIfAborted()
    return parseReport(body, id, start)
  },
}
