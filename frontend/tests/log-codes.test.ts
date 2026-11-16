import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { monitoringApi } from '../src/api/monitoring.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

test('manual logs send selected native codes with the bounded source request and keep captured metadata', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  let path = ''
  let options: RequestInit = {}
  t.mock.method(globalThis, 'fetch', async (target: string, init: RequestInit) => {
    path = target
    options = init
    return Response.json({ applied_codes: '120004,120100-120110', result: { logs: [] } })
  })
  const controller = new AbortController()
  const signal = controller.signal
  const params = new URLSearchParams({
    source: 'Portal',
    from_time: '2026-10-09T22:00:00Z',
    to_time: '2026-10-09T23:00:00Z',
    level: 'WARNING',
    codes: '0120004, 120100-120110',
  })
  const inspection = await monitoringApi.logs(params.toString(), signal)
  const url = new URL(path, 'http://console.invalid')
  assert.equal(url.pathname, '/api/logs')
  assert.equal(url.searchParams.get('source'), 'Portal')
  assert.equal(url.searchParams.get('codes'), '0120004, 120100-120110')
  assert.equal(url.searchParams.getAll('codes').length, 1)
  assert.equal(url.searchParams.get('level'), 'WARNING')
  controller.abort()
  assert.equal(options.signal?.aborted, true)
  assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
  assert.equal(inspection.applied_codes, '120004,120100-120110')
})

test('saved log evidence preserves its captured selector and legacy absence without inferring from event codes', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  for (const selection of ['40001', '', undefined]) {
    let path = ''
    t.mock.method(globalThis, 'fetch', async (target: string) => {
      path = target
      return Response.json({
        kind: 'logs',
        source: 'server-one',
        report: {
          ...(selection === undefined ? {} : { applied_codes: selection }),
          result: { logs: [{ code: 40001 }] },
        },
      })
    })
    const saved = await monitoringApi.latest('logs', 'server-one', new AbortController().signal)
    assert.equal(new URL(path, 'http://console.invalid').searchParams.get('source'), 'server-one')
    assert.equal(saved?.kind, 'logs')
    if (saved?.kind !== 'logs') assert.fail('Expected saved log collection')
    assert.equal(saved.report.applied_codes, selection)
  }
})

test('different code and source selections retain separate private requests and account purge aborts a pending read', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const requests: string[] = []
  let pendingStarted: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    pendingStarted = resolve
  })
  let aborted = false
  t.mock.method(globalThis, 'fetch', (path: string, options: RequestInit) => {
    requests.push(path)
    const params = new URL(path, 'http://console.invalid').searchParams
    if (params.get('codes') === '50001') {
      return new Promise<Response>((_resolve, reject) => {
        options.signal!.addEventListener(
          'abort',
          () => {
            aborted = true
            reject(new DOMException('Aborted', 'AbortError'))
          },
          { once: true },
        )
        pendingStarted()
      })
    }
    return Promise.resolve(Response.json({ applied_codes: params.get('codes') }))
  })
  for (const selection of [
    { source: 'Portal', codes: '40001' },
    { source: 'Portal', codes: '40002' },
    { source: 'server-one', codes: '40001' },
  ]) {
    const params = new URLSearchParams(selection).toString()
    const result = await client.fetchQuery({
      queryKey: ['logs', 'previous-context', params],
      queryFn: ({ signal }) => monitoringApi.logs(params, signal),
    })
    assert.equal(result.applied_codes, selection.codes)
  }
  const params = new URLSearchParams({ source: 'server-one', codes: '50001' }).toString()
  const pending = client.fetchQuery({
    queryKey: ['logs', 'previous-context', params],
    queryFn: ({ signal }) => monitoringApi.logs(params, signal),
  })
  const refusal = assert.rejects(pending)
  await started
  await purgeSessionQueries(client)
  await refusal
  assert.equal(requests.length, 4)
  assert.equal(aborted, true)
  assert.equal(client.getQueryCache().findAll({ queryKey: ['logs'] }).length, 0)
})
