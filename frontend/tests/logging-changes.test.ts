import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import {
  loggingChangeHour,
  loggingChangeStages,
  loggingChangesApi,
  savedLoggingActionPath,
  type LoggingChangeEvent,
  type LoggingChanges,
} from '../src/api/logging-changes.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const NOW = new Date('2026-10-16T10:00:00Z')
const HOUR = '2026-10-15T09:00:00.000Z'
const END = '2026-10-15T10:00:00.000Z'
const INVALID = /recorded logging events could not be verified/i
const ACTION = 'a'.repeat(32)

function event(id = 'b'.repeat(32), recordedAt = HOUR): LoggingChangeEvent {
  return { id, action_id: ACTION, source: 'Portal', stage: 'unknown', recorded_at: recordedAt }
}

function history(): LoggingChanges {
  return {
    hour_start: HOUR,
    hour_end: END,
    checked_at: '2026-10-16T10:00:00Z',
    events: [event()],
    truncated: false,
    target_association: 'not_established',
    coverage: 'not_established',
    interpretation: ['Recorded events do not establish native change completeness or cause.'],
  }
}

function browser(t: TestContext) {
  t.mock.method(Date, 'now', () => NOW.getTime())
  const events: string[] = []
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  return events
}

const read = (signal = new AbortController().signal) => loggingChangesApi.read(HOUR, signal)

test('logging history reads use one fixed GET selection with the original cancellation signal', async (t) => {
  const activity = browser(t)
  let path = ''
  let options: RequestInit = {}
  t.mock.method(globalThis, 'fetch', async (url: string, init: RequestInit) => {
    path = url
    options = init
    return Response.json(history())
  })
  const controller = new AbortController()
  const signal = controller.signal
  const result = await read(signal)
  const url = new URL(path, 'http://console.invalid')
  assert.equal(url.pathname, '/api/monitoring/history/logging-changes')
  assert.deepEqual([...url.searchParams], [['hour_start', HOUR]])
  controller.abort()
  assert.equal(options.signal?.aborted, true)
  assert.equal(options.method, undefined)
  assert.equal(options.body, undefined)
  assert.equal(new Headers(options.headers).get('Accept'), 'application/json')
  assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
  assert.equal(result.events[0].stage, 'unknown')
  assert.equal(result.target_association, 'not_established')
  assert.equal(result.coverage, 'not_established')
  assert.deepEqual(activity, ['console-content-read'])
})

test('aligned UTC selection requires a completed hour within90 days and rejects invalid calendar dates', async (t) => {
  browser(t)
  const request = t.mock.method(globalThis, 'fetch', async () => Response.json(history()))
  assert.equal(loggingChangeHour('2026-07-18T10:00:00Z', NOW), '2026-07-18T10:00:00.000Z')
  assert.equal(loggingChangeHour('2026-07-18T09:00:00Z', NOW), null)
  assert.equal(loggingChangeHour('2026-10-16T09:00:00+00:00', NOW), '2026-10-16T09:00:00.000Z')
  assert.equal(loggingChangeHour('2026-10-16T10:00:00Z', NOW), null)
  assert.equal(loggingChangeHour('2026-10-15T09:30:00Z', NOW), null)
  assert.equal(loggingChangeHour('2026-10-15T09:00:00.000001Z', NOW), null)
  assert.equal(loggingChangeHour('2026-10-15T09:00:00+03:00', NOW), null)
  assert.equal(loggingChangeHour('2026-02-30T09:00:00Z', NOW), null)
  assert.equal(loggingChangeHour('2026-10-15T09:00', NOW), null)
  assert.equal(loggingChangeHour(HOUR, new Date(NaN)), null)
  assert.equal(
    loggingChangeHour('2026-07-18T10:00:00Z', new Date('2026-10-16T10:00:00.001Z')),
    null,
  )
  await assert.rejects(
    loggingChangesApi.read('not-a-time', new AbortController().signal),
    /90 days/,
  )
  assert.equal(request.mock.callCount(), 0)
})

test('history bounds are half-open and microsecond ordered; event IDs are unique and capped at200', async (t) => {
  browser(t)
  let body: unknown = history()
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  body = {
    ...history(),
    events: [
      event('c'.repeat(32), '2026-10-15T09:00:00.000001Z'),
      event('b'.repeat(32), '2026-10-15T09:00:00.000002Z'),
      event('d'.repeat(32), '2026-10-15T09:59:59.999999+00:00'),
    ],
  }
  assert.equal((await read()).events.length, 3)
  for (const rows of [
    [event('b'.repeat(32), '2026-10-15T08:59:59.999999Z')],
    [event('b'.repeat(32), END)],
    [
      event('b'.repeat(32), '2026-10-15T09:00:00.000002Z'),
      event('c'.repeat(32), '2026-10-15T09:00:00.000001Z'),
    ],
    [event(), event()],
    Array.from({ length: 201 }, (_, index) => event(index.toString(16).padStart(32, '0'))),
  ]) {
    body = { ...history(), events: rows }
    await assert.rejects(read(), INVALID)
  }
  body = {
    ...history(),
    events: Array.from({ length: 200 }, (_, index) => event(index.toString(16).padStart(32, '0'))),
    truncated: true,
  }
  assert.equal((await read()).events.length, 200)
  assert.equal((await read()).truncated, true)
  body = { ...history(), events: [] }
  assert.deepEqual((await read()).events, [])
})

test('all recorded stages remain evidence rather than becoming applied or settled outcomes', async (t) => {
  browser(t)
  const body = {
    ...history(),
    events: loggingChangeStages.map((stage, index) => ({
      ...event(index.toString(16).padStart(32, '0')),
      stage,
      source: index % 2 ? 'server_one' : 'Portal',
    })),
  }
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const received = await read()
  assert.equal(received.events.length, 19)
  assert.deepEqual(
    received.events.map((row) => row.stage),
    [...loggingChangeStages],
  )
  assert.equal(received.events.find((row) => row.stage === 'unknown')?.stage, 'unknown')
  assert.equal(
    received.events.find((row) => row.stage === 'baseline_unsettled')?.stage,
    'baseline_unsettled',
  )
})

test('history maps only public fields and saved references stay fixed local read-only selections', async (t) => {
  browser(t)
  const body = history()
  Object.assign(body, {
    private_path: 'synthetic-private-path',
    executor: 'synthetic-private-executor',
  })
  Object.assign(body.events[0], {
    session_ref: 'synthetic-private-session',
    settings: { token: 'synthetic-private-token' },
  })
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const result = await read()
  assert.deepEqual(Object.keys(result), [
    'hour_start',
    'hour_end',
    'checked_at',
    'events',
    'truncated',
    'target_association',
    'coverage',
    'interpretation',
  ])
  assert.deepEqual(Object.keys(result.events[0]), [
    'id',
    'action_id',
    'source',
    'stage',
    'recorded_at',
  ])
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private/)
  for (const source of ['Portal', 'server_one', 'server-two']) {
    const path = savedLoggingActionPath({ action_id: ACTION, source })
    const url = new URL(path, 'http://console.invalid')
    assert.equal(url.pathname, '/logs')
    assert.equal(url.origin, 'http://console.invalid')
    assert.deepEqual(
      [...url.searchParams],
      [
        ['loggingAction', ACTION],
        ['loggingSource', source],
      ],
    )
  }
  assert.throws(
    () => savedLoggingActionPath({ action_id: ACTION, source: 'https://outside.invalid' }),
    INVALID,
  )
  assert.throws(() => savedLoggingActionPath({ action_id: '../apply', source: 'Portal' }), INVALID)
})

test('malformed rendered fields, scope claims and mismatched hours are withheld before rendering', async (t) => {
  browser(t)
  let body: unknown
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const malformedEvents: unknown[] = [
    null,
    [],
    { ...event(), id: 'invalid' },
    { ...event(), action_id: 'invalid' },
    { ...event(), source: 'server & other' },
    { ...event(), stage: 'applied' },
    { ...event(), stage: null },
    { ...event(), recorded_at: '2026-10-15T09:00:00' },
    { ...event(), recorded_at: '2026-10-15T09:00:00+03:00' },
    { ...event(), recorded_at: '2026-02-30T09:00:00Z' },
  ]
  for (const candidate of [
    null,
    [],
    { ...history(), hour_start: '2026-10-15T08:00:00Z' },
    { ...history(), hour_end: '2026-10-15T10:00:00.000001Z' },
    { ...history(), checked_at: 'not-a-time' },
    { ...history(), checked_at: HOUR },
    { ...history(), target_association: 'verified' },
    { ...history(), coverage: 'complete' },
    { ...history(), events: null },
    { ...history(), truncated: 'false' },
    { ...history(), truncated: true },
    { ...history(), interpretation: null },
    { ...history(), interpretation: [null] },
    { ...history(), interpretation: [''] },
    { ...history(), interpretation: ['x'.repeat(2049)] },
    { ...history(), interpretation: Array(9).fill('note') },
    ...malformedEvents.map((row) => ({ ...history(), events: [row] })),
  ]) {
    body = candidate
    await assert.rejects(read(), INVALID)
  }
  body = { ...history(), hour_start: '2026-10-15T09:00:00+00:00', hour_end: END }
  assert.equal((await read()).events.length, 1)
})

test('expired reads use shared session recovery and successful malformed JSON gets a safe fixed error', async (t) => {
  const activity = browser(t)
  let response = Response.json({ detail: 'Session ended' }, { status: 401 })
  t.mock.method(globalThis, 'fetch', async () => response)
  await assert.rejects(read(), /Session ended/)
  assert.deepEqual(activity, ['console-session-expired'])
  response = new Response('{"private":"synthetic-private-value"', { status: 200 })
  await assert.rejects(read(), (error: unknown) => {
    assert.ok(error instanceof Error)
    assert.match(error.message, INVALID)
    assert.doesNotMatch(error.message, /synthetic-private/)
    return true
  })
})

test('aborted logging reads never return evidence even when a transport ignores cancellation', async (t) => {
  browser(t)
  const controller = new AbortController()
  t.mock.method(globalThis, 'fetch', async () => {
    controller.abort()
    return Response.json(history())
  })
  await assert.rejects(read(controller.signal), { name: 'AbortError' })
})

test('account switches cancel private logging history and late completions cannot refill removed caches', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const previous = ['logging-changes', 'previous-context', HOUR]
  const current = ['logging-changes', 'current-context', HOUR]
  let finish: (value: LoggingChanges) => void = () => {}
  let began: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    began = resolve
  })
  let signal: AbortSignal | undefined
  const pending = client.fetchQuery({
    queryKey: previous,
    queryFn: (context) => {
      signal = context.signal
      began()
      return new Promise<LoggingChanges>((resolve) => {
        finish = resolve
      })
    },
  })
  const cancelled = assert.rejects(pending)
  await started
  client.setQueryData(current, history())
  await purgeSessionQueries(client, {
    state: 'authenticated',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  await cancelled
  assert.equal(signal?.aborted, true)
  finish(history())
  await Promise.resolve()
  assert.equal(client.getQueryCache().find({ queryKey: previous, exact: true }), undefined)
  assert.deepEqual(client.getQueryData(current), history())
  await purgeSessionQueries(client, {
    state: 'expired',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  assert.equal(client.getQueryCache().find({ queryKey: current, exact: true }), undefined)
  client.clear()
})
