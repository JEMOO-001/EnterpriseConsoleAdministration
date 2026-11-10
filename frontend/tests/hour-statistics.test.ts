import assert from 'node:assert/strict'
import { test } from 'node:test'
import { hourStatisticDefinitions, projectHourStatistics } from '../src/api/hour-statistics.ts'
import { buildHourEvidenceRows } from '../src/features/monitoring/hour-evidence-rows.ts'
import type { HourInvestigationResult } from '../src/api/hour-investigation.ts'

const start = '2026-10-17T09:00:00Z'
const end = '2026-10-17T10:00:00Z'
const sourceAt = '2026-10-18T10:00:00.000001Z'
const readAt = '2026-10-18T10:00:00.000002Z'
const contextAt = '2026-10-18T10:00:00.000003Z'
const selected = {
  source: 'server-one',
  report_ref: `report-${'a'.repeat(16)}`,
  resource_ref: `resource-${'b'.repeat(16)}`,
  hour_start: start,
  metric: null,
}
const privateValue = 'private-endpoint-user-message'
const invalid = /selected-hour statistics could not be verified/

function report() {
  return {
    ...selected,
    hour_end: end,
    source_checked_at: sourceAt,
    checked_at: readAt,
    continuity: 'unknown',
    items: hourStatisticDefinitions.map((definition) => ({
      metric: definition.metric,
      unit: definition.unit,
      aggregation: definition.aggregation,
      state: 'complete',
      value: 0 as number | null,
      covered_seconds: 3600 as number | null,
      native_slices: 2 as number | null,
      missing_slices: 0 as number | null,
      excluded_slices: 0 as number | null,
      limitations: [] as string[],
      observed_at: sourceAt as string | null,
      raw_message: privateValue,
    })),
    raw_source: privateValue,
  }
}
function project(value: unknown) {
  return projectHourStatistics(value, selected, sourceAt, contextAt)
}
function unknown(item: ReturnType<typeof report>['items'][number], state: string) {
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

test('five fixed interval statistics retain zero and partial values while private extras are discarded', () => {
  const value = report()
  unknown(value.items[2], 'not_retained')
  Object.assign(value.items[3], {
    state: 'partial',
    value: 0.125,
    covered_seconds: 1800,
    native_slices: 1,
    limitations: ['uncovered_bucket_time'],
  })
  unknown(value.items[4], 'not_currently_visible')
  const projected = project(value)
  assert.equal(projected.items.length, 5)
  assert.equal(projected.items[0].value, 0)
  assert.equal(projected.items[1].value, 0)
  assert.equal(projected.items[2].value, null)
  assert.equal(projected.items[2].state, 'not_retained')
  assert.equal(projected.items[3].value, 0.125)
  assert.equal(projected.items[3].state, 'partial')
  assert.equal(projected.items[3].covered_seconds, 1800)
  assert.equal(projected.items[4].state, 'not_currently_visible')
  assert.equal(projected.continuity, 'unknown')
  assert.doesNotMatch(JSON.stringify(projected), new RegExp(privateValue))
})

test('source, resource, hour and sampled-visibility read timestamps must match exactly, including microseconds', () => {
  const mutations = [
    (value: ReturnType<typeof report>) => {
      value.source = 'other'
    },
    (value: ReturnType<typeof report>) => {
      value.report_ref = `report-${'c'.repeat(16)}`
    },
    (value: ReturnType<typeof report>) => {
      value.resource_ref = `resource-${'d'.repeat(16)}`
    },
    (value: ReturnType<typeof report>) => {
      value.hour_start = '2026-10-17T09:00:00.000001Z'
    },
    (value: ReturnType<typeof report>) => {
      value.hour_end = '2026-10-17T10:00:00.000001Z'
    },
    (value: ReturnType<typeof report>) => {
      value.source_checked_at = '2026-10-18T10:00:00.000002Z'
    },
    (value: ReturnType<typeof report>) => {
      value.checked_at = '2026-10-18T10:00:00.000000Z'
    },
    (value: ReturnType<typeof report>) => {
      value.checked_at = '2026-10-18T10:00:00.000004Z'
    },
    (value: ReturnType<typeof report>) => {
      value.continuity = 'verified'
    },
  ]
  for (const mutate of mutations) {
    const value = report()
    mutate(value)
    assert.throws(() => project(value), invalid)
  }
  const equivalent = report()
  equivalent.hour_start = '2026-10-17T09:00:00.000000+00:00'
  equivalent.hour_end = '2026-10-17T10:00:00.000000-00:00'
  assert.equal(project(equivalent).items[0].value, 0)
})

test('metric identity, unit, aggregation, membership and order cannot relabel retained values', () => {
  for (const field of ['metric', 'unit', 'aggregation', 'state'] as const) {
    const value = report()
    value.items[0][field] = privateValue
    assert.throws(() => project(value), invalid)
  }
  for (const transform of [
    (items: ReturnType<typeof report>['items']) => items.slice(1),
    (items: ReturnType<typeof report>['items']) => [...items, items[0]],
    (items: ReturnType<typeof report>['items']) => [items[1], items[0], ...items.slice(2)],
    (items: ReturnType<typeof report>['items']) => [items[0], items[0], ...items.slice(2)],
  ]) {
    const value = report()
    value.items = transform(value.items)
    assert.throws(() => project(value), invalid)
  }
})

test('numeric evidence refuses coercion, nonfinite, fractional counts and values outside the native bound', () => {
  for (const bad of [-1, 10 ** 15 + 1, 0.25, Number.NaN, Number.POSITIVE_INFINITY, true, '0']) {
    const value = report()
    Object.assign(value.items[0], { value: bad })
    assert.throws(() => project(value), invalid)
  }
  const seconds = report()
  seconds.items[3].value = 0.25
  assert.equal(project(seconds).items[3].value, 0.25)
  seconds.items[0].value = 10 ** 15
  assert.equal(project(seconds).items[0].value, 10 ** 15)
})

test('complete-hour labels require complete coverage and unknown states withhold all retained metadata', () => {
  const corruptions = [
    { value: null },
    { covered_seconds: 3599.999999 },
    { covered_seconds: 3600.000001 },
    { native_slices: 0 },
    { missing_slices: 1 },
    { excluded_slices: 1 },
    { limitations: ['uncovered_bucket_time'] },
    { state: 'partial' },
    { observed_at: '2026-10-17T09:59:59.999999Z' },
    { observed_at: '2026-10-18T10:00:00.000003Z' },
    { observed_at: '2026-10-18T10:00:00' },
    { limitations: [privateValue] },
    { limitations: ['no_native_slices', 'no_native_slices'] },
  ]
  for (const corruption of corruptions) {
    const value = report()
    Object.assign(value.items[0], corruption)
    assert.throws(() => project(value), invalid)
  }
  for (const state of ['not_retained', 'invalid_evidence', 'not_currently_visible']) {
    const value = report()
    unknown(value.items[0], state)
    assert.equal(project(value).items[0].value, null)
    value.items[0].observed_at = sourceAt
    assert.throws(() => project(value), invalid)
  }
})

test('partial evidence cannot display values from entirely missing or excluded slices or withholding markers', () => {
  for (const corruption of [
    { missing_slices: 2, limitations: ['missing_native_value'] },
    { excluded_slices: 2, limitations: ['overlapping_native_intervals'] },
    { missing_slices: 3, limitations: ['missing_native_value'] },
    { excluded_slices: 3, limitations: ['overlapping_native_intervals'] },
    { limitations: ['numeric_bound_exceeded'] },
    { limitations: ['ambiguous_retained_bucket'] },
    { value: null, missing_slices: 2, limitations: ['missing_native_value'] },
    { value: null, excluded_slices: 2, limitations: ['overlapping_native_intervals'] },
  ]) {
    const value = report()
    Object.assign(value.items[0], { state: 'partial', value: 7 }, corruption)
    assert.throws(() => project(value), invalid)
  }
  const overlapping = report()
  Object.assign(overlapping.items[0], {
    state: 'partial',
    value: 0,
    covered_seconds: 1800,
    native_slices: 3,
    missing_slices: 2,
    excluded_slices: 2,
    limitations: ['missing_native_value', 'overlapping_native_intervals', 'uncovered_bucket_time'],
  })
  assert.equal(project(overlapping).items[0].value, 0)
  const unavailable = report()
  Object.assign(unavailable.items[0], {
    state: 'partial',
    value: null,
    covered_seconds: 0,
    missing_slices: 2,
    limitations: ['missing_native_value', 'uncovered_bucket_time'],
  })
  assert.equal(project(unavailable).items[0].value, null)
})

function collection(statistics?: unknown): HourInvestigationResult {
  return {
    selection: selected,
    checked_at: '2026-10-18T11:00:00Z',
    native: {
      state: 'available',
      data: {
        traceId: 'e'.repeat(32),
        report: {
          checked_at: contextAt,
          source_association: 'unknown',
          interpretation: [],
          hour_statistics: statistics,
          comparison: {
            ...selected,
            hour_end: end,
            source_checked_at: sourceAt,
            metric: 'RequestAvgResponseTime',
            unit: 'seconds',
            resolution: 'hourly',
            continuity: 'unknown',
            selected: {
              start_at: start,
              end_at: end,
              value_seconds: 2.1,
              eligible: true,
              observed_at: sourceAt,
            },
          },
          logs: {
            checked_at: contextAt,
            from_time: start,
            to_time: end,
            result: { target: selected.source, complete: true, scanned: 0, logs: [] },
          },
        },
      },
    } as HourInvestigationResult['native'],
    metric: { state: 'not_selected', description: 'Not selected' },
    audit: { state: 'unavailable', description: 'Unavailable' },
  }
}

test('the actual hour projection admits the optional statistics without changing interval or event points', () => {
  const projected = buildHourEvidenceRows(collection(report()))
  assert.equal(projected.hour_statistics?.items[0].value, 0)
  assert.equal(projected.interval?.value_seconds, 2.1)
  assert.equal(projected.native_trace_id, 'e'.repeat(32))
  assert.deepEqual(projected.points, [])
  assert.doesNotMatch(JSON.stringify(projected), new RegExp(privateValue))
})

test('a corrupt or legacy-absent optional statistics section becomes unknown while verified average/log evidence survives', () => {
  const corrupt = report()
  corrupt.items[0].value = -1
  for (const statistics of [corrupt, undefined, null]) {
    const projected = buildHourEvidenceRows(collection(statistics))
    assert.equal(projected.hour_statistics, null)
    assert.equal(projected.interval?.value_seconds, 2.1)
    assert.equal(projected.native_trace_id, 'e'.repeat(32))
    assert.deepEqual(projected.points, [])
  }
})
