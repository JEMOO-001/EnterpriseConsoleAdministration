import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient, QueryObserver } from '@tanstack/react-query'
import { logSettingsApi } from '../src/api/log-settings.ts'
import { nativeSettingText } from '../src/features/monitoring/native-setting-format.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'
import { currentLogSettings } from '../src/features/monitoring/log-settings-selection.ts'

function snapshot(source = 'Portal') {
  return {
    source,
    checked_at: '2026-10-10T06:00:00Z',
    outcome: 'read',
    log_level: { state: 'reported', value: 'WARNING' },
    max_log_file_age_days: { state: 'reported', value: 0 },
    max_error_reports_count:
      source === 'Portal'
        ? { state: 'not_applicable', value: null }
        : { state: 'reported', value: 0 },
    observations: [],
    limitations: [],
  }
}

test('native setting presentation preserves reported zero, missing, invalid and inapplicable evidence', () => {
  assert.equal(nativeSettingText({ state: 'reported', value: 0 }, 'days'), '0 days')
  assert.equal(nativeSettingText({ state: 'reported', value: 'OFF' }), 'OFF')
  assert.equal(nativeSettingText({ state: 'missing', value: null }), 'Unknown (not reported)')
  assert.equal(
    nativeSettingText({ state: 'invalid', value: null }),
    'Unknown (invalid reported value)',
  )
  assert.equal(nativeSettingText({ state: 'not_applicable', value: null }), 'Not applicable')
})

test('settings use one fixed relative source route, actual abort signal and Console trace header', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  for (const source of ['Portal', 'server-one']) {
    let path = ''
    let options: RequestInit = {}
    t.mock.method(globalThis, 'fetch', async (target: string, init: RequestInit) => {
      path = target
      options = init
      return Response.json(snapshot(source), { headers: { 'X-Console-Trace-ID': 'a'.repeat(32) } })
    })
    const controller = new AbortController()
    const signal = controller.signal
    const result = await logSettingsApi.read(source, signal)
    const url = new URL(path, 'http://console.invalid')
    assert.equal(url.pathname, '/api/monitoring/log-settings')
    assert.deepEqual([...url.searchParams.keys()], ['source'])
    assert.equal(url.searchParams.get('source'), source)
    controller.abort()
    assert.equal(options.signal?.aborted, true)
    assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
    assert.equal(result.report.source, source)
    assert.equal(result.report.max_log_file_age_days.value, 0)
    assert.equal(result.traceId, 'a'.repeat(32))
  }
})

test('wrong-source, contradictory unavailable and malformed field evidence cannot become selected settings', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const variants = [
    { ...snapshot(), source: 'other-server' },
    { ...snapshot(), outcome: 'unavailable' },
    { ...snapshot(), log_level: { state: 'reported', value: 'invented' } },
    { ...snapshot(), max_log_file_age_days: { state: 'reported', value: false } },
    { ...snapshot(), max_log_file_age_days: { state: 'reported', value: -1 } },
    { ...snapshot(), max_log_file_age_days: { state: 'missing', value: 90 } },
    { ...snapshot(), max_error_reports_count: { state: 'reported', value: 0 } },
    { ...snapshot(), checked_at: 'unknown' },
  ]
  for (const value of variants) {
    t.mock.method(globalThis, 'fetch', async () => Response.json(value))
    await assert.rejects(
      logSettingsApi.read('Portal', new AbortController().signal),
      /valid logging settings/,
    )
  }
})

test('unavailable and incomplete native settings preserve unknown values without documentation defaults', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  for (const outcome of ['read', 'unavailable']) {
    t.mock.method(globalThis, 'fetch', async () =>
      Response.json({
        ...snapshot(),
        outcome,
        log_level: { state: 'missing', value: null },
        max_log_file_age_days: { state: 'invalid', value: null },
      }),
    )
    const result = await logSettingsApi.read('Portal', new AbortController().signal)
    assert.equal(result.report.outcome, outcome)
    assert.equal(result.report.log_level.value, null)
    assert.equal(result.report.max_log_file_age_days.value, null)
    assert.equal(result.report.max_error_reports_count.state, 'not_applicable')
  }
})

test('settings trace links require the actual valid Console header and genuine 401 invokes session recovery', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  const events: string[] = []
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  for (const header of [null, 'native-request-id', '../foreign', 'b'.repeat(33)]) {
    t.mock.method(globalThis, 'fetch', async () =>
      Response.json(
        { ...snapshot(), trace_id: 'c'.repeat(32) },
        { headers: header === null ? {} : { 'X-Console-Trace-ID': header } },
      ),
    )
    assert.equal((await logSettingsApi.read('Portal', new AbortController().signal)).traceId, null)
  }
  events.length = 0
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Session ended' }, { status: 401 }),
  )
  await assert.rejects(logSettingsApi.read('Portal', new AbortController().signal), /Session ended/)
  assert.deepEqual(events, ['console-session-expired'])
})

test('account purge aborts an actual pending settings read and removes this private query family', async (t) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  let begin: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    begin = resolve
  })
  let aborted = false
  t.mock.method(
    globalThis,
    'fetch',
    (_path: string, options: RequestInit) =>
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
  const key = ['log-settings', 'previous-context', 'server-one']
  const pending = client.fetchQuery({
    queryKey: key,
    queryFn: ({ signal }) => logSettingsApi.read('server-one', signal),
  })
  const refusal = assert.rejects(pending)
  await started
  await purgeSessionQueries(client)
  await refusal
  assert.equal(aborted, true)
  assert.equal(client.getQueryCache().find({ queryKey: key, exact: true }), undefined)
})

test('a failed native reread withholds the previous settings and trace until a fresh read succeeds', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  let phase = 'first'
  let started: () => void = () => {}
  const rereading = new Promise<void>((resolve) => {
    started = resolve
  })
  let release: (response: Response) => void = () => {}
  t.mock.method(globalThis, 'fetch', async () => {
    if (phase === 'refusal') {
      return new Promise<Response>((resolve) => {
        release = resolve
        started()
      })
    }
    return Response.json(
      {
        ...snapshot(),
        log_level: { state: 'reported', value: phase === 'fresh' ? 'OFF' : 'WARNING' },
      },
      { headers: { 'X-Console-Trace-ID': (phase === 'fresh' ? 'b' : 'a').repeat(32) } },
    )
  })
  const observer = new QueryObserver(client, {
    queryKey: ['log-settings', 'operator-context', 'Portal'],
    queryFn: ({ signal }) => logSettingsApi.read('Portal', signal),
    enabled: false,
    retry: false,
    gcTime: 0,
  })
  const unsubscribe = observer.subscribe(() => {})
  t.after(unsubscribe)
  await observer.refetch()
  assert.equal(
    observer.getCurrentResult().status,
    'success',
    String(observer.getCurrentResult().error),
  )
  assert.equal(
    currentLogSettings(observer.getCurrentResult(), true, 'Portal')?.traceId,
    'a'.repeat(32),
  )
  phase = 'refusal'
  const pending = observer.refetch()
  await rereading
  assert.equal(observer.getCurrentResult().isFetching, true)
  assert.equal(currentLogSettings(observer.getCurrentResult(), true, 'Portal'), undefined)
  release(
    Response.json({ detail: 'Current source identity could not be verified.' }, { status: 503 }),
  )
  await pending
  const failed = observer.getCurrentResult()
  assert.equal(failed.status, 'error')
  assert.equal(failed.data?.traceId, 'a'.repeat(32), 'The query library retains its old snapshot.')
  assert.equal(currentLogSettings(failed, true, 'Portal'), undefined)
  phase = 'fresh'
  await observer.refetch()
  const fresh = observer.getCurrentResult()
  assert.equal(currentLogSettings(fresh, true, 'Portal')?.report.log_level.value, 'OFF')
  assert.equal(currentLogSettings(fresh, true, 'Portal')?.traceId, 'b'.repeat(32))
  assert.equal(currentLogSettings(fresh, true, 'different-server'), undefined)
  assert.equal(currentLogSettings(fresh, false, 'Portal'), undefined)
})
