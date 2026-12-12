import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { hourStatisticDefinitions } from '../src/api/hour-statistics.ts'
import {
  projectResourceHour,
  resourceHourSelection,
  resourceTableApi,
} from '../src/api/resource-table.ts'
import { rankResourceRows } from '../src/features/monitoring/resource-table-rows.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'
import type { AuthStatus } from '../src/api/auth-types.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const now = Date.parse('2026-10-19T12:00:00Z')
const selected = {
  source: 'server-one',
  report_ref: `report-${'a'.repeat(16)}`,
  hour_start: '2026-10-18T09:00:00Z',
}
const sourceAt = '2026-10-19T10:00:00.000001Z'
const checkedAt = '2026-10-19T10:00:00.000002Z'
const privateValue = 'synthetic-private-path-and-credential'
function report() {
  const resource = `resource-${'b'.repeat(16)}`
  return {
    ...selected,
    hour_end: '2026-10-18T10:00:00Z',
    source_checked_at: sourceAt,
    checked_at: checkedAt,
    native_report_complete: true,
    visibility_changed: false,
    coverage: 'not_established',
    ranking_scope: 'returned_currently_visible_resources',
    continuity: 'unknown',
    rows: [
      {
        resource_ref: resource,
        average_visible: false,
        statistics: {
          ...selected,
          resource_ref: resource,
          hour_end: '2026-10-18T10:00:00Z',
          source_checked_at: sourceAt,
          checked_at: checkedAt,
          continuity: 'unknown',
          items: hourStatisticDefinitions.map((definition) => ({
            ...definition,
            state: 'complete',
            value: 0 as number | null,
            covered_seconds: 3600 as number | null,
            native_slices: 2 as number | null,
            missing_slices: 0 as number | null,
            excluded_slices: 0 as number | null,
            limitations: [] as string[],
            observed_at: sourceAt as string | null,
            raw: privateValue,
          })),
          raw: privateValue,
        },
        raw: privateValue,
      },
    ],
    raw: privateValue,
  }
}
function unknown(
  item: ReturnType<typeof report>['rows'][number]['statistics']['items'][number],
  state = 'not_currently_visible',
) {
  Object.assign(item, {
    state,
    value: null,
    covered_seconds: null,
    native_slices: null,
    missing_slices: null,
    excluded_slices: null,
    limitations: [],
    observed_at: null,
  })
}
function browser(t: TestContext) {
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
  t.mock.method(Date, 'now', () => now)
  return events
}

test('resource table retains genuine zero and partial evidence, strips private fields and preserves uncertainty', () => {
  const value = report()
  Object.assign(value.rows[0].statistics.items[3], {
    state: 'partial',
    value: 0.125,
    covered_seconds: 1800,
    native_slices: 1,
    limitations: ['uncovered_bucket_time'],
  })
  unknown(value.rows[0].statistics.items[4], 'not_retained')
  const result = projectResourceHour(value, selected, now)
  assert.equal(result.rows[0].statistics.items[0].value, 0)
  assert.equal(result.rows[0].statistics.items[3].value, 0.125)
  assert.equal(result.rows[0].statistics.items[4].value, null)
  assert.equal(result.coverage, 'not_established')
  assert.equal(result.continuity, 'unknown')
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private|raw/)
})

test('selection refuses calendar, UTC, alignment, retention, numeric and unknown field ambiguity', () => {
  for (const hour_start of [
    '2026-02-30T09:00:00Z',
    '2026-10-18T09:00:00',
    '2026-10-18T09:00:00+03:00',
    '2026-10-18T09:00:00.000001Z',
    '2026-10-18T09:01:00Z',
    '2026-10-19T12:00:00Z',
    '2026-07-18T09:00:00Z',
    0,
    null,
  ])
    assert.equal(resourceHourSelection({ ...selected, hour_start }, now), null)
  for (const patch of [
    { source: '../private' },
    { report_ref: 'private-report-name' },
    { machine: 'private' },
    { resource_ref: 'resource-private' },
  ])
    assert.equal(resourceHourSelection({ ...selected, ...patch }, now), null)
  assert.equal(resourceHourSelection(selected, Number.NaN), null)
  assert.ok(
    resourceHourSelection({ ...selected, hour_start: '2026-10-18T09:00:00.000000-00:00' }, now),
  )
})

test('header and every row bind source report hour microsecond read times and fixed scope', () => {
  for (const patch of [
    { source: 'other' },
    { report_ref: `report-${'c'.repeat(16)}` },
    { hour_start: '2026-10-18T09:00:00.000001Z' },
    { hour_end: '2026-10-18T10:00:00.000001Z' },
    { source_checked_at: '2026-10-18T09:59:59Z' },
    { checked_at: sourceAt },
    { coverage: 'complete' },
    { ranking_scope: 'all_services' },
    { continuity: 'verified' },
    { native_report_complete: 1 },
    { visibility_changed: 'false' },
  ])
    assert.throws(() => projectResourceHour({ ...report(), ...patch }, selected, now))
  for (const field of [
    'source',
    'report_ref',
    'resource_ref',
    'hour_start',
    'hour_end',
    'source_checked_at',
    'checked_at',
  ]) {
    const value = report()
    Object.assign(value.rows[0].statistics, {
      [field]:
        field.includes('at') || field.startsWith('hour_') ? '2026-10-19T10:00:00.000003Z' : 'other',
    })
    assert.throws(() => projectResourceHour(value, selected, now))
  }
})

test('rows require sorted unique resources, strict booleans and at most forty admitted visible cells', () => {
  const value = report()
  assert.throws(() =>
    projectResourceHour({ ...value, rows: [value.rows[0], value.rows[0]] }, selected, now),
  )
  assert.throws(() =>
    projectResourceHour(
      { ...value, rows: [{ ...value.rows[0], average_visible: 1 }] },
      selected,
      now,
    ),
  )
  const rows = Array.from({ length: 40 }, (_, index) => {
    const row = structuredClone(value.rows[0])
    row.resource_ref = `resource-${index.toString(16).padStart(16, '0')}`
    row.statistics.resource_ref = row.resource_ref
    row.statistics.items.slice(1).forEach((item) => unknown(item))
    return row
  })
  assert.equal(projectResourceHour({ ...value, rows }, selected, now).rows.length, 40)
  assert.throws(() => projectResourceHour({ ...value, rows: [...rows].reverse() }, selected, now))
  assert.throws(() =>
    projectResourceHour({ ...value, rows: [...rows, value.rows[0]] }, selected, now),
  )
  rows[0].statistics.items = structuredClone(value.rows[0].statistics.items)
  assert.throws(() => projectResourceHour({ ...value, rows }, selected, now))
  value.rows[0].statistics.items.forEach((item) => unknown(item))
  assert.throws(() => projectResourceHour(value, selected, now))
})

test('rank includes complete zero, uses deterministic ties and leaves partial high values and unknowns unranked', () => {
  const value = report()
  const rows = Array.from({ length: 6 }, (_, index) => {
    const row = structuredClone(value.rows[0])
    row.resource_ref = `resource-${index.toString(16).padStart(16, '0')}`
    row.statistics.resource_ref = row.resource_ref
    row.statistics.items[1].value = [0, 4, 4, 999, 0, 0][index]
    if (index === 3)
      Object.assign(row.statistics.items[1], {
        state: 'partial',
        covered_seconds: 1800,
        limitations: ['uncovered_bucket_time'],
      })
    if (index === 4) unknown(row.statistics.items[1], 'not_retained')
    if (index === 5) unknown(row.statistics.items[1], 'invalid_evidence')
    return row
  })
  const projected = projectResourceHour({ ...value, rows }, selected, now)
  const ranked = rankResourceRows([...projected.rows].reverse(), 'RequestsFailed')
  assert.deepEqual(
    ranked.map((item) => [item.row.resource_ref.slice(-1), item.rank, item.statistic.value]),
    [
      ['1', 1, 4],
      ['2', 2, 4],
      ['0', 3, 0],
      ['3', null, 999],
      ['4', null, null],
      ['5', null, null],
    ],
  )
  assert.equal(ranked.filter((item) => item.rank !== null).slice(0, 10).length, 3)
  assert.deepEqual(
    projected.rows.map((row) => row.resource_ref),
    rows.map((row) => row.resource_ref),
  )
  assert.throws(() => rankResourceRows(projected.rows, 'P95' as never))
})

test('one fixed cancellable GET projects the bounded table with no activity refresh, row expansion or native query', async (t) => {
  const events = browser(t)
  const controller = new AbortController()
  const signal = controller.signal
  const calls: string[] = []
  let sent: AbortSignal | null = null
  t.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    calls.push(path)
    sent = init.signal ?? null
    assert.ok(init.signal instanceof AbortSignal)
    assert.equal(init.method, 'GET')
    assert.equal(init.credentials, 'same-origin')
    assert.equal(init.cache, 'no-store')
    assert.equal(init.body, undefined)
    assert.equal(new Headers(init.headers).get('X-Console-Request'), '1')
    return Response.json(report())
  })
  const result = await resourceTableApi.read(selected, signal)
  rankResourceRows(result.rows, 'RequestsFailed')
  assert.deepEqual(calls, [
    `/api/monitoring/history/resource-hour?${new URLSearchParams(selected)}`,
  ])
  assert.deepEqual(events, [])
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private/)
  controller.abort()
  assert.equal(sent?.aborted, true)
})

test('invalid selections and already cancelled reads cannot send requests', async (t) => {
  browser(t)
  let requests = 0
  t.mock.method(globalThis, 'fetch', async () => {
    requests++
    return Response.json(report())
  })
  await assert.rejects(
    resourceTableApi.read({ ...selected, source: '../private' }, new AbortController().signal),
  )
  const aborted = new AbortController()
  aborted.abort()
  await assert.rejects(resourceTableApi.read(selected, aborted.signal))
  assert.equal(requests, 0)
})

test('malformed successful JSON cannot expose an upstream body through its parser error', async (t) => {
  const events = browser(t)
  t.mock.method(globalThis, 'fetch', async () => new Response(`{${privateValue}`, { status: 200 }))
  await assert.rejects(
    resourceTableApi.read(selected, new AbortController().signal),
    (error: unknown) => {
      assert.ok(error instanceof Error)
      assert.match(error.message, /resource hour table could not be verified/)
      assert.doesNotMatch(error.message, /synthetic-private|credential/)
      return true
    },
  )
  assert.deepEqual(events, [])
})

test('genuine expiry uses shared session recovery without private error text or read activity', async (t) => {
  const events = browser(t)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ code: 'SESSION_EXPIRED', message: privateValue }, { status: 401 }),
  )
  await assert.rejects(
    resourceTableApi.read(selected, new AbortController().signal),
    (error: unknown) => {
      assert.ok(error instanceof ConsoleReadError)
      assert.equal(error.status, 401)
      assert.doesNotMatch(error.message, /synthetic-private/)
      return true
    },
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('session purge cancels table acquisition; ignored late401 cannot expire replacement session', async (t) => {
  const events = browser(t)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  let signal: AbortSignal | undefined
  let finish: ((value: Response) => void) | undefined
  t.mock.method(
    globalThis,
    'fetch',
    async (_path: string, init: RequestInit) =>
      new Promise<Response>((resolve) => {
        signal = init.signal as AbortSignal
        finish = resolve
      }),
  )
  const oldKey = [
    'usage-history',
    'old',
    'resource-hour',
    selected.source,
    selected.report_ref,
    selected.hour_start,
  ]
  const newKey = [
    'usage-history',
    'new',
    'resource-hour',
    selected.source,
    selected.report_ref,
    selected.hour_start,
  ]
  const pending = client
    .fetchQuery({
      queryKey: oldKey,
      queryFn: ({ signal }) => resourceTableApi.read(selected, signal),
    })
    .catch((error: unknown) => error)
  client.setQueryData(newKey, 'replacement-private-data')
  await purgeSessionQueries(client, { state: 'authenticated', context_id: 'new' } as AuthStatus)
  assert.equal(signal?.aborted, true)
  finish!(Response.json({ message: privateValue }, { status: 401 }))
  await pending
  assert.equal(client.getQueryData(oldKey), undefined)
  assert.equal(client.getQueryData(newKey), 'replacement-private-data')
  assert.deepEqual(events, [])
})
