import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { usageLogContextApi } from '../src/api/usage-log-context.ts'
import { logContextHour } from '../src/features/monitoring/log-context-hour.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const source = 'server-one'
const report = `report-${'a'.repeat(16)}`
const resource = `resource-${'b'.repeat(16)}`
const hour = '2026-10-09T23:00:00.000Z'

function contextReport() {
  return {
    source_association: 'unknown',
    comparison: {
      source,
      report_ref: report,
      resource_ref: resource,
      metric: 'RequestAvgResponseTime',
      unit: 'seconds',
      resolution: 'hourly',
      continuity: 'unknown',
      hour_start: hour,
      hour_end: '2026-10-10T00:00:00Z',
      selected: { start_at: hour, end_at: '2026-10-10T00:00:00Z' },
    },
    logs: {
      from_time: hour,
      to_time: '2026-10-10T00:00:00Z',
      result: { target: source, logs: [] as { target: string; time: string; level: string }[] },
    },
  }
}

test('log context refuses incomplete, unaligned and expired windows while accepting the 90-day boundary', () => {
  const now = new Date('2026-10-10T00:00:00Z')
  const earliest = new Date(now.getTime() - 90 * 86_400_000)
  assert.equal(logContextHour(earliest.toISOString().slice(0, 16), now), earliest.toISOString())
  assert.equal(logContextHour('2026-10-09T23:00', now), hour)
  assert.equal(logContextHour('2026-10-10T00:00', now), null)
  assert.equal(logContextHour('2026-10-09T23:30', now), null)
  assert.equal(logContextHour('2026-02-30T12:00', now), null)
  assert.equal(logContextHour('2026-10-09T23:00+03:00', now), null)
  assert.equal(
    logContextHour(new Date(earliest.getTime() - 3_600_000).toISOString().slice(0, 16), now),
    null,
  )
})

test('context reads keep the fixed scope, abort signal and actual Console trace header', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const trace = 'c'.repeat(32)
  let path = ''
  let options: RequestInit = {}
  t.mock.method(globalThis, 'fetch', async (target: string, init: RequestInit) => {
    path = target
    options = init
    return Response.json(contextReport(), { headers: { 'X-Console-Trace-ID': trace } })
  })
  const controller = new AbortController()
  const signal = controller.signal
  const result = await usageLogContextApi.read(source, report, resource, hour, signal)
  const url = new URL(path, 'http://console.invalid')
  assert.equal(url.pathname, '/api/monitoring/history/log-context')
  assert.deepEqual(
    [...url.searchParams.keys()],
    ['source', 'report_ref', 'resource_ref', 'hour_start'],
  )
  assert.equal(url.searchParams.get('source'), source)
  assert.equal(url.searchParams.get('hour_start'), hour)
  controller.abort()
  assert.equal(options.signal?.aborted, true)
  assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
  assert.equal(result.traceId, trace)
  assert.equal(result.report.source_association, 'unknown')
})

test('native references and malformed headers cannot become Console trace links', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  for (const value of [null, 'native-server-request', '../foreign', 'a'.repeat(33)]) {
    t.mock.method(globalThis, 'fetch', async () =>
      Response.json(
        { ...contextReport(), trace_id: 'd'.repeat(32) },
        { headers: value === null ? {} : { 'X-Console-Trace-ID': value } },
      ),
    )
    const result = await usageLogContextApi.read(
      source,
      report,
      resource,
      hour,
      new AbortController().signal,
    )
    assert.equal(result.traceId, null)
  }
})

test('wrong source, series, hour or out-of-window events cannot be displayed as selected context', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const variants = [
    (value: ReturnType<typeof contextReport>) => {
      value.comparison.source = 'other-server'
    },
    (value: ReturnType<typeof contextReport>) => {
      value.comparison.resource_ref = 'other-resource'
    },
    (value: ReturnType<typeof contextReport>) => {
      value.comparison.report_ref = 'other-report'
    },
    (value: ReturnType<typeof contextReport>) => {
      value.comparison.hour_start = '2026-10-09T22:00:00Z'
    },
    (value: ReturnType<typeof contextReport>) => {
      value.logs.result.target = 'other-server'
    },
    (value: ReturnType<typeof contextReport>) => {
      value.logs.to_time = '2026-10-10T01:00:00Z'
    },
    (value: ReturnType<typeof contextReport>) => {
      value.logs.result.logs.push({
        target: source,
        time: '2026-10-10T00:00:00Z',
        level: 'WARNING',
      })
    },
  ]
  for (const change of variants) {
    const value = contextReport()
    change(value)
    t.mock.method(globalThis, 'fetch', async () => Response.json(value))
    await assert.rejects(
      usageLogContextApi.read(source, report, resource, hour, new AbortController().signal),
      /selected Server and UTC hour/,
    )
  }
})

test('expired context requests invoke shared recovery without returning private evidence', async (t) => {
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
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Session ended' }, { status: 401 }),
  )
  await assert.rejects(
    usageLogContextApi.read(source, report, resource, hour, new AbortController().signal),
    /Session ended/,
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('account purge aborts an actual pending context request and removes its private cache', async (t) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const key = ['usage-log-context', 'previous-context', source, report, resource, hour]
  let begin: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    begin = resolve
  })
  let aborted = false
  t.mock.method(
    globalThis,
    'fetch',
    (_target: string, options: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        options.signal!.addEventListener(
          'abort',
          () => {
            aborted = true
            reject(new DOMException('Aborted', 'AbortError'))
          },
          { once: true },
        )
        begin()
      }),
  )
  const pending = client.fetchQuery({
    queryKey: key,
    queryFn: ({ signal }) => usageLogContextApi.read(source, report, resource, hour, signal),
  })
  const refusal = assert.rejects(pending)
  await started
  await purgeSessionQueries(client)
  await refusal
  assert.equal(aborted, true)
  assert.equal(client.getQueryCache().find({ queryKey: key, exact: true }), undefined)
})
