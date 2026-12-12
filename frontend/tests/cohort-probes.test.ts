import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { cohortProbesApi } from '../src/api/cohort-probes.ts'
import { cohortVersion } from '../src/api/cohort-types.ts'
import { projectCohortReport } from '../src/api/cohort-projection.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const probe = 'roads-map'
const source = 'gis-primary'
const trace = 'a'.repeat(32)
const invalid = /could not verify.*comparison evidence/i

function query() {
  return {
    probe,
    source,
    version: cohortVersion,
    status: 'completed',
    checked_at: '2026-10-17T10:00:00.000001Z',
    duration_ms: '12',
    http_status: 200,
    returned_count: 0,
    arcgis_code: null,
    error_class: null,
    network_phases: { private: 'synthetic-private-peer' },
    limitations: ['synthetic-extra-note'],
  }
}

function report() {
  return {
    trace_id: trace,
    probe,
    source,
    version: cohortVersion,
    query: query(),
    started_at: '2026-10-17T10:00:00Z',
    completed_at: '2026-10-17T10:00:01Z',
    eligibility: 'eligible',
    reason: 'admitted',
    basis: 'sampled_registration_lifecycle_layer_agreement',
    physical_continuity: 'not_established',
    baseline: {
      status: 'available',
      reason: 'available',
      sample_count: 5,
      minimum_samples: 5,
      maximum_samples: 50,
      median_duration_ms: '10.5',
      difference_ms: '1.5',
      oldest_sample_at: '2026-10-17T09:00:00Z',
      newest_sample_at: '2026-10-17T09:59:59.999999Z',
    },
    before_digest: 'synthetic-private-digest',
    user: 'synthetic-private-user',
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

const run = (signal = new AbortController().signal) => cohortProbesApi.run(probe, source, signal)

test('one manual action captures once then reads its sealed private reference; only summary facts cross projection', async (t) => {
  const events = browser(t)
  const calls: { path: string; init: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    calls.push({ path, init })
    return calls.length === 1
      ? Response.json(
          { query: query(), recording: 'provisional' },
          { headers: { 'X-Console-Trace-ID': trace } },
        )
      : Response.json(report())
  })
  const controller = new AbortController()
  const signal = controller.signal
  const result = await run(signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    [
      `/api/performance/cohort-probes/run?probe=${probe}`,
      `/api/performance/cohort-probes/${trace}`,
    ],
  )
  controller.abort()
  for (const call of calls) {
    assert.equal(call.init.signal?.aborted, true)
    assert.equal(call.init.method, 'GET')
    assert.equal(call.init.body, undefined)
    assert.equal(call.init.credentials, 'same-origin')
    assert.equal(call.init.cache, 'no-store')
    assert.equal(new Headers(call.init.headers).get('X-Console-Request'), '1')
  }
  assert.equal(result.report?.baseline.median_duration_ms, '10.5')
  assert.equal(result.reportUnavailable, false)
  assert.doesNotMatch(
    JSON.stringify(result),
    /synthetic-private|synthetic-extra|network_phases|before_digest/,
  )
  assert.deepEqual(events, [])
})

test('cross-selection references, impossible outcomes, invalid UTC and ineligible comparison claims are withheld', () => {
  for (const patch of [
    { trace_id: 'b'.repeat(32) },
    { probe: 'other' },
    { source: 'other' },
    { version: 'old-version' },
    { started_at: '2026-02-30T10:00:00Z' },
    { started_at: '2026-10-17T10:00:00+03:00' },
    { completed_at: '2026-10-17T10:00:00Z' },
    { physical_continuity: 'established' },
    { eligibility: 'ineligible', reason: 'overlap' },
    { reason: 'synthetic-private-reason' },
  ])
    assert.throws(
      () => projectCohortReport({ ...report(), ...patch }, trace, probe, source),
      invalid,
    )
  for (const patch of [
    { sample_count: 4 },
    { sample_count: 51 },
    { minimum_samples: 1 },
    { maximum_samples: 500 },
    { median_duration_ms: '90000.5' },
    { median_duration_ms: '10.50' },
    { difference_ms: '2.5' },
    { newest_sample_at: '2026-10-17T10:00:00.000000Z' },
    { oldest_sample_at: '2026-10-17T09:59:59.9999999Z' },
    { status: 'unavailable' },
  ])
    assert.throws(
      () =>
        projectCohortReport(
          { ...report(), baseline: { ...report().baseline, ...patch } },
          trace,
          probe,
          source,
        ),
      invalid,
    )
  for (const patch of [
    { duration_ms: '90001' },
    { duration_ms: 12 },
    { duration_ms: '12.5' },
    { returned_count: 1 },
    { checked_at: '2026-10-17T10:00:00.0000001Z' },
    { http_status: 403 },
    { arcgis_code: 403 },
  ])
    assert.throws(
      () =>
        projectCohortReport({ ...report(), query: { ...query(), ...patch } }, trace, probe, source),
      invalid,
    )
})

test('zero medians and negative exact half-millisecond differences remain comparable without a percentage', () => {
  const body = report()
  Object.assign(body.baseline, { median_duration_ms: '0', difference_ms: '12' })
  assert.equal(projectCohortReport(body, trace, probe, source).baseline.median_duration_ms, '0')
  Object.assign(body.baseline, { median_duration_ms: '12.5', difference_ms: '-0.5' })
  assert.equal(projectCohortReport(body, trace, probe, source).baseline.difference_ms, '-0.5')
})

test('no retained read occurs for invalid selector, untrusted trace or non-provisional capture', async (t) => {
  browser(t)
  let calls = 0
  let body: unknown = { query: query(), recording: 'eligible' }
  let reference = trace
  t.mock.method(globalThis, 'fetch', async () => {
    calls++
    return Response.json(body, { headers: { 'X-Console-Trace-ID': reference } })
  })
  await assert.rejects(
    cohortProbesApi.run('https://outside.invalid', source, new AbortController().signal),
  )
  assert.equal(calls, 0)
  await assert.rejects(run(), invalid)
  body = { query: query(), recording: 'provisional' }
  reference = '../private'
  await assert.rejects(run(), invalid)
  assert.equal(calls, 2)
})

test('retained storage failure preserves query outcome without claiming eligibility or repeating the native capture', async (t) => {
  browser(t)
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () =>
    ++calls === 1
      ? Response.json(
          { query: query(), recording: 'provisional' },
          { headers: { 'X-Console-Trace-ID': trace } },
        )
      : Response.json({ detail: 'synthetic-private-native-error' }, { status: 503 }),
  )
  const result = await run()
  assert.equal(calls, 2)
  assert.equal(result.query.status, 'completed')
  assert.equal(result.report, null)
  assert.equal(result.reportUnavailable, true)
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private/)
})

test('retained query drift is refused and an active 401 ends the session without a partial display', async (t) => {
  const events = browser(t)
  let calls = 0
  let status = 200
  t.mock.method(globalThis, 'fetch', async () =>
    ++calls % 2 === 1
      ? Response.json(
          { query: query(), recording: 'provisional' },
          { headers: { 'X-Console-Trace-ID': trace } },
        )
      : Response.json(
          status === 200 ? { ...report(), query: { ...query(), duration_ms: '13' } } : {},
          { status },
        ),
  )
  await assert.rejects(run(), invalid)
  status = 401
  await assert.rejects(
    run(),
    (error: unknown) => error instanceof ConsoleReadError && error.status === 401,
  )
  assert.equal(events.length, 1)
  assert.equal(calls, 4)
})

test('a late cancelled-account 401 does not expire the replacement session or publish old evidence', async (t) => {
  const events = browser(t)
  const controller = new AbortController()
  let finish: (response: Response) => void = () => {
    throw new Error('Second request not reached')
  }
  let ready: () => void = () => {}
  const entered = new Promise<void>((resolve) => {
    ready = resolve
  })
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    if (++calls === 1)
      return Response.json(
        { query: query(), recording: 'provisional' },
        { headers: { 'X-Console-Trace-ID': trace } },
      )
    ready()
    return new Promise<Response>((resolve) => {
      finish = resolve
    })
  })
  const pending = run(controller.signal)
  await entered
  controller.abort()
  finish(Response.json({}, { status: 401 }))
  await assert.rejects(
    pending,
    (error: unknown) => error instanceof DOMException && error.name === 'AbortError',
  )
  assert.deepEqual(events, [])
  assert.equal(calls, 2)
})

test('observed query evidence belongs to the existing purged performance family', async () => {
  const client = new QueryClient()
  const key = ['performance', 'old-account', 'observed-service-query', probe, source]
  client.setQueryData(key, report())
  await purgeSessionQueries(client)
  assert.equal(client.getQueryData(key), undefined)
  client.clear()
})
