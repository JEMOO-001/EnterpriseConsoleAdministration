import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  MAX_BRACKET_US,
  clockDifferenceText,
  clockIntervalText,
  clockMicros,
  clockReasonText,
  exactMilliseconds,
  hostClock,
  isoMicros,
  verifyHostClock,
  type HostClockReason,
} from '../src/api/host-clock.ts'
import type { HostMetrics } from '../src/api/hosts.ts'
import { metricCaptureHistory } from '../src/api/metric-history-validation.ts'

const INVALID = /could not be verified/i
const refuse = (): never => {
  throw new Error('Clock evidence could not be verified.')
}
const FIXED = {
  unit: 'microseconds',
  reference: 'console_utc_clock',
  difference_semantics: 'agent_response_stamp_minus_console_request_bracket',
  interpretation:
    'The interval compares one agent response stamp, bound to this request by a fresh nonce, with ' +
    'Console UTC clock readings taken before sending and after receiving the complete response. ' +
    'It assumes both clocks were stable during the exchange and takes reported times at face value; ' +
    "clock accuracy and resolution, gradual slew, small or compensating steps and the agent's honesty " +
    'are not verified. It is not NTP synchronization and establishes no drift, stability, health, ' +
    'token-error or cause.',
}

function bounded(changes: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    outcome: 'bounded',
    reason: null,
    native_sample: 'accepted',
    agent_responded_at: '2026-10-21T08:00:00.005000Z',
    console_sent_at: '2026-10-21T08:00:00.000000Z',
    console_received_at: '2026-10-21T08:00:00.015625Z',
    console_elapsed_us: 15_625,
    difference_lower_us: -10_625,
    difference_upper_us: 5_000,
    ...FIXED,
    ...changes,
  }
}

test('exact bounded evidence is accepted and only allowlisted fields are copied', () => {
  const parsed = hostClock({ ...bounded(), nonce: 'private', raw_header: 'private' }, refuse)
  assert.deepEqual(parsed, {
    outcome: 'bounded',
    native_sample: 'accepted',
    agent_responded_at: '2026-10-21T08:00:00.005000Z',
    console_sent_at: '2026-10-21T08:00:00.000000Z',
    console_received_at: '2026-10-21T08:00:00.015625Z',
    console_elapsed_us: 15_625,
    difference_lower_us: -10_625,
    difference_upper_us: 5_000,
  })
  assert.equal(clockMicros('1970-01-01T00:00:00.000001Z', refuse), 1n)
  assert.equal(
    isoMicros('2026-10-21T10:00:00+02:00', refuse),
    isoMicros('2026-10-21T08:00:00Z', refuse),
  )
  assert.equal(
    isoMicros('2026-10-21T08:00:00.02Z', refuse),
    clockMicros('2026-10-21T08:00:00.020000Z', refuse),
  )
})

test('both bound positions, the timestamps and the policy are checked exactly', () => {
  const invalid: unknown[] = [
    // Equal width, both positions shifted: refused because each bound is recomputed.
    bounded({ difference_lower_us: -10_624, difference_upper_us: 5_001 }),
    bounded({ difference_lower_us: -10_624 }),
    bounded({ difference_lower_us: -10_626 }),
    bounded({ difference_upper_us: 4_999 }),
    bounded({ difference_lower_us: 5_000, difference_upper_us: -10_625 }),
    bounded({ console_elapsed_us: 15_625 + 50_001 }),
    bounded({ console_elapsed_us: -1 }),
    bounded({ console_elapsed_us: MAX_BRACKET_US + 1 }),
    bounded({ console_elapsed_us: 15_625.5 }),
    bounded({ console_elapsed_us: '15625' }),
    bounded({ console_elapsed_us: true }),
    bounded({ difference_lower_us: 2 ** 53 }),
    bounded({ difference_lower_us: null }),
    bounded({ console_received_at: '2026-10-21T07:59:59.999999Z' }),
    bounded({ agent_responded_at: '2026-02-30T08:00:00.005000Z' }),
    bounded({ agent_responded_at: '2026-10-21T08:00:00.00500Z' }),
    bounded({ agent_responded_at: '2026-10-21T08:00:00.005000+00:00' }),
    bounded({ agent_responded_at: '2026-10-21T08:00:00.005000' }),
    bounded({ agent_responded_at: '2026-10-21T08:00:60.005000Z' }),
    bounded({ agent_responded_at: '2026-10-21T24:00:00.005000Z' }),
    bounded({ agent_responded_at: '0000-01-01T00:00:00.000000Z' }),
    bounded({ agent_responded_at: 1_760_000_000 }),
    bounded({ reason: 'console_timing_incoherent' }),
    bounded({ native_sample: null }),
    bounded({ native_sample: 'healthy' }),
    bounded({ unit: 'milliseconds' }),
    bounded({ reference: 'ntp' }),
    bounded({ difference_semantics: 'midpoint_offset' }),
    bounded({ interpretation: 'Clocks are synchronized.' }),
    bounded({ interpretation: undefined }),
    { ...bounded(), outcome: 'synchronized' },
    [bounded()],
    'bounded',
  ]
  for (const value of invalid) assert.throws(() => hostClock(value, refuse), INVALID)
})

test('the policy boundary itself is accepted, one microsecond beyond is refused', () => {
  const edge = bounded({
    console_received_at: '2026-10-21T08:00:00.065625Z',
    difference_lower_us: -60_625,
  })
  assert.equal(hostClock(edge, refuse)?.outcome, 'bounded')
  assert.throws(
    () =>
      hostClock(
        bounded({
          console_received_at: '2026-10-21T08:00:00.065626Z',
          difference_lower_us: -60_626,
        }),
        refuse,
      ),
    INVALID,
  )
})

test('unknown states carry one closed reason, their sample state and no values', () => {
  const reasons: HostClockReason[] = [
    'console_capture_failed',
    'not_reported_by_agent',
    'clock_response_invalid',
    'console_timing_incoherent',
    'reported_time_out_of_range',
  ]
  for (const reason of reasons)
    for (const sample of ['accepted', 'outside_freshness_bounds'])
      assert.deepEqual(hostClock({ outcome: 'unknown', reason, native_sample: sample }, refuse), {
        outcome: 'unknown',
        reason,
        native_sample: sample,
      })
  assert.deepEqual(hostClock({ outcome: 'unknown', reason: 'no_validated_response' }, refuse), {
    outcome: 'unknown',
    reason: 'no_validated_response',
    native_sample: null,
  })
  assert.equal(
    hostClock(
      { outcome: 'unknown', reason: 'console_capture_failed', native_sample: 'accepted', ...FIXED },
      refuse,
    )?.outcome,
    'unknown',
  )
  for (const value of [
    { outcome: 'unknown', reason: 'no_validated_response', native_sample: 'accepted' },
    { outcome: 'unknown', reason: 'not_reported_by_agent' },
    { outcome: 'unknown', reason: 'not_reported_by_agent', native_sample: null },
    { outcome: 'unknown', native_sample: 'accepted' },
    { outcome: 'unknown', reason: 'clock_drift', native_sample: 'accepted' },
    {
      outcome: 'unknown',
      reason: 'not_reported_by_agent',
      native_sample: 'accepted',
      difference_lower_us: 0,
    },
    { outcome: 'unknown', reason: 'not_reported_by_agent', native_sample: 'accepted', unit: 'ms' },
  ])
    assert.throws(() => hostClock(value, refuse), INVALID)
  assert.equal(hostClock(undefined, refuse), null)
  assert.equal(hostClock(null, refuse), null)
})

function hostMetrics(changes: Record<string, unknown> = {}): HostMetrics {
  return {
    source_ref: 'agent-a',
    checked_at: '2026-10-21T08:00:00.020000Z',
    sampled_at: '2026-10-21T08:00:00Z',
    availability: 'available',
    complete: true,
    failure: null,
    message: 'Synthetic.',
    provenance: 'configured_authenticated_read_only_agent',
    scope: 'local_windows_metrics_and_explicit_iis_files',
    interpretation: [],
    telemetry: { checked_at: '2026-10-21T08:00:00Z', windows: null, iis: null },
    clock: bounded() as unknown as HostMetrics['clock'],
    ...changes,
  } as HostMetrics
}

const withheld = {
  sampled_at: null,
  telemetry: null,
  availability: 'unavailable',
  complete: false,
  failure: 'INVALID_RESPONSE',
  clock: bounded({ native_sample: 'outside_freshness_bounds' }),
}

test('live and saved carriers must agree with freshness, failure, sample and read times', () => {
  assert.equal(verifyHostClock(hostMetrics()).clock?.outcome, 'bounded')
  assert.equal(
    verifyHostClock(hostMetrics(withheld)).clock?.native_sample,
    'outside_freshness_bounds',
  )
  const legacy = hostMetrics()
  delete (legacy as Partial<HostMetrics>).clock
  assert.deepEqual(verifyHostClock(legacy), { ...legacy, clock: null })
  const failed = hostMetrics({
    ...withheld,
    failure: 'TIMEOUT',
    clock: { outcome: 'unknown', reason: 'no_validated_response' },
  })
  assert.equal(verifyHostClock(failed).clock?.outcome, 'unknown')
  for (const changes of [
    { telemetry: null },
    { sampled_at: '2026-10-21T07:59:59Z' },
    { failure: 'INVALID_RESPONSE' },
    { failure: 'SOURCES_DISABLED' },
    { checked_at: '2026-10-21T08:00:00.015624Z' },
    { checked_at: '2026-10-21T08:01:00.015626Z' },
    { clock: bounded({ native_sample: 'outside_freshness_bounds' }) },
    { clock: { outcome: 'unknown', reason: 'no_validated_response' } },
    { ...withheld, failure: 'TIMEOUT' },
    { ...withheld, availability: 'partial' },
    { ...withheld, telemetry: { checked_at: '2026-10-21T08:00:00Z', windows: null, iis: null } },
    { ...withheld, failure: null, clock: { outcome: 'unknown', reason: 'no_validated_response' } },
  ])
    assert.throws(
      () => verifyHostClock(hostMetrics(changes)),
      /host clock comparison could not be verified/i,
    )
})

test('exact millisecond text never rounds a nonzero bound to zero', () => {
  assert.equal(exactMilliseconds(0), '0.000 ms')
  assert.equal(exactMilliseconds(1), '0.001 ms')
  assert.equal(exactMilliseconds(-1), '−0.001 ms')
  assert.equal(exactMilliseconds(999), '0.999 ms')
  assert.equal(exactMilliseconds(1_000), '1.000 ms')
  assert.equal(exactMilliseconds(-90_015_625), '−90,015.625 ms')
  assert.equal(exactMilliseconds(Number.MAX_SAFE_INTEGER), '9,007,199,254,740.991 ms')
  assert.equal(clockIntervalText(-1, 1), '−0.001 ms to +0.001 ms')
})

test('zero wording follows the exact bounds for both signs, true zero and boundaries', () => {
  const ahead = clockDifferenceText(1, 15_626)
  assert.equal(
    ahead,
    "Agent clock reported ahead of this Console's clock by between 0.001 ms and 15.626 ms.",
  )
  const behind = clockDifferenceText(-15_626, -1)
  assert.equal(
    behind,
    "Agent clock reported behind this Console's clock by between 0.001 ms and 15.626 ms.",
  )
  for (const [lower, upper] of [
    [0, 0],
    [0, 5],
    [-5, 0],
    [-10_625, 5_000],
  ])
    assert.match(clockDifferenceText(lower, upper), /^The interval includes zero/)
  assert.match(clockDifferenceText(0, 0), /from 0\.000 ms to 0\.000 ms/)
  for (const text of [ahead, behind]) assert.doesNotMatch(text, /zero|0\.000 ms/)
})

test('reason texts are fixed and make no health, drift, token or cause claim', () => {
  for (const reason of [
    'no_validated_response',
    'console_capture_failed',
    'not_reported_by_agent',
    'clock_response_invalid',
    'console_timing_incoherent',
    'reported_time_out_of_range',
  ] as HostClockReason[]) {
    const text = clockReasonText(reason)
    assert.ok(text.length > 20)
    assert.doesNotMatch(text, /healthy|unhealthy|drift|token|caused by|synchroniz/i)
  }
})

const HOUR = '2026-10-15T09:00:00.000Z'

function capture(snapshotChanges: Record<string, unknown>, kind = 'host') {
  const snapshot: Record<string, unknown> = {
    id: 'b'.repeat(32),
    collected_at: '2026-10-15T09:10:00Z',
    checked_at: '2026-10-15T09:09:00.020000Z',
    sampled_at: '2026-10-15T09:09:00Z',
    availability: 'available',
    source_complete: true,
    database_engine: null,
    database_scope: null,
    stats_reset_at: null,
    database_metrics: [],
    windows: null,
    clock: bounded({
      agent_responded_at: '2026-10-15T09:09:00.005000Z',
      console_sent_at: '2026-10-15T09:09:00.000000Z',
      console_received_at: '2026-10-15T09:09:00.015625Z',
    }),
    ...snapshotChanges,
  }
  return {
    kind,
    source: kind === 'host' ? 'host_one' : 'db_one',
    hour_start: HOUR,
    hour_end: '2026-10-15T10:00:00.000Z',
    checked_at: '2026-10-15T10:05:00Z',
    selection_axis: 'collected_at',
    coverage: 'not_established',
    snapshots: [snapshot],
    interpretation: ['Snapshots are independent observations.'],
  }
}

const parseCapture = (value: ReturnType<typeof capture>) =>
  metricCaptureHistory(value, value.kind as 'host', value.source, HOUR).snapshots[0].clock

test('selected-hour captures carry the clock, keep legacy null and refuse contradictions', () => {
  assert.equal(parseCapture(capture({}))?.outcome, 'bounded')
  assert.equal(parseCapture(capture({ clock: null })), null)
  const legacy = capture({})
  delete (legacy.snapshots[0] as Record<string, unknown>).clock
  assert.equal(parseCapture(legacy), null)
  const unknown = { outcome: 'unknown', reason: 'no_validated_response' }
  assert.equal(
    parseCapture(
      capture({
        clock: unknown,
        sampled_at: null,
        availability: 'unavailable',
        source_complete: false,
      }),
    )?.outcome,
    'unknown',
  )
  for (const changes of [
    { sampled_at: null },
    { checked_at: '2026-10-15T09:09:00.015624Z' },
    { clock: { ...(capture({}).snapshots[0].clock as object), difference_upper_us: 5_001 } },
    { clock: unknown },
    {
      clock: {
        ...(capture({}).snapshots[0].clock as object),
        native_sample: 'outside_freshness_bounds',
      },
    },
  ])
    assert.throws(() => parseCapture(capture(changes)), /retained captures could not be verified/i)
  const database = capture(
    { database_engine: 'postgresql', database_scope: 'connected_database', windows: null },
    'database',
  )
  assert.throws(
    () => metricCaptureHistory(database, 'database', 'db_one', HOUR),
    /retained captures could not be verified/i,
  )
})

// Only complete evidence is "available"; every other availability is incomplete.
const statusContradictions = [
  { availability: 'available', complete: false },
  { availability: 'partial', complete: true },
  { availability: 'unavailable', complete: true },
]

test('clock-bearing results and captures refuse availability/completeness contradictions', () => {
  for (const { availability, complete } of statusContradictions) {
    assert.throws(
      () => verifyHostClock(hostMetrics({ availability, complete })),
      /host clock comparison could not be verified/i,
    )
    assert.throws(
      () => parseCapture(capture({ availability, source_complete: complete })),
      /retained captures could not be verified/i,
    )
  }
  for (const availability of ['partial', 'unavailable']) {
    assert.equal(
      verifyHostClock(hostMetrics({ availability, complete: false })).clock?.outcome,
      'bounded',
    )
    // Windows is null here: IIS-only or retention-trimmed accepted captures stay valid.
    assert.equal(
      parseCapture(capture({ availability, source_complete: false }))?.outcome,
      'bounded',
    )
  }
  const disabled = hostMetrics({
    availability: 'setup_required',
    complete: false,
    failure: 'SOURCES_DISABLED',
    clock: { outcome: 'unknown', reason: 'not_reported_by_agent', native_sample: 'accepted' },
  })
  assert.equal(verifyHostClock(disabled).clock?.outcome, 'unknown')
})
