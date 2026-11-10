import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import {
  baselineBoundary,
  baselineBoundaryField,
  comparisonBoundaryMatches,
} from '../src/api/baseline-boundary.ts'
import { usageComparisonApi } from '../src/api/usage-comparison.ts'
import { usageLogContextApi } from '../src/api/usage-log-context.ts'
import {
  hourEvidenceSelection,
  hourInvestigationApi,
  type HourEvidenceSelection,
} from '../src/api/hour-investigation.ts'
import { buildHourEvidenceRows } from '../src/features/monitoring/hour-evidence-rows.ts'

const HOUR = '2026-10-15T09:00:00.000Z'
const END = '2026-10-15T10:00:00.000Z'
const NOW = '2026-10-16T12:00:00.000Z'
const BOUNDARY = '2026-10-08T06:00:00.000001Z'
const SOURCE = 'server-one'
const REPORT = `report-${'a'.repeat(16)}`
const RESOURCE = `resource-${'b'.repeat(16)}`
const NATIVE = '/api/monitoring/history/log-context'
const METRIC = '/api/monitoring/metric-history'

function browser(t: TestContext) {
  t.mock.method(Date, 'now', () => Date.parse(NOW))
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
}

function comparison(boundary: string | null = BOUNDARY) {
  return {
    source: SOURCE,
    report_ref: REPORT,
    resource_ref: RESOURCE,
    hour_start: HOUR,
    hour_end: END,
    source_checked_at: NOW,
    metric: 'RequestAvgResponseTime',
    unit: 'seconds',
    resolution: 'hourly',
    continuity: 'unknown',
    baseline_since: boundary,
    boundary_basis: boundary === null ? 'not_supplied' : 'operator_declared',
    selected: {
      start_at: HOUR,
      end_at: END,
      value_seconds: 0.25,
      eligible: true,
      observed_at: NOW,
    },
  }
}

function native(boundary: string | null = BOUNDARY) {
  return {
    checked_at: NOW,
    source_association: 'unknown',
    comparison: comparison(boundary),
    logs: {
      checked_at: NOW,
      from_time: HOUR,
      to_time: END,
      result: {
        target: SOURCE,
        complete: true,
        scanned: 1,
        logs: [
          {
            target: SOURCE,
            time: '2026-10-15T09:30:00Z',
            level: 'WARNING',
            code: 0,
            elapsed_value: 0,
            elapsed_unit: 'ms',
          },
        ],
      },
    },
  }
}

function audit() {
  return {
    hour_start: HOUR,
    hour_end: END,
    checked_at: NOW,
    target_association: 'not_established',
    coverage: 'not_established',
    truncated: false,
    interpretation: [],
    events: [
      {
        id: 'c'.repeat(32),
        action_id: 'd'.repeat(32),
        source: 'Portal',
        stage: 'unknown',
        recorded_at: HOUR,
      },
    ],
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
    interpretation: [],
    snapshots: [],
  }
}

function selection(boundary: string | null = BOUNDARY): HourEvidenceSelection {
  return {
    source: SOURCE,
    report_ref: REPORT,
    resource_ref: RESOURCE,
    hour_start: HOUR,
    metric: { kind: 'host', source: 'host-one' },
    baseline_since: boundary,
  }
}

test('operator boundaries normalize aware offsets exactly and preserve whole-hour-start inclusion at microsecond precision', () => {
  assert.equal(baselineBoundary(undefined, HOUR), null)
  assert.equal(baselineBoundary(null, HOUR), null)
  assert.equal(baselineBoundary('2026-10-08T09:00:00.000001+03:00', HOUR), BOUNDARY)
  assert.equal(baselineBoundary('2026-10-08T05:00:00.000001-01:00', HOUR), BOUNDARY)
  assert.equal(baselineBoundary('2026-10-08T06:00:00.1Z', HOUR), '2026-10-08T06:00:00.100000Z')
  assert.equal(baselineBoundary('2026-10-15T09:00:00+00:00', HOUR), '2026-10-15T09:00:00Z')
  assert.equal(baselineBoundary('2026-10-15T09:00:00.000001Z', HOUR), undefined)
  assert.equal(baselineBoundaryField('', HOUR), null)
  assert.equal(baselineBoundaryField('2026-10-08T06:30', HOUR), '2026-10-08T06:30:00Z')
  assert.equal(baselineBoundaryField('2026-10-08T06:30:12', HOUR), '2026-10-08T06:30:12Z')
  assert.equal(
    baselineBoundaryField('2026-10-08T06:30:12.000001', HOUR),
    '2026-10-08T06:30:12.000001Z',
  )
})

test('invalid calendar values, naive API cutoffs, numeric timestamps and unsupported offsets/precision never become boundaries', () => {
  for (const value of [
    '',
    '2026-02-30T09:00:00Z',
    '2026-10-08T24:00:00Z',
    '2026-10-08T09:00:60Z',
    '2026-10-08T09:00:00',
    '2026-10-08T09:00:00+24:00',
    '2026-10-08T09:00:00+03:60',
    '2026-10-08T09:00:00.0000001Z',
    '0000-01-01T00:00:00Z',
    '0001-01-01T00:00:00+01:00',
    '1791446400',
    1791446400,
    true,
    {},
  ])
    assert.equal(baselineBoundary(value, HOUR), undefined)
  assert.equal(baselineBoundary('2024-02-29T09:00:00Z', HOUR), '2024-02-29T09:00:00Z')
  assert.equal(baselineBoundaryField('2026-10-08T06:00+03:00', HOUR), undefined)
})

test('comparison and log-context encode one normalized optional cutoff and require its exact echoed basis', async (t) => {
  browser(t)
  const calls: URL[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    const url = new URL(path, 'http://console.invalid')
    calls.push(url)
    const boundary = url.searchParams.get('baseline_since')
    return Response.json(url.pathname === NATIVE ? native(boundary) : comparison(boundary))
  })
  const signal = new AbortController().signal
  const supplied = '2026-10-08T09:00:00.000001+03:00'
  const result = await usageComparisonApi.read(SOURCE, REPORT, RESOURCE, HOUR, signal, supplied)
  const context = await usageLogContextApi.read(SOURCE, REPORT, RESOURCE, HOUR, signal, supplied)
  assert.equal(result.baseline_since, BOUNDARY)
  assert.equal(context.report.comparison.baseline_since, BOUNDARY)
  assert.equal(context.report.comparison.boundary_basis, 'operator_declared')
  assert.equal(context.report.comparison.selected.value_seconds, 0.25)
  for (const url of calls) {
    assert.equal(url.searchParams.get('baseline_since'), BOUNDARY)
    assert.deepEqual(
      [...url.searchParams.keys()],
      ['source', 'report_ref', 'resource_ref', 'hour_start', 'baseline_since'],
    )
  }
  calls.length = 0
  await usageComparisonApi.read(SOURCE, REPORT, RESOURCE, HOUR, signal)
  await usageLogContextApi.read(SOURCE, REPORT, RESOURCE, HOUR, signal)
  assert.ok(calls.every((url) => !url.searchParams.has('baseline_since')))
})

test('invalid cutoffs cause no comparison, context or collector request', async (t) => {
  browser(t)
  const request = t.mock.method(globalThis, 'fetch', async () => Response.json({}))
  for (const boundary of ['2026-10-15T09:00:00.000001Z', '2026-02-30T09:00:00Z', 'naive']) {
    await assert.rejects(
      usageComparisonApi.read(
        SOURCE,
        REPORT,
        RESOURCE,
        HOUR,
        new AbortController().signal,
        boundary,
      ),
      /valid UTC change boundary/,
    )
    await assert.rejects(
      usageLogContextApi.read(
        SOURCE,
        REPORT,
        RESOURCE,
        HOUR,
        new AbortController().signal,
        boundary,
      ),
      /valid UTC change boundary/,
    )
    assert.equal(hourEvidenceSelection(selection(boundary)), null)
    await assert.rejects(
      hourInvestigationApi.read(selection(boundary), new AbortController().signal),
      /completed UTC hour/,
    )
  }
  assert.equal(request.mock.callCount(), 0)
})

test('a cutoff mismatch of one microsecond or a false provenance claim is refused by both native consumers', async (t) => {
  browser(t)
  for (const patch of [
    { baseline_since: '2026-10-08T06:00:00.000002Z' },
    { baseline_since: null, boundary_basis: 'not_supplied' },
    { boundary_basis: 'native_verified' },
  ]) {
    t.mock.method(globalThis, 'fetch', async (path: string) => {
      const url = new URL(path, 'http://console.invalid')
      const body = { ...comparison(), ...patch }
      return Response.json(url.pathname === NATIVE ? { ...native(), comparison: body } : body)
    })
    await assert.rejects(
      usageComparisonApi.read(
        SOURCE,
        REPORT,
        RESOURCE,
        HOUR,
        new AbortController().signal,
        BOUNDARY,
      ),
      /selected comparison change boundary/,
    )
    await assert.rejects(
      usageLogContextApi.read(
        SOURCE,
        REPORT,
        RESOURCE,
        HOUR,
        new AbortController().signal,
        BOUNDARY,
      ),
      /selected Server and UTC hour/,
    )
  }
  assert.equal(
    comparisonBoundaryMatches(comparison('2026-10-08T09:00:00.000001+03:00'), BOUNDARY, HOUR),
    true,
  )
  assert.equal(comparisonBoundaryMatches({}, null, HOUR), true)
})

test('collector freezes the chosen boundary and changes only the native comparison request while retaining evidence windows', async (t) => {
  browser(t)
  const input = selection()
  const calls: URL[] = []
  const waits: (() => void)[] = []
  t.mock.method(
    globalThis,
    'fetch',
    (path: string) =>
      new Promise<Response>((resolve) => {
        const url = new URL(path, 'http://console.invalid')
        calls.push(url)
        waits.push(() =>
          resolve(
            Response.json(
              url.pathname === NATIVE
                ? native(url.searchParams.get('baseline_since'))
                : url.pathname === METRIC
                  ? metric()
                  : audit(),
            ),
          ),
        )
      }),
  )
  const pending = hourInvestigationApi.read(input, new AbortController().signal)
  input.baseline_since = '2026-10-09T00:00:00Z'
  assert.equal(calls.length, 3)
  for (const url of calls) {
    assert.equal(url.searchParams.get('hour_start'), HOUR)
    assert.equal(url.searchParams.get('baseline_since'), url.pathname === NATIVE ? BOUNDARY : null)
  }
  waits.forEach((finish) => finish())
  const result = await pending
  assert.equal(result.selection.baseline_since, BOUNDARY)
  const rows = buildHourEvidenceRows(result)
  assert.equal(rows.baseline_since, BOUNDARY)
  assert.equal(rows.boundary_basis, 'operator_declared')
  assert.equal(rows.interval?.value_seconds, 0.25)
})

test('projection drops the native interval, points, trace and metadata atomically on a microsecond cutoff mismatch', async (t) => {
  browser(t)
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    const endpoint = new URL(path, 'http://console.invalid').pathname
    return Response.json(
      endpoint === NATIVE ? native() : endpoint === METRIC ? metric() : audit(),
      { headers: { 'X-Console-Trace-ID': 'e'.repeat(32) } },
    )
  })
  const result = await hourInvestigationApi.read(selection(), new AbortController().signal)
  assert.equal(result.native.state, 'available')
  if (result.native.state !== 'available') assert.fail('Native fixture must be available')
  result.native.data.report.comparison.baseline_since = '2026-10-08T06:00:00.000002Z'
  const rows = buildHourEvidenceRows(result)
  assert.equal(rows.interval, null)
  assert.equal(rows.native_trace_id, null)
  assert.equal(rows.native_logs_scanned, null)
  assert.equal(rows.native_logs_partial, null)
  assert.equal(rows.read_times.native, null)
  assert.ok(!rows.points.some((point) => point.lane === 'server_log'))
  assert.ok(rows.points.some((point) => point.lane === 'console_audit'))
  assert.ok(rows.gaps.some((gap) => gap.section === 'native'))
})

test('separate normalized boundaries preserve independent cached selections without restoring a previous baseline', async (t) => {
  browser(t)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  let finishPrevious: (response: Response) => void = () => {}
  let began: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    began = resolve
  })
  let previousSignal: AbortSignal | undefined
  t.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    const url = new URL(path, 'http://console.invalid')
    if (url.pathname === NATIVE && url.searchParams.get('baseline_since') === BOUNDARY) {
      previousSignal = init.signal as AbortSignal
      began()
      return new Promise<Response>((resolve) => {
        finishPrevious = resolve
      })
    }
    return Response.json(
      url.pathname === NATIVE
        ? native(url.searchParams.get('baseline_since'))
        : url.pathname === METRIC
          ? metric()
          : audit(),
    )
  })
  const earlier = hourEvidenceSelection(selection())!
  const later = hourEvidenceSelection(selection('2026-10-09T00:00:00Z'))!
  const key = (selected: HourEvidenceSelection) => [
    'hour-investigation',
    'account-one',
    selected.source,
    selected.report_ref,
    selected.resource_ref,
    selected.hour_start,
    selected.metric?.kind,
    selected.metric?.source,
    selected.baseline_since,
  ]
  const previous = client.fetchQuery({
    queryKey: key(earlier),
    queryFn: ({ signal }) => hourInvestigationApi.read(earlier, signal),
  })
  const cancelled = assert.rejects(previous)
  await started
  const current = await client.fetchQuery({
    queryKey: key(later),
    queryFn: ({ signal }) => hourInvestigationApi.read(later, signal),
  })
  await client.cancelQueries({ queryKey: key(earlier), exact: true })
  assert.equal(previousSignal?.aborted, true)
  finishPrevious(Response.json(native()))
  await cancelled
  await Promise.resolve()
  assert.equal(current.selection.baseline_since, '2026-10-09T00:00:00Z')
  assert.equal(client.getQueryCache().getAll().length, 2)
  assert.equal(
    client.getQueryData<typeof current>(key(later))?.selection.baseline_since,
    '2026-10-09T00:00:00Z',
  )
  assert.equal(buildHourEvidenceRows(current).baseline_since, '2026-10-09T00:00:00Z')
})
