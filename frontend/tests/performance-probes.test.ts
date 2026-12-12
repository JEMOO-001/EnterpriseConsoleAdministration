import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { performanceApi } from '../src/api/performance.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const traceId = 'a'.repeat(32)

test('fixed probe requests carry an abort signal and a validated causal trace reference', async (t) => {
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
  const calls: { path: string; options: RequestInit }[] = []
  const result = { kind: 'portal-search', status: 'completed' }
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return Response.json(result, { headers: { 'x-console-trace-id': traceId } })
  })
  const controller = new AbortController()
  const signal = controller.signal
  assert.deepEqual(await performanceApi.probe('portal-search', signal), { traceId, result })
  assert.equal(calls.length, 1)
  assert.equal(calls[0].path, '/api/performance/probes/portal-search')
  // The fetch signal is the caller signal combined with a 15 s timeout, so
  // it is a distinct object that must still abort when the caller aborts.
  controller.abort()
  assert.equal(calls[0].options.signal?.aborted, true)
  assert.equal(new Headers(calls[0].options.headers).get('X-Console-Request'), '1')
  await assert.rejects(
    performanceApi.probe('https://foreign.invalid/' as 'portal-search', signal),
    /two fixed Portal reads/,
  )
  assert.equal(calls.length, 1)
  assert.deepEqual(events, ['console-content-read'])
})

test('missing trace references cannot become a retained diagnosis link', async (t) => {
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json(
      { status: 'completed' },
      { headers: { 'x-console-trace-id': 'private-untrusted-reference' } },
    ),
  )
  await assert.rejects(
    performanceApi.probe('portal-information', new AbortController().signal),
    /valid private trace reference/,
  )
})

test('session purge aborts a pending fixed probe and removes its private cached evidence', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const key = ['performance', 'previous-context', 'fixed-probe', 'portal-information']
  let reached: () => void = () => {}
  const began = new Promise<void>((resolve) => {
    reached = resolve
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
        reached()
      }),
  })
  const refused = assert.rejects(pending)
  await began
  await purgeSessionQueries(client)
  await refused
  assert.equal(aborted, true)
  assert.equal(client.getQueryCache().find({ queryKey: key, exact: true }), undefined)
  client.clear()
})
