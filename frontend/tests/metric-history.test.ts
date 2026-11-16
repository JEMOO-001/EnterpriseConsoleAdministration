import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import {
  metricHistoryApi,
  type MetricCaptureHistory,
  type MetricCaptureSnapshot,
  type MetricKind,
} from '../src/api/metric-history.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'
import { databaseValue } from '../src/features/monitoring/database-value.ts'
import { metricCaptureHour } from '../src/features/monitoring/metric-capture-hour.ts'

const HOUR = '2026-10-15T09:00:00.000Z'
const END = '2026-10-15T10:00:00.000Z'
const SOURCE = 'host_one'
const INVALID = /retained captures could not be verified/i

function snapshot(id = 'a'.repeat(32), collectedAt = HOUR): MetricCaptureSnapshot {
  return {
    id,
    collected_at: collectedAt,
    checked_at: '2026-10-15T08:59:55Z',
    sampled_at: '2026-10-15T08:59:54Z',
    availability: 'partial',
    source_complete: false,
    database_engine: null,
    database_scope: null,
    stats_reset_at: null,
    database_metrics: [],
    windows: null,
  }
}

function history(kind: MetricKind = 'host'): MetricCaptureHistory {
  return {
    kind,
    source: SOURCE,
    hour_start: HOUR,
    hour_end: END,
    checked_at: '2026-10-15T10:05:00Z',
    selection_axis: 'collected_at',
    coverage: 'not_established',
    snapshots: [snapshot()],
    interpretation: [
      'The hour selects Console capture time, not native observation time.',
      'Retained captures do not establish complete period coverage.',
      'Independent observations do not establish a cause.',
    ],
  }
}

function browserEvents(t: TestContext) {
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
  return events
}

const read = (kind: MetricKind = 'host', signal = new AbortController().signal) =>
  metricHistoryApi.read(kind, SOURCE, HOUR, signal)

test('retained metric reads use only the fixed kind, source and UTC capture hour with cancellation', async (t) => {
  const events = browserEvents(t)
  let requestPath = ''
  let options: RequestInit = {}
  const result = history()
  result.source = 'host+one & second'
  t.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    requestPath = path
    options = init
    return Response.json(result)
  })
  const controller = new AbortController()
  const signal = controller.signal
  const received = await metricHistoryApi.read('host', result.source, HOUR, signal)
  const url = new URL(requestPath, 'http://console.invalid')
  assert.equal(url.pathname, '/api/monitoring/metric-history')
  assert.deepEqual([...url.searchParams.keys()], ['kind', 'source', 'hour_start'])
  assert.equal(url.searchParams.get('kind'), 'host')
  assert.equal(url.searchParams.get('source'), result.source)
  assert.equal(url.searchParams.get('hour_start'), HOUR)
  controller.abort()
  assert.equal(options.signal?.aborted, true)
  assert.equal(options.method, undefined)
  assert.equal(new Headers(options.headers).get('Accept'), 'application/json')
  assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
  assert.equal(received.snapshots[0].sampled_at, '2026-10-15T08:59:54Z')
  assert.deepEqual(events, ['console-content-read'])
})

test('retained metric responses must match the requested source, kind and exact UTC hour', async (t) => {
  browserEvents(t)
  let body: unknown = history()
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  for (const patch of [
    { source: 'another-host' },
    { kind: 'database' },
    { hour_start: '2026-10-15T08:00:00Z' },
    { hour_end: '2026-10-15T10:00:01Z' },
    { selection_axis: 'sampled_at' },
    { coverage: 'complete' },
  ]) {
    body = { ...history(), ...patch }
    await assert.rejects(read(), INVALID)
  }
  body = { ...history(), hour_start: '2026-10-15T09:00:00+00:00', hour_end: END }
  assert.equal((await read()).snapshots.length, 1)
})

test('capture selection is half-open, ordered and bounded while native observation times stay independent', async (t) => {
  browserEvents(t)
  let body = history()
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  body.snapshots = [
    snapshot('a'.repeat(32), HOUR),
    snapshot('b'.repeat(32), HOUR),
    snapshot('c'.repeat(32), '2026-10-15T09:59:59.999Z'),
  ]
  assert.equal((await read()).snapshots.length, 3)
  for (const rows of [
    [snapshot('a'.repeat(32), '2026-10-15T08:59:59.999Z')],
    [snapshot('a'.repeat(32), END)],
    [snapshot('a'.repeat(32), '2026-10-15T09:30:00Z'), snapshot('b'.repeat(32), HOUR)],
    [snapshot(), snapshot()],
    [snapshot('not-an-id')],
    Array.from({ length: 81 }, (_, index) => snapshot(index.toString(16).padStart(32, '0'))),
  ]) {
    body = { ...history(), snapshots: rows }
    await assert.rejects(read(), INVALID)
  }
  body.snapshots = Array.from({ length: 80 }, (_, index) =>
    snapshot(index.toString(16).padStart(32, '0')),
  )
  assert.equal((await read()).snapshots.length, 80)
  body.snapshots = []
  assert.deepEqual((await read()).snapshots, [])
})

test('database capture values preserve observed zero, unknown and counters beyond JavaScript integer precision', async (t) => {
  browserEvents(t)
  const body = history('database')
  const row = body.snapshots[0]
  row.database_engine = 'postgresql'
  row.database_scope = 'connected_database'
  row.stats_reset_at = '2026-10-01T00:00:00Z'
  row.database_metrics = [
    {
      name: 'sessions_active',
      value: 0,
      exact_value: '0',
      unit: 'sessions',
      kind: 'gauge',
      missing: null,
    },
    {
      name: 'transactions_committed',
      value: Number('9223372036854775807'),
      exact_value: '9223372036854775807',
      unit: 'transactions',
      kind: 'counter',
      missing: null,
    },
    {
      name: 'sessions_total',
      value: null,
      exact_value: null,
      unit: 'sessions',
      kind: 'gauge',
      missing: 'not_reported',
    },
  ]
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const result = await read('database')
  assert.equal(databaseValue(result.snapshots[0].database_metrics[0]), '0')
  assert.equal(databaseValue(result.snapshots[0].database_metrics[1]), '9,223,372,036,854,775,807')
  assert.equal(databaseValue(result.snapshots[0].database_metrics[2]), 'Not reported')
  assert.equal(result.snapshots[0].stats_reset_at, row.stats_reset_at)
  assert.equal(result.coverage, 'not_established')
})

test('Windows capture zero values are preserved and extra private fields are not returned', async (t) => {
  browserEvents(t)
  const body = history()
  const windows = {
    checked_at: '2026-10-15T08:59:54Z',
    cpu: {
      completeness: 'complete' as const,
      utilization_percent: 0,
      window_seconds: 1,
      unit: 'percent',
      issues: [],
      private_witness: 'synthetic-private-cpu',
    },
    memory: {
      completeness: 'complete' as const,
      total_bytes: 1024,
      available_bytes: 1024,
      used_bytes: 0,
      unit: 'bytes',
      issues: [],
    },
    private_witness: 'synthetic-private-windows',
  }
  body.snapshots[0].windows = { ...windows, network: [] }
  Object.assign(body, { private_witness: 'synthetic-private-result' })
  Object.assign(body.snapshots[0], { private_witness: 'synthetic-private-capture' })
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const result = await read()
  assert.equal(result.snapshots[0].windows?.cpu.utilization_percent, 0)
  assert.equal(result.snapshots[0].windows?.memory.used_bytes, 0)
  assert.equal(Object.hasOwn(result, 'private_witness'), false)
  assert.equal(Object.hasOwn(result.snapshots[0], 'private_witness'), false)
  assert.equal(Object.hasOwn(result.snapshots[0].windows!, 'private_witness'), false)
  assert.equal(Object.hasOwn(result.snapshots[0].windows!.cpu, 'private_witness'), false)
})

test('Windows captures carry exact network text, treat legacy absence as empty and refuse bad counters', async (t) => {
  browserEvents(t)
  const windows = {
    checked_at: '2026-10-15T08:59:54Z',
    cpu: { completeness: 'complete', utilization_percent: 0, window_seconds: 1, issues: [] },
    memory: {
      completeness: 'complete',
      total_bytes: 1,
      available_bytes: 1,
      used_bytes: 0,
      issues: [],
    },
  }
  const network = {
    resource_id: 'resource-0c000001',
    completeness: 'complete',
    issues: [],
    received_bytes: '18446744073709551615',
    sent_bytes: '0',
    receive_error_packets: '0',
    transmit_error_packets: '0',
    receive_discard_packets: '0',
    transmit_discard_packets: '0',
    counter_semantics: 'native_cumulative_counter',
    interface_guid: 'synthetic-private-guid',
  }
  let body: unknown
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  body = {
    ...history(),
    snapshots: [{ ...snapshot(), windows: { ...windows, network: [network] } }],
  }
  const [interfaceEvidence] = (await read()).snapshots[0].windows!.network
  assert.equal(interfaceEvidence.received_bytes, '18446744073709551615')
  assert.equal(Object.hasOwn(interfaceEvidence, 'interface_guid'), false)
  body = { ...history(), snapshots: [{ ...snapshot(), windows }] }
  assert.deepEqual((await read()).snapshots[0].windows!.network, [])
  for (const bad of [1, '1.5', '18446744073709551616', null]) {
    body = {
      ...history(),
      snapshots: [
        { ...snapshot(), windows: { ...windows, network: [{ ...network, received_bytes: bad }] } },
      ],
    }
    await assert.rejects(read(), INVALID)
  }
})

test('Windows captures carry exact disk latency, treat legacy absence as empty and refuse contradictions', async (t) => {
  browserEvents(t)
  const windows = {
    checked_at: '2026-10-15T08:59:54Z',
    cpu: { completeness: 'complete', utilization_percent: 0, window_seconds: 1, issues: [] },
    memory: {
      completeness: 'complete',
      total_bytes: 1,
      available_bytes: 1,
      used_bytes: 0,
      issues: [],
    },
  }
  const volume = {
    resource_id: 'resource-0e000001',
    completeness: 'complete',
    issues: [],
    window_seconds: 2,
    completed_reads: '9007199254740993',
    completed_writes: '1',
    read_latency_ms: 1e-7,
    write_latency_ms: 0,
    unit: 'milliseconds',
    latency_semantics: 'native_counter_delta_mean',
    volume_name: 'synthetic-private-volume',
  }
  let body: unknown
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  body = {
    ...history(),
    snapshots: [{ ...snapshot(), windows: { ...windows, network: [], disk_latency: [volume] } }],
  }
  const [evidence] = (await read()).snapshots[0].windows!.disk_latency
  assert.equal(evidence.completed_reads, '9007199254740993')
  assert.equal(evidence.read_latency_ms, 1e-7)
  assert.equal(evidence.write_latency_ms, 0)
  assert.equal(Object.hasOwn(evidence, 'volume_name'), false)
  body = { ...history(), snapshots: [{ ...snapshot(), windows }] }
  assert.deepEqual((await read()).snapshots[0].windows!.disk_latency, [])
  const network = {
    resource_id: 'resource-0e000001',
    completeness: 'unavailable',
    issues: [{ code: 'source_unavailable', message: 'The configured source could not be read.' }],
    received_bytes: null,
    sent_bytes: null,
    receive_error_packets: null,
    transmit_error_packets: null,
    receive_discard_packets: null,
    transmit_discard_packets: null,
    counter_semantics: 'native_cumulative_counter',
  }
  for (const latency of [
    [{ ...volume, completed_reads: Number('9007199254740993') }],
    [{ ...volume, completed_reads: '0' }],
    [{ ...volume, read_latency_ms: null }],
    [{ ...volume, window_seconds: 0.5 }],
    [{ ...volume, latency_semantics: 'mean' }],
    [volume, volume],
  ]) {
    body = {
      ...history(),
      snapshots: [{ ...snapshot(), windows: { ...windows, network: [], disk_latency: latency } }],
    }
    await assert.rejects(read(), INVALID)
  }
  body = {
    ...history(),
    snapshots: [
      { ...snapshot(), windows: { ...windows, network: [network], disk_latency: [volume] } },
    ],
  }
  await assert.rejects(read(), INVALID)
})

test('malformed retained evidence is withheld before rendering timestamp, metric or Windows fields', async (t) => {
  browserEvents(t)
  let body: unknown = history()
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const malformedRows: unknown[] = [
    null,
    { ...snapshot(), availability: 'healthy' },
    { ...snapshot(), source_complete: 'false' },
    { ...snapshot(), sampled_at: 'not-a-time' },
    { ...snapshot(), windows: {} },
    {
      ...snapshot(),
      windows: {
        checked_at: HOUR,
        cpu: { completeness: 'complete', utilization_percent: '0', window_seconds: 1, issues: [] },
        memory: {
          completeness: 'complete',
          total_bytes: 10,
          available_bytes: 10,
          used_bytes: 0,
          issues: [],
        },
      },
    },
  ]
  const malformed: unknown[] = [
    null,
    [],
    { ...history(), interpretation: null },
    { ...history(), interpretation: [null] },
    { ...history(), checked_at: 'not-a-time' },
    ...malformedRows.map((row) => ({ ...history(), snapshots: [row] })),
  ]
  for (const candidate of malformed) {
    body = candidate
    await assert.rejects(read(), INVALID)
  }
  for (const metrics of [
    [
      {
        name: 'sessions_active',
        value: 0,
        exact_value: 'NaN',
        unit: 'sessions',
        kind: 'gauge',
        missing: null,
      },
    ],
    [
      {
        name: 'sessions_active',
        value: 0,
        exact_value: '0',
        unit: 'sessions',
        kind: 'gauge',
        missing: null,
      },
      {
        name: 'sessions_active',
        value: 0,
        exact_value: '0',
        unit: 'sessions',
        kind: 'gauge',
        missing: null,
      },
    ],
    Array.from({ length: 33 }, () => ({
      name: 'sessions_active',
      value: 0,
      exact_value: '0',
      unit: 'sessions',
      kind: 'gauge',
      missing: null,
    })),
  ]) {
    body = {
      ...history('database'),
      snapshots: [
        {
          ...snapshot(),
          database_metrics: metrics,
          database_engine: 'postgresql',
          database_scope: 'connected_database',
        },
      ],
    }
    await assert.rejects(read('database'), INVALID)
  }
  body = { ...history('database'), snapshots: [{ ...snapshot(), windows: {} }] }
  await assert.rejects(read('database'), INVALID)
})

test('metric capture hour admits only completed aligned UTC hours within the last fourteen days', () => {
  const now = new Date('2026-10-16T10:00:00Z')
  assert.equal(metricCaptureHour('2026-10-02T10:00', now), '2026-10-02T10:00:00.000Z')
  assert.equal(metricCaptureHour('2026-10-02T09:00', now), null)
  assert.equal(metricCaptureHour('2026-10-16T09:00', now), '2026-10-16T09:00:00.000Z')
  assert.equal(metricCaptureHour('2026-10-16T10:00', now), null)
  assert.equal(metricCaptureHour('2026-10-16T09:30', now), null)
  assert.equal(metricCaptureHour('2026-10-16T09:00+03:00', now), null)
  assert.equal(metricCaptureHour('2026-02-30T09:00', now), null)
  assert.equal(metricCaptureHour('2026-10-02T10:00', new Date('2026-10-16T10:00:00.001Z')), null)
})

test('expired retained capture reads use shared session recovery', async (t) => {
  const events = browserEvents(t)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Session ended' }, { status: 401 }),
  )
  await assert.rejects(read(), /Session ended/)
  assert.deepEqual(events, ['console-session-expired'])
})

test('account changes cancel private metric history and late responses cannot refill the removed cache', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const previous = ['metric-history', 'previous-context', 'host', SOURCE, HOUR]
  const current = ['metric-history', 'current-context', 'host', SOURCE, HOUR]
  let finish: (value: MetricCaptureHistory) => void = () => {}
  let began: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    began = resolve
  })
  let signal: AbortSignal | undefined
  const pending = client.fetchQuery({
    queryKey: previous,
    queryFn: (context) => {
      signal = context.signal
      began()
      return new Promise<MetricCaptureHistory>((resolve) => {
        finish = resolve
      })
    },
  })
  const cancelled = assert.rejects(pending)
  await started
  client.setQueryData(current, history())
  await purgeSessionQueries(client, {
    state: 'authenticated',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  await cancelled
  assert.equal(signal?.aborted, true)
  finish(history())
  await Promise.resolve()
  assert.equal(client.getQueryCache().find({ queryKey: previous, exact: true }), undefined)
  assert.deepEqual(client.getQueryData(current), history())
  await purgeSessionQueries(client, {
    state: 'expired',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  assert.equal(client.getQueryCache().find({ queryKey: current, exact: true }), undefined)
  client.clear()
})
