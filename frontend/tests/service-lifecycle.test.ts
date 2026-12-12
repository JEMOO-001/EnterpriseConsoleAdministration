import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import {
  serviceLifecycleApi,
  serviceLifecycleInterpretation,
  type ServiceLifecycle,
} from '../src/api/service-lifecycle.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const PROBE = 'roads-map'
const SOURCE = 'gis-primary'
const TRACE = 'a'.repeat(32)
const INVALID = /could not verify lifecycle evidence/i

function lifecycle(): ServiceLifecycle {
  return {
    probe: PROBE,
    source: SOURCE,
    checked_at: '2026-10-17T10:00:00.000001Z',
    events: [
      { type: 'created', reported_at: '1970-01-01T00:00:00Z' },
      { type: 'edited', reported_at: '2026-10-16T09:30:00.001000Z' },
    ],
    last_modified_at: '2026-10-16T09:30:00.001000Z',
    timestamp_basis: 'native_unix_milliseconds',
    history_coverage: 'not_established',
    physical_continuity: 'not_established',
    interpretation: [...serviceLifecycleInterpretation],
  }
}

function browser(t: TestContext) {
  const events: string[] = []
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  return events
}

const read = (signal = new AbortController().signal) =>
  serviceLifecycleApi.read(PROBE, SOURCE, signal)

test('manual lifecycle read uses only the fixed probe GET, original signal and safe trace reference', async (t) => {
  const activity = browser(t)
  const calls: { path: string; init: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    calls.push({ path, init })
    return Response.json(lifecycle(), { headers: { 'X-Console-Trace-ID': TRACE } })
  })
  const controller = new AbortController()
  const signal = controller.signal
  const result = await read(signal)
  assert.equal(calls.length, 1)
  const url = new URL(calls[0].path, 'http://console.invalid')
  assert.equal(url.pathname, '/api/performance/service-lifecycle')
  assert.deepEqual([...url.searchParams], [['probe', PROBE]])
  controller.abort()
  assert.equal(calls[0].init.signal?.aborted, true)
  assert.equal(calls[0].init.method, 'GET')
  assert.equal(calls[0].init.body, undefined)
  assert.equal(calls[0].init.cache, 'no-store')
  assert.equal(calls[0].init.credentials, 'same-origin')
  const headers = new Headers(calls[0].init.headers)
  assert.equal(headers.get('X-Console-Request'), '1')
  assert.equal(headers.get('Authorization'), null)
  assert.equal(headers.get('X-CSRF-Token'), null)
  assert.deepEqual(result, { data: lifecycle(), traceId: TRACE })
  assert.deepEqual(activity, [])
})

test('lifecycle projection discards native subjects, paths, identities and extra response fields', async (t) => {
  browser(t)
  const body = lifecycle()
  Object.assign(body, {
    service_path: 'synthetic-private-service',
    user: 'synthetic-private-user',
    source_fingerprint: 'synthetic-private-digest',
  })
  Object.assign(body.events[0], {
    actor: 'synthetic-private-actor',
    raw_id: 'synthetic-private-id',
  })
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const result = await read()
  assert.deepEqual(Object.keys(result.data.events[0]), ['type', 'reported_at'])
  assert.deepEqual(Object.keys(result.data), [
    'probe',
    'source',
    'checked_at',
    'events',
    'last_modified_at',
    'timestamp_basis',
    'history_coverage',
    'physical_continuity',
    'interpretation',
  ])
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private/)
})

test('native milliseconds preserve epoch zero, upper bound, duplicate/order evidence and independent future timestamps', async (t) => {
  browser(t)
  const body = lifecycle()
  body.events = [
    { type: 'stopped', reported_at: '9999-12-31T23:59:59.999000Z' },
    { type: 'created', reported_at: '1970-01-01T00:00:00+00:00' },
    { type: 'started', reported_at: '2026-10-18T10:00:00.500Z' },
    { type: 'started', reported_at: '2026-10-18T10:00:00.500Z' },
  ]
  body.last_modified_at = '9999-12-31T23:59:59.999Z'
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  assert.deepEqual((await read()).data.events, body.events)
  assert.equal((await read()).data.last_modified_at, body.last_modified_at)
  body.events = Array.from({ length: 128 }, () => ({
    type: 'edited',
    reported_at: '1970-01-01T00:00:00Z',
  }))
  assert.equal((await read()).data.events.length, 128)
  body.events = []
  body.last_modified_at = null
  assert.deepEqual((await read()).data.events, [])
  assert.equal((await read()).data.last_modified_at, null)
})

test('alias mismatches, units, scope assertions, malformed calendar/precision and over-cap responses are withheld', async (t) => {
  browser(t)
  let body: unknown
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  for (const patch of [
    { probe: 'another-probe' },
    { source: 'another-server' },
    { timestamp_basis: 'native_unix_seconds' },
    { history_coverage: 'complete' },
    { physical_continuity: 'established' },
    { checked_at: '2026-02-30T10:00:00Z' },
    { checked_at: '2026-10-17T10:00:00' },
    { checked_at: '2026-10-17T10:00:00+03:00' },
    { events: null },
    { events: Array(129).fill(lifecycle().events[0]) },
    { events: [{ type: 'restarted', reported_at: '2026-10-17T10:00:00Z' }] },
    { last_modified_at: '2026-10-16T09:30:00.000001Z' },
    { interpretation: serviceLifecycleInterpretation.slice(0, 3) },
    { interpretation: ['synthetic-private-message', ...serviceLifecycleInterpretation.slice(1)] },
  ]) {
    body = { ...lifecycle(), ...patch }
    await assert.rejects(read(), INVALID)
  }
  for (const reported_at of [
    '1969-12-31T23:59:59.999Z',
    '10000-01-01T00:00:00Z',
    '2026-02-30T09:00:00Z',
    '2026-10-17T10:00:00.000001Z',
    '2026-10-17T10:00:00.0000001Z',
    '2026-10-17T10:00:00',
    '2026-10-17T10:00:00+03:00',
    1792231200000,
  ]) {
    body = { ...lifecycle(), events: [{ type: 'created', reported_at }] }
    await assert.rejects(read(), INVALID)
  }
  body = null
  await assert.rejects(read(), INVALID)
})

test('invalid aliases cannot request a destination or trigger the empty-count workflow', async (t) => {
  browser(t)
  const request = t.mock.method(globalThis, 'fetch', async () => Response.json(lifecycle()))
  for (const [probe, source] of [
    ['', SOURCE],
    ['Portal', SOURCE],
    ['https://outside.invalid/service', SOURCE],
    ['layer/query', SOURCE],
    ['a'.repeat(49), SOURCE],
    [PROBE, 'https://outside.invalid'],
  ])
    await assert.rejects(
      serviceLifecycleApi.read(probe, source, new AbortController().signal),
      /configured service probe and Server alias/,
    )
  assert.equal(request.mock.callCount(), 0)
})

test('only valid Console trace headers become links, never native or malformed references', async (t) => {
  browser(t)
  let reference: string | null = null
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json(lifecycle(), {
      headers: reference === null ? {} : { 'X-Console-Trace-ID': reference },
    }),
  )
  for (const value of [null, 'native-request-id', '../foreign', 'A'.repeat(32), 'a'.repeat(33)]) {
    reference = value
    assert.equal((await read()).traceId, null)
  }
})

test('denied/setup/errors have fixed safe messages; genuine401 invokes shared recovery once', async (t) => {
  const activity = browser(t)
  let status = 403
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'synthetic-private-upstream-service-path' }, { status }),
  )
  for (const code of [403, 503, 401]) {
    status = code
    await assert.rejects(read(), (error: unknown) => {
      assert.ok(error instanceof ConsoleReadError)
      assert.equal(error.status, code)
      assert.doesNotMatch(error.message, /synthetic-private/)
      assert.match(
        error.message,
        code === 401
          ? /session ended/
          : code === 403
            ? /account cannot read/
            : /configuration and access/,
      )
      return true
    })
  }
  assert.deepEqual(activity, ['console-session-expired'])
  t.mock.method(globalThis, 'fetch', async () => {
    throw new Error('synthetic-private-native-address')
  })
  await assert.rejects(read(), /configuration and access/)
  t.mock.method(
    globalThis,
    'fetch',
    async () => new Response('{"private":"synthetic-private-broken-json"', { status: 200 }),
  )
  await assert.rejects(read(), INVALID)
})

test('late success or401 after cancellation returns no evidence and cannot expire a replacement account', async (t) => {
  const activity = browser(t)
  for (const status of [200, 401]) {
    const controller = new AbortController()
    t.mock.method(globalThis, 'fetch', async () => {
      controller.abort()
      return Response.json(status === 200 ? lifecycle() : { detail: 'synthetic-private-expired' }, {
        status,
      })
    })
    await assert.rejects(read(controller.signal), { name: 'AbortError' })
  }
  assert.deepEqual(activity, [])
})

test('actual QueryClient account isolation aborts lifecycle reads and prevents late responses refilling removed private caches', async (t) => {
  browser(t)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const previous = ['performance', 'previous-context', 'service-lifecycle', PROBE, SOURCE]
  const current = ['performance', 'current-context', 'service-lifecycle', PROBE, SOURCE]
  let finish: (value: Response) => void = () => {}
  let begin: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    begin = resolve
  })
  let signal: AbortSignal | undefined
  t.mock.method(globalThis, 'fetch', async (_path: string, init: RequestInit) => {
    signal = init.signal as AbortSignal
    begin()
    return new Promise<Response>((resolve) => {
      finish = resolve
    })
  })
  const pending = client.fetchQuery({ queryKey: previous, queryFn: ({ signal }) => read(signal) })
  const cancelled = assert.rejects(pending)
  await started
  const retained = { data: lifecycle(), traceId: TRACE }
  client.setQueryData(current, retained)
  await purgeSessionQueries(client, {
    state: 'authenticated',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  await cancelled
  assert.equal(signal?.aborted, true)
  finish(Response.json(lifecycle()))
  await Promise.resolve()
  assert.equal(client.getQueryCache().find({ queryKey: previous, exact: true }), undefined)
  assert.deepEqual(client.getQueryData(current), retained)
  await purgeSessionQueries(client, {
    state: 'expired',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  assert.equal(client.getQueryData(current), undefined)
})
