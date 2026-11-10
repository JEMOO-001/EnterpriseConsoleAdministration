import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  restartIndicatorLabel,
  restartIndicators,
  restartStateText,
  verifyHostRestartIndicators,
  type RestartIndicatorObservation,
} from '../src/api/host-restart-indicators.ts'
import type { HostMetrics, WindowsMetrics } from '../src/api/hosts.ts'
import { metricCaptureHistory } from '../src/api/metric-history-validation.ts'

const INVALID = /could not be verified/i
const refuse = (): never => {
  throw new Error('Restart indicator evidence could not be verified.')
}
const NAMES = ['component_servicing', 'windows_update', 'delayed_file_operations'] as const
const messages = {
  platform_unsupported: 'Native Windows metrics are unavailable on this platform.',
  source_unavailable: 'The configured source could not be read.',
  restart_indicator_access_denied:
    'The agent account was denied read access to this fixed restart indicator; its state is unknown.',
  invalid_restart_indicator_sample: 'The native restart indicator result is invalid.',
}
type Code = keyof typeof messages
type Outcome = 'observed' | 'not_observed' | Code

function indicator(name: string, outcome: Outcome): Record<string, unknown> {
  return outcome === 'observed' || outcome === 'not_observed'
    ? { completeness: 'complete', issues: [], indicator: name, state: outcome }
    : {
        completeness: 'unavailable',
        issues: [{ code: outcome, message: messages[outcome] }],
        indicator: name,
        state: 'unknown',
      }
}

function measurement(
  outcomes: Outcome[] = ['observed', 'not_observed', 'not_observed'],
  completeness?: string,
): Record<string, unknown> {
  const known = outcomes.filter((item) => item === 'observed' || item === 'not_observed').length
  return {
    completeness:
      completeness ??
      (known === outcomes.length ? 'complete' : known === 0 ? 'unavailable' : 'partial'),
    issues: [],
    indicators: outcomes.map((outcome, index) => indicator(NAMES[index], outcome)),
    scope: 'agent_host_fixed_local_registry',
    coverage: 'selected_indicators_only',
    presence_semantics: 'sequential_native_presence_checks',
  }
}

test('known, mixed and unknown fixed checks keep their states and recomputed completeness', () => {
  assert.equal(restartIndicators(measurement(), refuse)?.completeness, 'complete')
  const mixed = restartIndicators(
    measurement(['observed', 'restart_indicator_access_denied', 'not_observed']),
    refuse,
  )
  assert.equal(mixed?.completeness, 'partial')
  assert.deepEqual(
    mixed?.indicators.map((item) => item.state),
    ['observed', 'unknown', 'not_observed'],
  )
  const none = restartIndicators(
    measurement(['platform_unsupported', 'source_unavailable', 'invalid_restart_indicator_sample']),
    refuse,
  )
  assert.equal(none?.completeness, 'unavailable')
})

test('absent or null evidence is unreported, never not observed', () => {
  assert.equal(restartIndicators(undefined, refuse), null)
  assert.equal(restartIndicators(null, refuse), null)
})

test('subsets, reordering, contradictions and foreign values are refused', () => {
  const base = measurement()
  const items = base.indicators as Record<string, unknown>[]
  const invalid: unknown[] = [
    { ...base, indicators: [] },
    { ...base, indicators: items.slice(0, 2) },
    { ...base, indicators: [items[1], items[0], items[2]] },
    { ...base, indicators: [items[0], items[0], items[2]] },
    { ...base, indicators: [...items, items[0]] },
    { ...base, completeness: 'partial' },
    measurement(['observed', 'source_unavailable', 'observed'], 'complete'),
    { ...base, issues: [{ code: 'source_unavailable', message: messages.source_unavailable }] },
    { ...base, scope: 'whole_host' },
    { ...base, coverage: 'all_restart_requirements' },
    { ...base, presence_semantics: 'atomic_snapshot' },
    { ...base, indicators: [{ ...items[0], state: 'restart_required' }, items[1], items[2]] },
    { ...base, indicators: [{ ...items[0], state: true }, items[1], items[2]] },
    { ...base, indicators: [{ ...items[0], indicator: 'pending_reboot' }, items[1], items[2]] },
    {
      ...base,
      indicators: [
        {
          ...items[0],
          issues: [{ code: 'source_unavailable', message: messages.source_unavailable }],
        },
        items[1],
        items[2],
      ],
    },
    {
      ...base,
      indicators: [
        { ...indicator(NAMES[0], 'source_unavailable'), issues: [] },
        items[1],
        items[2],
      ],
    },
    {
      ...base,
      indicators: [
        {
          ...indicator(NAMES[0], 'source_unavailable'),
          issues: [{ code: 'source_unavailable', message: 'altered' }],
        },
        items[1],
        items[2],
      ],
    },
    {
      ...base,
      indicators: [
        {
          ...indicator(NAMES[0], 'source_unavailable'),
          issues: [{ code: 'invalid_handle_sample', message: 'x' }],
        },
        items[1],
        items[2],
      ],
    },
    [base],
    'observed',
  ]
  for (const value of invalid) assert.throws(() => restartIndicators(value, refuse), INVALID)
})

test('only allowlisted fields are copied from the wire', () => {
  const base = measurement()
  const items = base.indicators as Record<string, unknown>[]
  const parsed = restartIndicators(
    {
      ...base,
      path: 'private',
      indicators: [{ ...items[0], value: 'private' }, items[1], items[2]],
    },
    refuse,
  )
  assert.deepEqual(Object.keys(parsed ?? {}).sort(), [
    'completeness',
    'coverage',
    'indicators',
    'issues',
    'presence_semantics',
    'scope',
  ])
  assert.deepEqual(Object.keys(parsed?.indicators[0] ?? {}).sort(), [
    'completeness',
    'indicator',
    'issues',
    'state',
  ])
})

test('labels and state texts are fixed and neutral', () => {
  assert.match(restartIndicatorLabel('delayed_file_operations'), /type and contents not examined/)
  const parsed = restartIndicators(
    measurement(['observed', 'not_observed', 'restart_indicator_access_denied']),
    refuse,
  )
  const [observed, absent, denied] = (parsed?.indicators ?? []) as RestartIndicatorObservation[]
  assert.match(restartStateText(observed), /^Observed: present/)
  assert.match(restartStateText(absent), /^Not observed at its fixed location/)
  assert.equal(restartStateText(denied), `Unknown: ${messages.restart_indicator_access_denied}`)
  for (const item of [observed, absent, denied])
    assert.doesNotMatch(restartStateText(item), /required|pending|healthy|restart now/i)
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
      // Partial synthetic Windows evidence; only the restart field is under test.
      windows: windows as unknown as WindowsMetrics | null,
      iis: null,
    },
    clock: null,
  }
}

test('live and saved host results verify optional indicators without touching other evidence', () => {
  const base = { checked_at: '2026-10-21T08:00:00Z', cpu: { marker: 'cpu' }, network: [] }
  const verified = verifyHostRestartIndicators(
    hostMetrics({ ...base, restart_indicators: measurement() }),
  )
  assert.equal(verified.telemetry?.windows?.restart_indicators?.indicators[0].state, 'observed')
  assert.deepEqual(verified.telemetry?.windows?.cpu, { marker: 'cpu' })
  assert.equal(
    verifyHostRestartIndicators(hostMetrics(base)).telemetry?.windows?.restart_indicators,
    null,
  )
  assert.throws(
    () =>
      verifyHostRestartIndicators(
        hostMetrics({ ...base, restart_indicators: { ...measurement(), completeness: 'partial' } }),
      ),
    /restart indicator evidence could not be verified/i,
  )
  const withoutWindows = hostMetrics(null)
  assert.equal(verifyHostRestartIndicators(withoutWindows), withoutWindows)
})

const HOUR = '2026-10-15T09:00:00.000Z'

function captureHistory(indicators: unknown, includeKey = true) {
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
    handles: null,
  }
  if (includeKey) windows.restart_indicators = indicators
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
  metricCaptureHistory(value, 'host', 'host_one', HOUR).snapshots[0].windows?.restart_indicators

test('selected-hour captures carry the indicators and treat legacy captures as unreported', () => {
  assert.deepEqual(
    parseCapture(captureHistory(measurement()))?.indicators.map((item) => item.state),
    ['observed', 'not_observed', 'not_observed'],
  )
  assert.equal(parseCapture(captureHistory(null)), null)
  assert.equal(parseCapture(captureHistory(undefined, false)), null)
  for (const bad of [
    { ...measurement(), completeness: 'unavailable' },
    { ...measurement(), indicators: [] },
  ])
    assert.throws(
      () => parseCapture(captureHistory(bad)),
      /retained captures could not be verified/i,
    )
})

test('captures with equal summary counts keep their own named checks and fixed reasons', () => {
  const first = captureHistory(
    measurement(['observed', 'restart_indicator_access_denied', 'not_observed']),
  )
  const [earlier] = first.snapshots
  const later = {
    ...earlier,
    id: 'c'.repeat(32),
    collected_at: '2026-10-15T09:40:00Z',
    checked_at: '2026-10-15T09:39:00Z',
    sampled_at: '2026-10-15T09:38:00Z',
    windows: {
      ...earlier.windows,
      checked_at: '2026-10-15T09:38:00Z',
      restart_indicators: measurement(['not_observed', 'observed', 'source_unavailable']),
    },
  }
  const parsed = metricCaptureHistory(
    { ...first, snapshots: [earlier, later] },
    'host',
    'host_one',
    HOUR,
  )
  const details = parsed.snapshots.map((snapshot) =>
    snapshot.windows?.restart_indicators?.indicators.map((item) => [
      restartIndicatorLabel(item.indicator),
      restartStateText(item),
    ]),
  )
  // Both captures are 1 observed, 1 not observed, 1 unknown; each keeps its own evidence.
  assert.notDeepEqual(details[0], details[1])
  assert.deepEqual(
    details.map((rows) => rows?.map(([, state]) => state.split(':')[0])),
    [
      ['Observed', 'Unknown', 'Not observed at its fixed location in this read'],
      ['Not observed at its fixed location in this read', 'Observed', 'Unknown'],
    ],
  )
  assert.equal(details[0]?.[1][1], `Unknown: ${messages.restart_indicator_access_denied}`)
  assert.equal(details[1]?.[2][1], `Unknown: ${messages.source_unavailable}`)
  assert.deepEqual(
    parsed.snapshots.map((snapshot) => snapshot.windows?.checked_at),
    ['2026-10-15T09:08:00Z', '2026-10-15T09:38:00Z'],
  )
})
