import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import {
  cohortHistoryApi,
  cohortHistoryHour,
  projectCohortHistory,
  type CohortHistoryItem,
} from '../src/api/cohort-history.ts'
import { cohortProbesApi } from '../src/api/cohort-probes.ts'
import { cohortVersion } from '../src/api/cohort-types.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'
import type { AuthStatus } from '../src/api/auth-types.ts'

const hour = '2026-10-18T09:00:00Z'
const now = Date.parse('2026-10-19T12:00:00Z')
const privateValue = 'synthetic-private-history-value'
const invalid = /saved capture history could not be verified/i

function item(): CohortHistoryItem {
  return {
    trace_id: 'a'.repeat(32),
    probe: 'retired-probe',
    source: 'old-server',
    started_at: '2026-10-18T09:00:00.000001Z',
    finished_at: '2026-10-18T09:00:06Z',
    status: 'succeeded',
  }
}
function history() {
  return {
    version: cohortVersion,
    hour_start: hour,
    hour_end: '2026-10-18T10:00:00Z',
    checked_at: '2026-10-19T12:00:00Z',
    retention_days: 30,
    items: [item()],
    truncated: false,
    unverified_records: false,
    time_basis: 'console_capture_started_at',
    query_evidence: 'not_evaluated',
    target_association: 'not_established',
    coverage: 'not_established',
  }
}
function saved() {
  const row = item()
  return {
    trace_id: row.trace_id,
    probe: row.probe,
    source: row.source,
    version: cohortVersion,
    started_at: row.started_at,
    completed_at: row.finished_at,
    eligibility: 'eligible',
    reason: 'admitted',
    basis: 'sampled_registration_lifecycle_layer_agreement',
    physical_continuity: 'not_established',
    query: {
      probe: row.probe,
      source: row.source,
      version: cohortVersion,
      status: 'completed',
      checked_at: '2026-10-18T09:00:05Z',
      duration_ms: '0',
      http_status: 200,
      returned_count: 0,
      arcgis_code: null,
      error_class: null,
      raw: privateValue,
    },
    baseline: {
      status: 'unavailable',
      reason: 'insufficient_history',
      sample_count: 0,
      minimum_samples: 5,
      maximum_samples: 50,
      median_duration_ms: null,
      difference_ms: null,
      oldest_sample_at: null,
      newest_sample_at: null,
    },
    raw: privateValue,
  }
}
function browser(t: TestContext) {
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
  t.mock.method(Date, 'now', () => now)
  return events
}

test('history uses one fixed private GET with cancellation and never expands captures or runs a native query', async (t) => {
  const events = browser(t)
  const controller = new AbortController()
  const signal = controller.signal
  const calls: string[] = []
  let sent: AbortSignal | null = null
  t.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    calls.push(path)
    sent = init.signal ?? null
    assert.ok(init.signal instanceof AbortSignal)
    assert.equal(init.method, 'GET')
    assert.equal(init.credentials, 'same-origin')
    assert.equal(init.cache, 'no-store')
    assert.equal(init.body, undefined)
    assert.equal(new Headers(init.headers).get('X-Console-Request'), '1')
    return Response.json({
      ...history(),
      raw: privateValue,
      items: [{ ...item(), payload: privateValue, query_duration_ms: 0, reason: 'admitted' }],
    })
  })
  const result = await cohortHistoryApi.read(hour, signal)
  assert.deepEqual(calls, [
    `/api/performance/cohort-probes/history?${new URLSearchParams({ hour_start: '2026-10-18T09:00:00.000Z' })}`,
  ])
  assert.equal(result.items[0].status, 'succeeded')
  assert.equal(result.query_evidence, 'not_evaluated')
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private|payload|query_duration|admitted/)
  assert.deepEqual(events, [])
  // The fetch signal is the caller signal combined with a 15 s timeout, so
  // it is a distinct object that must still abort when the caller aborts.
  controller.abort()
  assert.equal(sent?.aborted, true)
})

test('invalid or incomplete UTC selections cannot send history requests', async (t) => {
  browser(t)
  let requests = 0
  t.mock.method(globalThis, 'fetch', async () => {
    requests++
    return Response.json(history())
  })
  for (const value of [
    '2026-02-30T09:00:00Z',
    '2026-10-18T09:00:00',
    '2026-10-18T09:00:00+03:00',
    '2026-10-18T09:00:00.000001Z',
    '2026-10-18T09:01:00Z',
    '2026-10-19T12:00:00Z',
    '2026-09-18T09:00:00Z',
  ]) {
    await assert.rejects(cohortHistoryApi.read(value, new AbortController().signal))
  }
  assert.equal(requests, 0)
  assert.equal(
    cohortHistoryHour('2026-10-18T09:00:00.000000+00:00', now),
    '2026-10-18T09:00:00.000Z',
  )
  assert.throws(() => cohortHistoryHour(hour, Number.NaN))
})

test('index projection enforces hour, retention, fixed uncertainty and the 200-row cap', () => {
  for (const patch of [
    { version: 'other' },
    { hour_start: '2026-10-18T09:00:00.000001Z' },
    { hour_end: '2026-10-18T10:00:00.000001Z' },
    { checked_at: '2026-10-18T09:59:59.999999Z' },
    { retention_days: 1 },
    { retention_days: 31 },
    { retention_days: '30' },
    { truncated: 0 },
    { unverified_records: null },
    { time_basis: 'query_started_at' },
    { query_evidence: 'verified' },
    { target_association: 'established' },
    { coverage: 'complete' },
  ])
    assert.throws(() => projectCohortHistory({ ...history(), ...patch }, hour), invalid)
  const value = history()
  value.items = Array.from({ length: 200 }, (_, index) => ({
    ...item(),
    trace_id: index.toString(16).padStart(32, '0'),
  }))
  assert.equal(projectCohortHistory(value, hour).items.length, 200)
  value.items.push({ ...item(), trace_id: 'f'.repeat(32) })
  assert.throws(() => projectCohortHistory(value, hour), invalid)
})

test('capture starts remain half-open and microsecond ordered; operation states cannot invent query results', () => {
  for (const patch of [
    { trace_id: 'bad' },
    { probe: '../private' },
    { source: 'https://private.example' },
    { status: 'eligible' },
    { started_at: '2026-10-18T08:59:59.999999Z' },
    { started_at: '2026-10-18T10:00:00Z' },
    { finished_at: '2026-10-18T09:00:00Z' },
    { finished_at: '2026-10-19T12:00:00.000001Z' },
    { finished_at: null },
    { status: 'running' },
  ])
    assert.throws(
      () => projectCohortHistory({ ...history(), items: [{ ...item(), ...patch }] }, hour),
      invalid,
    )
  const running = {
    ...item(),
    started_at: '2026-10-18T09:59:59.999999Z',
    status: 'running',
    finished_at: null,
  }
  assert.equal(
    projectCohortHistory({ ...history(), items: [running] }, hour).items[0].finished_at,
    null,
  )
  for (const items of [
    [item(), item()],
    [{ ...item(), trace_id: 'b'.repeat(32) }, item()],
    [
      { ...item(), started_at: '2026-10-18T09:00:00.000002Z' },
      { ...item(), trace_id: 'b'.repeat(32) },
    ],
  ]) {
    assert.throws(() => projectCohortHistory({ ...history(), items }, hour), invalid)
  }
})

test('opening one saved capture sends only its existing GET and preserves zero query duration', async (t) => {
  const events = browser(t)
  const calls: string[] = []
  const controller = new AbortController()
  const signal = controller.signal
  let sent: AbortSignal | null = null
  t.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    calls.push(path)
    sent = init.signal ?? null
    assert.ok(init.signal instanceof AbortSignal)
    return Response.json(saved())
  })
  const result = await cohortHistoryApi.readSaved(item(), signal)
  assert.deepEqual(calls, [`/api/performance/cohort-probes/${item().trace_id}`])
  assert.equal(result.query?.duration_ms, '0')
  assert.equal(result.query?.returned_count, 0)
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private|raw/)
  controller.abort()
  assert.equal(sent?.aborted, true)
  assert.deepEqual(events, [])
})

test('saved selection drift is refused while genuinely missing query payloads remain unknown', async (t) => {
  browser(t)
  let body: unknown = { ...saved(), started_at: '2026-10-18T09:00:00.000002Z' }
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  await assert.rejects(cohortHistoryApi.readSaved(item(), new AbortController().signal), invalid)
  body = {
    ...saved(),
    query: null,
    eligibility: 'ineligible',
    reason: 'capture_missing',
    baseline: { ...saved().baseline, reason: 'capture_missing' },
  }
  const result = await cohortHistoryApi.readSaved(item(), new AbortController().signal)
  assert.equal(result.query, null)
  assert.equal(result.eligibility, 'ineligible')
  assert.equal(result.baseline.status, 'unavailable')
})

test('invalid saved selectors cannot send requests or manufacture a native capture', async (t) => {
  browser(t)
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    calls++
    return Response.json(saved())
  })
  const signal = new AbortController().signal
  await assert.rejects(cohortProbesApi.read('../run', item().probe, item().source, signal))
  await assert.rejects(cohortProbesApi.read(item().trace_id, 'bad/source', item().source, signal))
  await assert.rejects(cohortHistoryApi.readSaved({ ...item(), started_at: 'not-a-time' }, signal))
  assert.equal(calls, 0)
})

test('genuine expiry uses shared recovery without private error text or read activity', async (t) => {
  const events = browser(t)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ code: 'SESSION_EXPIRED', message: privateValue }, { status: 401 }),
  )
  await assert.rejects(
    cohortHistoryApi.read(hour, new AbortController().signal),
    (error: unknown) => {
      assert.ok(error instanceof ConsoleReadError)
      assert.equal(error.status, 401)
      assert.doesNotMatch(error.message, new RegExp(privateValue))
      return true
    },
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('account purge cancels index and selected saved reads; ignored late401 cannot expire the replacement session', async (t) => {
  const events = browser(t)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const reads: { signal: AbortSignal; finish: () => void }[] = []
  t.mock.method(
    globalThis,
    'fetch',
    async (_path: string, init: RequestInit) =>
      new Promise<Response>((resolve) => {
        reads.push({
          signal: init.signal as AbortSignal,
          finish: () => resolve(Response.json({ message: privateValue }, { status: 401 })),
        })
      }),
  )
  const first = client
    .fetchQuery({
      queryKey: ['performance', 'old', 'cohort-history', hour],
      queryFn: ({ signal }) => cohortHistoryApi.read(hour, signal),
    })
    .catch((error: unknown) => error)
  const second = client
    .fetchQuery({
      queryKey: ['performance', 'old', 'cohort-saved', item().trace_id],
      queryFn: ({ signal }) => cohortHistoryApi.readSaved(item(), signal),
    })
    .catch((error: unknown) => error)
  assert.equal(reads.length, 2)
  client.setQueryData(['performance', 'new', 'cohort-history', hour], 'new-private-history')
  await purgeSessionQueries(client, { state: 'authenticated', context_id: 'new' } as AuthStatus)
  assert.ok(reads.every((read) => read.signal.aborted))
  reads.forEach((read) => read.finish())
  await Promise.all([first, second])
  assert.equal(client.getQueryData(['performance', 'old', 'cohort-history', hour]), undefined)
  assert.equal(
    client.getQueryData(['performance', 'old', 'cohort-saved', item().trace_id]),
    undefined,
  )
  assert.equal(
    client.getQueryData(['performance', 'new', 'cohort-history', hour]),
    'new-private-history',
  )
  assert.deepEqual(events, [])
})
