import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { performanceApi } from '../src/api/performance.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const traceId = 'c'.repeat(32)
const configured = {
  key: 'parcels-query',
  label: 'Approved parcel layer',
  source_key: 'gis-primary',
}
const result = {
  kind: 'service-empty-count',
  label: 'Configured service empty-count query',
  source_key: configured.source_key,
  service_key: configured.key,
  status: 'completed',
  returned_count: 0,
}

test('configured catalog and service query use only fixed routes and alias parameters', async (t) => {
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const calls: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return path === '/api/performance/service-probes'
      ? Response.json([configured])
      : Response.json(result, { headers: { 'x-console-trace-id': traceId } })
  })
  const controller = new AbortController()
  const signal = controller.signal
  assert.deepEqual(await performanceApi.serviceProbes(signal), [configured])
  assert.deepEqual(await performanceApi.serviceEmptyCount(configured, signal), { traceId, result })
  assert.equal(calls.length, 2)
  assert.equal(calls[0].path, '/api/performance/service-probes')
  assert.equal(calls[1].path, '/api/performance/probes/service-empty-count?probe=parcels-query')
  controller.abort()
  for (const call of calls) {
    assert.equal(call.options.signal?.aborted, true)
    const headers = new Headers(call.options.headers)
    assert.equal(headers.get('X-Console-Request'), '1')
    assert.equal(headers.get('Authorization'), null)
    assert.equal(call.options.body, undefined)
  }
  for (const key of ['', 'Portal', 'https://foreign.invalid', 'layer/query', 'a'.repeat(49)])
    await assert.rejects(
      performanceApi.serviceEmptyCount({ ...configured, key }, signal),
      /configured service probe alias/,
    )
  await assert.rejects(
    performanceApi.serviceEmptyCount(
      { ...configured, source_key: 'https://foreign.invalid' },
      signal,
    ),
    /configured service probe alias/,
  )
  await assert.rejects(
    performanceApi.serviceEmptyCount(
      { ...configured, key: undefined } as unknown as typeof configured,
      signal,
    ),
    /configured service probe alias/,
  )
  await assert.rejects(
    performanceApi.probe('service-empty-count' as 'portal-search', signal),
    /two fixed Portal reads/,
  )
  assert.equal(calls.length, 2)
})

test('service admission refuses evidence without expiring the account; genuine 401 recovers', async (t) => {
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  const events: string[] = []
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  let status = 503
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Service query admission unavailable.' }, { status }),
  )
  const signal = new AbortController().signal
  await assert.rejects(
    performanceApi.serviceEmptyCount(configured, signal),
    /admission unavailable/,
  )
  assert.deepEqual(events, [])
  status = 422
  await assert.rejects(
    performanceApi.serviceEmptyCount(configured, signal),
    /admission unavailable/,
  )
  assert.deepEqual(events, [])
  status = 401
  await assert.rejects(
    performanceApi.serviceEmptyCount(configured, signal),
    /admission unavailable/,
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('count evidence must match the selected aliases, outcome and causal trace', async (t) => {
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  let body: object = result
  let reference = traceId
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json(body, { headers: { 'x-console-trace-id': reference } }),
  )
  const signal = new AbortController().signal
  for (const patch of [
    { kind: 'server-information' },
    { service_key: 'other-query' },
    { source_key: 'other-server' },
    { returned_count: 1 },
    { returned_count: false },
    { returned_count: null },
    { status: 'failed', returned_count: 0 },
    { status: 'unexpected', returned_count: null },
  ]) {
    body = { ...result, ...patch }
    await assert.rejects(performanceApi.serviceEmptyCount(configured, signal), /valid evidence/)
  }
  body = { ...result, status: 'failed', returned_count: null, error_class: 'PORTAL_API_ERROR' }
  assert.deepEqual(await performanceApi.serviceEmptyCount(configured, signal), {
    traceId,
    result: body,
  })
  body = result
  reference = 'C'.repeat(32)
  await assert.rejects(
    performanceApi.serviceEmptyCount(configured, signal),
    /valid private trace reference/,
  )
})

test('account change aborts the query and removes service catalog and retained evidence', async (t) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const key = [
    'performance',
    'old-context',
    'service-empty-count',
    configured.key,
    configured.source_key,
  ]
  const catalogKey = ['performance', 'old-context', 'service-probes']
  const retainedKey = ['performance', 'old-context', traceId]
  const keep = ['performance', 'new-context', 'service-probes']
  client.setQueryData(catalogKey, [configured])
  client.setQueryData(retainedKey, { probe: result })
  client.setQueryData(keep, [configured])
  let started: () => void = () => {}
  const began = new Promise<void>((resolve) => {
    started = resolve
  })
  let aborted = false
  t.mock.method(
    globalThis,
    'fetch',
    async (_path: string, options: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        options.signal?.addEventListener(
          'abort',
          () => {
            aborted = true
            reject(new Error('synthetic cancellation'))
          },
          { once: true },
        )
        started()
      }),
  )
  const pending = client.fetchQuery({
    queryKey: key,
    queryFn: ({ signal }) => performanceApi.serviceEmptyCount(configured, signal),
  })
  const refused = assert.rejects(pending)
  await began
  await purgeSessionQueries(client, {
    state: 'authenticated',
    context_id: 'new-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  await refused
  assert.equal(aborted, true)
  assert.equal(client.getQueryCache().find({ queryKey: key, exact: true }), undefined)
  assert.equal(client.getQueryData(catalogKey), undefined)
  assert.equal(client.getQueryData(retainedKey), undefined)
  assert.deepEqual(client.getQueryData(keep), [configured])
})
