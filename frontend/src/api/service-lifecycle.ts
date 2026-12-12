import { ConsoleReadError, boundedSignal, consoleResult } from './session-read.ts'

export interface ServiceLifecycleEvent {
  type: 'created' | 'edited' | 'stopped' | 'started'
  reported_at: string
}

export interface ServiceLifecycle {
  probe: string
  source: string
  checked_at: string
  events: ServiceLifecycleEvent[]
  last_modified_at: string | null
  timestamp_basis: 'native_unix_milliseconds'
  history_coverage: 'not_established'
  physical_continuity: 'not_established'
  interpretation: string[]
}

export interface ServiceLifecycleResponse {
  data: ServiceLifecycle
  traceId: string | null
}

export const serviceLifecycleInterpretation = [
  "These are current lifecycle markers reported by the configured service through the signed-in operator's administrative read.",
  'Native event times use Unix epoch milliseconds and are independent of the Console read clock.',
  'Returned events do not establish a complete lifecycle history, uninterrupted operation or a physical Server identity.',
  "No historical probe cohort, component health, another user's access or cause of a performance change is established.",
] as const

const invalidResponse =
  'The Console could not verify lifecycle evidence for the selected configured service.'
const unavailable =
  'The lifecycle read is unavailable. Check the selected source configuration and access, then read again.'
const validAlias = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-z][a-z0-9_-]{0,47}$/.test(value)

export const validServiceLifecycleSelection = (probe: unknown, source: unknown) =>
  validAlias(probe) && validAlias(source)

function refuse(): never {
  throw new Error(invalidResponse)
}

function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function utc(value: unknown, nativeMilliseconds = false): string {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  const millis = Date.parse(value)
  if (
    !match ||
    Number(match[1].slice(0, 4)) < 1 ||
    !Number.isFinite(millis) ||
    new Date(millis).toISOString().slice(0, 19) !== match[1]
  )
    refuse()
  const micros =
    BigInt(Math.floor(millis / 1000)) * 1_000_000n + BigInt((match[2] ?? '').padEnd(6, '0'))
  if (
    nativeMilliseconds &&
    (micros < 0n || micros > 253_402_300_799_999_000n || micros % 1000n !== 0n)
  )
    refuse()
  return value
}

function lifecycle(value: unknown, probe: string, source: string): ServiceLifecycle {
  const body = object(value)
  if (
    body.probe !== probe ||
    body.source !== source ||
    body.timestamp_basis !== 'native_unix_milliseconds' ||
    body.history_coverage !== 'not_established' ||
    body.physical_continuity !== 'not_established' ||
    !Array.isArray(body.events) ||
    body.events.length > 128 ||
    !Array.isArray(body.interpretation) ||
    body.interpretation.length !== 4 ||
    body.interpretation.some((note, index) => note !== serviceLifecycleInterpretation[index])
  )
    refuse()
  const events = body.events.map((value): ServiceLifecycleEvent => {
    const event = object(value)
    if (
      event.type !== 'created' &&
      event.type !== 'edited' &&
      event.type !== 'stopped' &&
      event.type !== 'started'
    )
      refuse()
    return { type: event.type, reported_at: utc(event.reported_at, true) }
  })
  return {
    probe,
    source,
    checked_at: utc(body.checked_at),
    events,
    last_modified_at: body.last_modified_at === null ? null : utc(body.last_modified_at, true),
    timestamp_basis: 'native_unix_milliseconds',
    history_coverage: 'not_established',
    physical_continuity: 'not_established',
    interpretation: [...serviceLifecycleInterpretation],
  }
}

function refusal(status: number): ConsoleReadError {
  const message =
    status === 401
      ? 'Your Console session ended. Sign in before reading service lifecycle again.'
      : status === 403
        ? 'This account cannot read lifecycle for the selected configured service.'
        : status === 404
          ? 'Lifecycle information for the selected configured service is unavailable.'
          : status === 422
            ? 'Choose a valid configured service probe before reading its lifecycle.'
            : unavailable
  return new ConsoleReadError(status, message)
}

export const serviceLifecycleApi = {
  async read(
    probe: string,
    source: string,
    signal: AbortSignal,
  ): Promise<ServiceLifecycleResponse> {
    const bounded = boundedSignal(signal)
    bounded.throwIfAborted()
    if (!validServiceLifecycleSelection(probe, source))
      throw new Error('Choose a configured service probe and Server alias.')
    let response: Response
    try {
      response = await fetch(
        `/api/performance/service-lifecycle?${new URLSearchParams({ probe })}`,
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
      if (error instanceof ConsoleReadError) throw refusal(error.status)
      refuse()
    }
    bounded.throwIfAborted()
    const data = lifecycle(body, probe, source)
    const reference = response.headers.get('X-Console-Trace-ID')
    return {
      data,
      traceId: reference !== null && /^[a-f0-9]{32}$/.test(reference) ? reference : null,
    }
  },
}
