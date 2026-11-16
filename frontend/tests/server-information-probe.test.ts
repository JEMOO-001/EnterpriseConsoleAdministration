import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { performanceApi } from '../src/api/performance.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const traceId = 'b'.repeat(32)
const result = {
  kind: 'server-information',
  label: 'Configured Server information',
  source_key: 'gis-primary',
  status: 'completed',
}

test('Server information uses a fixed relative route, configured alias and causal trace', async (t) => {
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
  const calls: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return Response.json(result, { headers: { 'x-console-trace-id': traceId } })
  })
  const controller = new AbortController()
  const signal = controller.signal
  assert.deepEqual(await performanceApi.serverInformation('gis-primary', signal), {
    traceId,
    result,
  })
  assert.equal(calls.length, 1)
  assert.equal(calls[0].path, '/api/performance/probes/server-information?source=gis-primary')
  controller.abort()
  assert.equal(calls[0].options.signal?.aborted, true)
  const headers = new Headers(calls[0].options.headers)
  assert.equal(headers.get('X-Console-Request'), '1')
  assert.equal(headers.get('Accept'), 'application/json')
  assert.equal(headers.get('Authorization'), null)
  assert.deepEqual(events, ['console-content-read'])
  for (const alias of ['', 'Portal', 'https://foreign.invalid', 'gis?source=other', 'a'.repeat(49)])
    await assert.rejects(
      performanceApi.serverInformation(alias, signal),
      /configured Server source alias/,
    )
  assert.equal(calls.length, 1)
  await assert.rejects(
    performanceApi.probe('server-information' as 'portal-information', signal),
    /two fixed Portal reads/,
  )
  assert.equal(calls.length, 1)
})

test('admission refusal returns no probe evidence and session refusal invokes shared recovery', async (t) => {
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
  let requests = 0
  t.mock.method(globalThis, 'fetch', async () => {
    requests += 1
    return Response.json({ detail: 'Registration admission unavailable.' }, { status })
  })
  await assert.rejects(
    performanceApi.serverInformation('gis-primary', new AbortController().signal),
    /Registration admission unavailable/,
  )
  assert.equal(requests, 1)
  assert.deepEqual(events, [])
  status = 401
  await assert.rejects(
    performanceApi.serverInformation('gis-primary', new AbortController().signal),
    /Registration admission unavailable/,
  )
  assert.equal(requests, 2)
  assert.deepEqual(events, ['console-session-expired'])
})

test('untrusted trace references and evidence for another alias cannot create retained links', async (t) => {
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  let response = Response.json(result, { headers: { 'x-console-trace-id': 'B'.repeat(32) } })
  t.mock.method(globalThis, 'fetch', async () => response)
  await assert.rejects(
    performanceApi.serverInformation('gis-primary', new AbortController().signal),
    /valid private trace reference/,
  )
  response = Response.json(
    { ...result, source_key: 'other' },
    { headers: { 'x-console-trace-id': traceId } },
  )
  await assert.rejects(
    performanceApi.serverInformation('gis-primary', new AbortController().signal),
    /selected Server source/,
  )
  response = Response.json(
    { ...result, kind: 'portal-information' },
    { headers: { 'x-console-trace-id': traceId } },
  )
  await assert.rejects(
    performanceApi.serverInformation('gis-primary', new AbortController().signal),
    /selected Server source/,
  )
})

test('account change cancels a Server read and removes source and retained performance caches', async (t) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const key = ['performance', 'old-context', 'server-information', 'gis-primary']
  client.setQueryData(
    ['monitoring-sources', 'old-context'],
    [{ key: 'gis-primary', kind: 'server' }],
  )
  client.setQueryData(['performance', 'old-context', traceId], { probe: result })
  const keep = ['performance', 'new-context', 'server-information', 'gis-primary']
  client.setQueryData(keep, { result })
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
    queryFn: ({ signal }) => performanceApi.serverInformation('gis-primary', signal),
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
  assert.equal(client.getQueryData(['monitoring-sources', 'old-context']), undefined)
  assert.equal(client.getQueryData(['performance', 'old-context', traceId]), undefined)
  assert.deepEqual(client.getQueryData(keep), { result })
})
