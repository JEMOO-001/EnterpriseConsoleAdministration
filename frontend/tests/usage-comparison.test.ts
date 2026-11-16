import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { usageComparisonApi } from '../src/api/usage-comparison.ts'
import { comparisonHour, latestCompletedHour } from '../src/features/monitoring/comparison-hour.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

test('comparison fields use completed exact UTC hours across date boundaries', () => {
  const now = new Date('2026-10-09T00:45:00Z')
  assert.equal(latestCompletedHour(now), '2026-10-08T23:00')
  assert.equal(comparisonHour('2026-10-08T23:00', now), '2026-10-08T23:00:00.000Z')
  assert.equal(comparisonHour('2026-10-09T00:00', now), null)
  assert.equal(comparisonHour('2026-10-08T23:30', now), null)
  assert.equal(comparisonHour('2026-02-30T12:00', now), null)
  assert.equal(comparisonHour('2026-10-08T23:00+03:00', now), null)
  assert.equal(comparisonHour('0001-01-01T00:00', now), null)
  assert.equal(latestCompletedHour(new Date('2024-03-01T00:00:00Z')), '2024-02-29T23:00')
})

test('retained comparison request encodes only the fixed resource and hour selection', async (t) => {
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  let path = ''
  let options: RequestInit = {}
  t.mock.method(globalThis, 'fetch', async (target: string, init: RequestInit) => {
    path = target
    options = init
    return Response.json({ comparison_availability: 'insufficient_history' })
  })
  const controller = new AbortController()
  const signal = controller.signal
  await usageComparisonApi.read(
    'server+one',
    `report-${'a'.repeat(16)}`,
    `resource-${'b'.repeat(16)}`,
    '2026-10-08T23:00:00.000Z',
    signal,
  )
  const url = new URL(path, 'http://console.invalid')
  assert.equal(url.pathname, '/api/monitoring/history/comparison')
  assert.deepEqual(
    [...url.searchParams.keys()],
    ['source', 'report_ref', 'resource_ref', 'hour_start'],
  )
  assert.equal(url.searchParams.get('source'), 'server+one')
  assert.equal(url.searchParams.get('hour_start'), '2026-10-08T23:00:00.000Z')
  // The fetch signal is the caller signal combined with a 15 s timeout, so
  // it is a distinct object that must still abort when the caller aborts.
  controller.abort()
  assert.equal(options.signal?.aborted, true)
  assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
})

test('expired comparison reads invoke shared session recovery', async (t) => {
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
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Session ended' }, { status: 401 }),
  )
  await assert.rejects(
    usageComparisonApi.read(
      'server',
      `report-${'a'.repeat(16)}`,
      `resource-${'b'.repeat(16)}`,
      '2026-10-08T23:00:00.000Z',
      new AbortController().signal,
    ),
    /Session ended/,
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('account cache purge aborts pending comparison and removes private retained statistics', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const key = ['usage-comparison', 'previous-context', 'server', 'report', 'resource', 'hour']
  let began: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    began = resolve
  })
  let aborted = false
  const pending = client.fetchQuery({
    queryKey: key,
    queryFn: ({ signal }) =>
      new Promise((_resolve, reject) => {
        signal.addEventListener(
          'abort',
          () => {
            aborted = true
            reject(new Error('synthetic abort'))
          },
          { once: true },
        )
        began()
      }),
  })
  const refusal = assert.rejects(pending)
  await started
  await purgeSessionQueries(client)
  await refusal
  assert.equal(aborted, true)
  assert.equal(client.getQueryCache().find({ queryKey: key, exact: true }), undefined)
  client.clear()
})
