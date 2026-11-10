import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import {
  hourEvidenceSelection,
  hourInvestigationApi,
  type HourEvidenceSelection,
} from '../src/api/hour-investigation.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { buildHourEvidenceRows } from '../src/features/monitoring/hour-evidence-rows.ts'

const NOW = '2026-10-16T12:00:00.000Z'
const HOUR = '2026-10-15T09:00:00.000Z'
const END = '2026-10-15T10:00:00.000Z'
const NATIVE = '/api/monitoring/history/log-context'
const METRIC = '/api/monitoring/metric-history'
const AUDIT = '/api/monitoring/history/logging-changes'
const PRIVATE = 'private-password-path-message'

function selection(): HourEvidenceSelection {
  return {
    source: 'server-one',
    report_ref: 'report-' + 'a'.repeat(16),
    resource_ref: 'resource-' + 'b'.repeat(16),
    hour_start: HOUR,
    metric: { kind: 'host', source: 'host-one' },
  }
}

function native(hour = HOUR) {
  const end = new Date(Date.parse(hour) + 3_600_000).toISOString()
  const selected = selection()
  return {
    checked_at: NOW,
    source_association: 'unknown',
    comparison: {
      source: selected.source,
      report_ref: selected.report_ref,
      resource_ref: selected.resource_ref,
      metric: 'RequestAvgResponseTime',
      unit: 'seconds',
      resolution: 'hourly',
      continuity: 'unknown',
      hour_start: hour,
      hour_end: end,
      source_checked_at: NOW,
      selected: {
        start_at: hour,
        end_at: end,
        observed_at: NOW,
        value_seconds: 0.25,
        eligible: true,
      },
    },
    logs: {
      checked_at: NOW,
      from_time: hour,
      to_time: end,
      scope: PRIVATE,
      result: {
        target: selected.source,
        complete: false,
        scanned: 1,
        logs: [
          {
            target: selected.source,
            time: hour.replace('00.000Z', '00.000002Z'),
            level: 'WARNING',
            code: 123,
            elapsed_value: 0,
            elapsed_unit: 'ms',
            message: PRIVATE,
            machine: PRIVATE,
          },
        ],
        limitations: [PRIVATE],
      },
    },
  }
}

function metric() {
  return {
    kind: 'host',
    source: 'host-one',
    hour_start: HOUR,
    hour_end: END,
    checked_at: NOW,
    selection_axis: 'collected_at',
    coverage: 'not_established',
    interpretation: [PRIVATE],
    snapshots: [
      {
        id: 'c'.repeat(32),
        collected_at: '2026-10-15T09:00:00.000001Z',
        checked_at: '2026-10-15T08:59:55Z',
        sampled_at: '2026-10-15T08:59:54Z',
        availability: 'partial',
        source_complete: false,
        database_engine: null,
        database_scope: null,
        stats_reset_at: null,
        database_metrics: [],
        windows: null,
        raw_path: PRIVATE,
      },
    ],
  }
}

function audit(hour = HOUR) {
  return {
    hour_start: hour,
    hour_end: new Date(Date.parse(hour) + 3_600_000).toISOString(),
    checked_at: NOW,
    target_association: 'not_established',
    coverage: 'not_established',
    truncated: false,
    interpretation: [PRIVATE],
    events: [
      {
        id: 'd'.repeat(32),
        action_id: 'e'.repeat(32),
        source: 'other-recorded-alias',
        stage: 'unknown',
        recorded_at: hour.replace('00.000Z', '00.000002+00:00'),
        executor: PRIVATE,
      },
    ],
  }
}

function browser(t: TestContext) {
  t.mock.method(Date, 'now', () => Date.parse(NOW))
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

function response(path: string, hour = HOUR) {
  return Response.json(path === NATIVE ? native(hour) : path === METRIC ? metric() : audit(hour), {
    headers: { 'X-Console-Trace-ID': 'f'.repeat(32) },
  })
}

test('one manual collection runs only existing context, optional capture and audit reads in parallel with one child signal', async (t) => {
  browser(t)
  const requests: { url: URL; init: RequestInit; finish: (response: Response) => void }[] = []
  let started: () => void = () => {}
  const allStarted = new Promise<void>((resolve) => {
    started = resolve
  })
  t.mock.method(
    globalThis,
    'fetch',
    (path: string, init: RequestInit) =>
      new Promise<Response>((resolve) => {
        requests.push({ url: new URL(path, 'http://console.invalid'), init, finish: resolve })
        if (requests.length === 3) started()
      }),
  )
  const caller = new AbortController()
  const remove = t.mock.method(caller.signal, 'removeEventListener')
  const pending = hourInvestigationApi.read(selection(), caller.signal)
  await allStarted
  assert.deepEqual(
    requests.map((request) => request.url.pathname).sort(),
    [AUDIT, NATIVE, METRIC].sort(),
  )
  const signals = new Set(requests.map((request) => request.init.signal))
  assert.equal(signals.size, 1)
  assert.notEqual(requests[0].init.signal, caller.signal)
  for (const request of requests) {
    assert.equal(request.init.method, undefined)
    assert.equal(request.init.body, undefined)
    assert.equal(new Headers(request.init.headers).get('X-Console-Request'), '1')
    assert.equal(request.url.searchParams.get('hour_start'), HOUR)
    request.finish(response(request.url.pathname))
  }
  const result = await pending
  assert.equal(result.native.state, 'available')
  assert.equal(result.metric.state, 'available')
  assert.equal(result.audit.state, 'available')
  assert.equal(result.checked_at, NOW)
  assert.equal(remove.mock.callCount(), 1)
})

test('selection is bounded and normalized before fetching; malformed destinations and periods cause no request', async (t) => {
  browser(t)
  const fetcher = t.mock.method(globalThis, 'fetch', async () => response(NATIVE))
  assert.equal(
    hourEvidenceSelection({ ...selection(), hour_start: '2026-10-15T09:00:00+00:00' })?.hour_start,
    HOUR,
  )
  for (const patch of [
    { source: 'https://private.invalid' },
    { report_ref: PRIVATE },
    { resource_ref: 'services/private.MapServer' },
    { hour_start: '2026-10-16T12:00:00Z' },
    { hour_start: '2026-10-15T09:30:00Z' },
    { hour_start: '2026-02-30T09:00:00Z' },
    { hour_start: '2026-07-01T09:00:00Z' },
    { metric: { kind: 'host', source: '../private' } },
    { metric: undefined },
  ]) {
    const invalid = { ...selection(), ...patch } as HourEvidenceSelection
    assert.equal(hourEvidenceSelection(invalid), null)
    await assert.rejects(
      hourInvestigationApi.read(invalid, new AbortController().signal),
      /completed UTC hour/,
    )
  }
  assert.equal(fetcher.mock.callCount(), 0)
})

test('no metric selection and hours outside capture retention make no metric request while other lanes remain readable', async (t) => {
  browser(t)
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    const url = new URL(path, 'http://console.invalid')
    paths.push(url.pathname)
    return response(url.pathname, url.searchParams.get('hour_start')!)
  })
  const unselected = await hourInvestigationApi.read(
    { ...selection(), metric: null },
    new AbortController().signal,
  )
  assert.equal(unselected.metric.state, 'not_selected')
  const old = await hourInvestigationApi.read(
    { ...selection(), hour_start: '2026-09-01T09:00:00Z' },
    new AbortController().signal,
  )
  assert.equal(old.metric.state, 'outside_retention')
  assert.equal(old.native.state, 'available')
  assert.equal(old.audit.state, 'available')
  assert.deepEqual(paths.sort(), [NATIVE, NATIVE, AUDIT, AUDIT].sort())
})

test('ordinary section failure returns a fixed gap and never echoes an upstream body or exception', async (t) => {
  browser(t)
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    const url = new URL(path, 'http://console.invalid')
    return url.pathname === METRIC
      ? Response.json({ detail: PRIVATE }, { status: 503 })
      : response(url.pathname)
  })
  const result = await hourInvestigationApi.read(selection(), new AbortController().signal)
  assert.equal(result.metric.state, 'unavailable')
  const rows = buildHourEvidenceRows(result)
  assert.equal(rows.interval?.value_seconds, 0.25)
  assert.ok(rows.points.some((row) => row.lane === 'console_audit'))
  assert.doesNotMatch(JSON.stringify(rows), new RegExp(PRIVATE))
})

test('HTTP401 in any section cancels siblings and withholds the whole collection with fixed recovery text', async (t) => {
  const events = browser(t)
  for (const ending of [NATIVE, METRIC, AUDIT]) {
    const signals: AbortSignal[] = []
    t.mock.method(globalThis, 'fetch', (path: string, init: RequestInit) => {
      const url = new URL(path, 'http://console.invalid')
      const signal = init.signal as AbortSignal
      signals.push(signal)
      if (url.pathname === ending)
        return Promise.resolve(Response.json({ detail: PRIVATE }, { status: 401 }))
      return new Promise<Response>((_resolve, reject) =>
        signal.addEventListener(
          'abort',
          () => reject(new DOMException('Cancelled', 'AbortError')),
          { once: true },
        ),
      )
    })
    await assert.rejects(
      hourInvestigationApi.read(selection(), new AbortController().signal),
      (error: unknown) => {
        assert.ok(error instanceof ConsoleReadError)
        assert.equal(error.status, 401)
        assert.match(error.message, /session ended/i)
        assert.doesNotMatch(error.message, new RegExp(PRIVATE))
        return true
      },
    )
    assert.equal(signals.length, 3)
    assert.ok(signals.every((signal) => signal.aborted))
  }
  assert.deepEqual(events, Array(3).fill('console-session-expired'))
})

test('caller cancellation withholds late completions even when all transports ignore abort', async (t) => {
  browser(t)
  const waits: { path: string; signal: AbortSignal; finish: (value: Response) => void }[] = []
  t.mock.method(
    globalThis,
    'fetch',
    (path: string, init: RequestInit) =>
      new Promise<Response>((resolve) => {
        waits.push({
          path: new URL(path, 'http://console.invalid').pathname,
          signal: init.signal as AbortSignal,
          finish: resolve,
        })
      }),
  )
  const caller = new AbortController()
  const pending = hourInvestigationApi.read(selection(), caller.signal)
  assert.equal(waits.length, 3)
  caller.abort()
  for (const wait of waits) {
    assert.equal(wait.signal.aborted, true)
    wait.finish(response(wait.path))
  }
  await assert.rejects(pending, { name: 'AbortError' })
  const before = t.mock.method(globalThis, 'fetch', async () => response(NATIVE))
  await assert.rejects(hourInvestigationApi.read(selection(), caller.signal), {
    name: 'AbortError',
  })
  assert.equal(before.mock.callCount(), 0)
})

test('a cancelled account collection cannot expire the new session through late metric or audit HTTP401', async (t) => {
  const events = browser(t)
  for (const ending of [METRIC, AUDIT]) {
    const waits: { path: string; signal: AbortSignal; finish: (value: Response) => void }[] = []
    t.mock.method(
      globalThis,
      'fetch',
      (path: string, init: RequestInit) =>
        new Promise<Response>((resolve) => {
          waits.push({
            path: new URL(path, 'http://console.invalid').pathname,
            signal: init.signal as AbortSignal,
            finish: resolve,
          })
        }),
    )
    const previousAccount = new AbortController()
    const pending = hourInvestigationApi.read(selection(), previousAccount.signal)
    assert.equal(waits.length, 3)
    // Account replacement cancels its predecessor; these transports deliberately ignore abort.
    previousAccount.abort()
    for (const wait of waits) {
      assert.equal(wait.signal.aborted, true)
      wait.finish(
        wait.path === ending
          ? Response.json({ detail: PRIVATE }, { status: 401 })
          : response(wait.path),
      )
    }
    await assert.rejects(pending, { name: 'AbortError' })
    assert.deepEqual(events, [])
  }
})

test('metric hour boundaries shifted by one microsecond withhold the entire metric lane', async (t) => {
  browser(t)
  const variants: ['hour_start' | 'hour_end', string][] = [
    ['hour_start', '2026-10-15T09:00:00.000001Z'],
    ['hour_start', '2026-10-15T08:59:59.999999Z'],
    ['hour_end', '2026-10-15T10:00:00.000001Z'],
    ['hour_end', '2026-10-15T09:59:59.999999Z'],
  ]
  for (const [field, time] of variants) {
    const body = metric()
    body[field] = time
    t.mock.method(globalThis, 'fetch', async (path: string) => {
      const endpoint = new URL(path, 'http://console.invalid').pathname
      return endpoint === METRIC ? Response.json(body) : response(endpoint)
    })
    const result = await hourInvestigationApi.read(selection(), new AbortController().signal)
    const rows = buildHourEvidenceRows(result)
    assert.equal(rows.interval?.value_seconds, 0.25)
    assert.deepEqual(
      rows.points.map((point) => point.lane),
      ['server_log', 'console_audit'],
    )
    assert.equal(rows.read_times.metric, null)
    assert.ok(rows.gaps.some((gap) => gap.section === 'metric'))
    assert.doesNotMatch(JSON.stringify(rows), new RegExp(PRIVATE))
  }
})

test('narrow rows preserve interval evidence, microsecond ordering, independent time axes, audit scope and partial gaps', async (t) => {
  browser(t)
  t.mock.method(globalThis, 'fetch', async (path: string) =>
    response(new URL(path, 'http://console.invalid').pathname),
  )
  const rows = buildHourEvidenceRows(
    await hourInvestigationApi.read(selection(), new AbortController().signal),
  )
  assert.deepEqual(rows.interval, {
    start_at: HOUR,
    end_at: END,
    value_seconds: 0.25,
    eligible: true,
    retained_at: NOW,
  })
  assert.deepEqual(
    rows.points.map((point) => point.lane),
    ['metric_capture', 'server_log', 'console_audit'],
  )
  assert.equal(rows.points[0].at, '2026-10-15T09:00:00.000001Z')
  const capture = rows.points[0]
  assert.ok(capture.lane === 'metric_capture')
  assert.equal(capture.sampled_at, '2026-10-15T08:59:54Z')
  assert.equal(capture.sample_outside_hour, true)
  assert.equal(capture.axis, 'console_capture_time')
  assert.equal(capture.source_complete, false)
  const server = rows.points[1]
  assert.ok(server.lane === 'server_log')
  assert.equal(server.elapsed_ms, 0)
  const event = rows.points[2]
  assert.ok(event.lane === 'console_audit')
  assert.equal(event.stage, 'unknown')
  assert.equal(event.source, 'other-recorded-alias')
  assert.equal(event.axis, 'console_recorded_time')
  assert.match(event.action_path, /^\/logs\?loggingAction=/)
  assert.equal(rows.native_logs_partial, true)
  assert.equal(rows.native_logs_scanned, 1)
  assert.ok(rows.gaps.some((gap) => gap.section === 'native'))
  assert.doesNotMatch(
    JSON.stringify(rows),
    /private-password|raw_path|executor|machine|limitations/,
  )
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    const url = new URL(path, 'http://console.invalid')
    if (url.pathname !== NATIVE) return response(url.pathname)
    const body = native()
    body.logs.result.scanned = 600
    body.logs.result.logs[0].code = 999_999
    return Response.json(body)
  })
  const bounded = buildHourEvidenceRows(
    await hourInvestigationApi.read(selection(), new AbortController().signal),
  )
  assert.equal(bounded.native_logs_scanned, 600)
  assert.equal(bounded.points.find((point) => point.lane === 'server_log')?.code, 999_999)
})

test('invalid rendered native fields withhold that entire lane without discarding valid independent lanes', async (t) => {
  browser(t)
  let body = native()
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    const url = new URL(path, 'http://console.invalid')
    return url.pathname === NATIVE ? Response.json(body) : response(url.pathname)
  })
  const variants = [
    (value: ReturnType<typeof native>) => {
      value.logs.result.logs[0].code = 1_000_000
    },
    (value: ReturnType<typeof native>) => {
      value.logs.result.logs[0].elapsed_value = -1
    },
    (value: ReturnType<typeof native>) => {
      value.logs.result.logs[0].elapsed_unit = 'seconds'
    },
    (value: ReturnType<typeof native>) => {
      value.logs.result.logs[0].time = '2026-10-15T09:59:59.9999999Z'
    },
    (value: ReturnType<typeof native>) => {
      value.logs.result.scanned = 601
    },
    (value: ReturnType<typeof native>) => {
      value.comparison.selected.value_seconds = -1
    },
    (value: ReturnType<typeof native>) => {
      value.comparison.selected.end_at = '2026-10-15T10:00:00.000001Z'
    },
  ]
  for (const change of variants) {
    body = native()
    change(body)
    const rows = buildHourEvidenceRows(
      await hourInvestigationApi.read(selection(), new AbortController().signal),
    )
    assert.equal(rows.interval, null)
    assert.equal(rows.native_trace_id, null)
    assert.equal(
      rows.points.some((point) => point.lane === 'server_log'),
      false,
    )
    assert.equal(rows.points.length, 2)
    assert.ok(rows.gaps.some((gap) => gap.section === 'native'))
  }
})
