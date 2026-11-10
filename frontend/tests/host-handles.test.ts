import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  handleCountText,
  systemHandles,
  verifyHostHandles,
  type SystemHandles,
} from '../src/api/host-handles.ts'
import type { HostMetrics, WindowsMetrics } from '../src/api/hosts.ts'
import { metricCaptureHistory } from '../src/api/metric-history-validation.ts'

const MAXIMUM = 4_294_967_295
const INVALID = /could not be verified/i
const refuse = (): never => {
  throw new Error('Handle count evidence could not be verified.')
}
const messages = {
  platform_unsupported: 'Native Windows metrics are unavailable on this platform.',
  source_unavailable: 'The configured source could not be read.',
  invalid_handle_sample: 'The native system handle count is invalid.',
}
const issue = (code: keyof typeof messages) => ({ code, message: messages[code] })

function complete(count = MAXIMUM): Record<string, unknown> {
  return {
    completeness: 'complete',
    issues: [],
    handle_count: count,
    scope: 'system',
    unit: 'handles',
    count_semantics: 'native_point_observation',
  }
}

function unavailable(code: keyof typeof messages = 'source_unavailable'): Record<string, unknown> {
  return { ...complete(), completeness: 'unavailable', issues: [issue(code)], handle_count: null }
}

test('exact counts from zero to the unsigned DWORD maximum are kept as numbers', () => {
  for (const count of [0, 1, 2 ** 31, MAXIMUM]) {
    const parsed = systemHandles(complete(count), refuse)
    assert.equal(parsed?.handle_count, count)
    assert.equal(parsed?.scope, 'system')
  }
  assert.equal(handleCountText(0), '0')
  assert.equal(handleCountText(MAXIMUM), '4,294,967,295')
  assert.equal(handleCountText(null), 'Unknown')
})

test('each fixed unavailable reason is accepted with a null count', () => {
  for (const code of Object.keys(messages) as (keyof typeof messages)[]) {
    const parsed = systemHandles(unavailable(code), refuse) as SystemHandles
    assert.equal(parsed.handle_count, null)
    assert.deepEqual(parsed.issues, [issue(code)])
  }
})

test('absent or null evidence is unreported, never zero', () => {
  assert.equal(systemHandles(undefined, refuse), null)
  assert.equal(systemHandles(null, refuse), null)
})

test('malformed counts and contradictory states are refused', () => {
  const invalid: unknown[] = [
    { ...complete(), handle_count: true },
    { ...complete(), handle_count: 1.5 },
    { ...complete(), handle_count: -1 },
    { ...complete(), handle_count: MAXIMUM + 1 },
    { ...complete(), handle_count: '5' },
    { ...complete(), handle_count: Number.NaN },
    { ...complete(), handle_count: null },
    { ...complete(), issues: [issue('source_unavailable')] },
    { ...complete(), completeness: 'partial' },
    { ...complete(), scope: 'process' },
    { ...complete(), unit: 'objects' },
    { ...complete(), count_semantics: 'rate' },
    { ...unavailable(), handle_count: 0 },
    { ...unavailable(), issues: [] },
    { ...unavailable(), issues: [issue('source_unavailable'), issue('invalid_handle_sample')] },
    { ...unavailable(), issues: [{ code: 'first_cpu_sample', message: 'x' }] },
    { ...unavailable(), issues: [{ code: 'source_unavailable', message: 'altered' }] },
    [complete()],
    MAXIMUM,
    'complete',
  ]
  for (const value of invalid) assert.throws(() => systemHandles(value, refuse), INVALID)
})

test('only allowlisted fields are copied from the wire', () => {
  const parsed = systemHandles({ ...complete(7), process_count: 3, owner: 'private' }, refuse)
  assert.deepEqual(Object.keys(parsed ?? {}).sort(), [
    'completeness',
    'count_semantics',
    'handle_count',
    'issues',
    'scope',
    'unit',
  ])
})

function hostMetrics(windows: Record<string, unknown> | null): HostMetrics {
  return {
    source_ref: 'agent-a',
    checked_at: '2026-10-21T08:00:00Z',
    sampled_at: '2026-10-21T08:00:00Z',
    availability: 'available',
    complete: true,
    failure: null,
    message: 'Synthetic.',
    provenance: 'configured_authenticated_read_only_agent',
    scope: 'local_windows_metrics_and_explicit_iis_files',
    interpretation: [],
    telemetry: {
      checked_at: '2026-10-21T08:00:00Z',
      // Partial synthetic Windows evidence; only the handle field is under test.
      windows: windows as unknown as WindowsMetrics | null,
      iis: null,
    },
  }
}

test('live and saved host results verify the optional count without touching other evidence', () => {
  const base = { checked_at: '2026-10-21T08:00:00Z', cpu: { marker: 'cpu' }, network: [] }
  const verified = verifyHostHandles(hostMetrics({ ...base, handles: complete(0) }))
  assert.equal(verified.telemetry?.windows?.handles?.handle_count, 0)
  assert.deepEqual(verified.telemetry?.windows?.cpu, { marker: 'cpu' })
  const legacy = verifyHostHandles(hostMetrics(base))
  assert.equal(legacy.telemetry?.windows?.handles, null)
  assert.throws(
    () =>
      verifyHostHandles(hostMetrics({ ...base, handles: { ...complete(), handle_count: true } })),
    /handle count evidence could not be verified/i,
  )
  const withoutWindows = hostMetrics(null)
  assert.equal(verifyHostHandles(withoutWindows), withoutWindows)
})

const HOUR = '2026-10-15T09:00:00.000Z'

function captureHistory(handles: unknown, includeKey = true) {
  const windows: Record<string, unknown> = {
    checked_at: '2026-10-15T09:08:00Z',
    cpu: { completeness: 'complete', issues: [], utilization_percent: 36, window_seconds: 4 },
    memory: {
      completeness: 'complete',
      issues: [],
      total_bytes: 1000,
      available_bytes: 250,
      used_bytes: 750,
    },
    network: [],
    disk_latency: [],
  }
  if (includeKey) windows.handles = handles
  return {
    kind: 'host',
    source: 'host_one',
    hour_start: HOUR,
    hour_end: '2026-10-15T10:00:00.000Z',
    checked_at: '2026-10-15T10:05:00Z',
    selection_axis: 'collected_at',
    coverage: 'not_established',
    snapshots: [
      {
        id: 'b'.repeat(32),
        collected_at: '2026-10-15T09:10:00Z',
        checked_at: '2026-10-15T09:09:00Z',
        sampled_at: '2026-10-15T09:08:00Z',
        availability: 'available',
        source_complete: true,
        database_engine: null,
        database_scope: null,
        stats_reset_at: null,
        database_metrics: [],
        windows,
      },
    ],
    interpretation: ['Snapshots are independent observations.'],
  }
}

const parseCapture = (value: unknown) =>
  metricCaptureHistory(value, 'host', 'host_one', HOUR).snapshots[0].windows?.handles

test('selected-hour captures carry the exact count and treat legacy captures as unreported', () => {
  assert.equal(parseCapture(captureHistory(complete(MAXIMUM)))?.handle_count, MAXIMUM)
  assert.equal(parseCapture(captureHistory(null)), null)
  assert.equal(parseCapture(captureHistory(undefined, false)), null)
  assert.deepEqual(parseCapture(captureHistory(unavailable('invalid_handle_sample')))?.issues, [
    issue('invalid_handle_sample'),
  ])
  for (const bad of [
    { ...complete(), handle_count: -1 },
    { ...unavailable(), handle_count: 3 },
  ])
    assert.throws(
      () => parseCapture(captureHistory(bad)),
      /retained captures could not be verified/i,
    )
})
