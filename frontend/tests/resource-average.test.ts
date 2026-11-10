import assert from 'node:assert/strict'
import { test } from 'node:test'
import { hourStatisticDefinitions } from '../src/api/hour-statistics.ts'
import { projectResourceAverage } from '../src/api/resource-average.ts'
import { projectResourceHour } from '../src/api/resource-table.ts'
import {
  rankResourceRows,
  resourceMetricEvidence,
} from '../src/features/monitoring/resource-table-rows.ts'

const hour = '2026-10-18T09:00:00Z'
const end = '2026-10-18T10:00:00Z'
const checked = '2026-10-19T10:00:00.000002Z'
const now = Date.parse('2026-10-19T12:00:00Z')
const selected = { source: 'server-one', report_ref: `report-${'a'.repeat(16)}`, hour_start: hour }
function average(value = 3.8) {
  return {
    metric: 'RequestAvgResponseTime',
    unit: 'seconds',
    aggregation: 'request_weighted_mean',
    start_at: hour,
    end_at: end,
    observed_at: '2026-10-19T10:00:00.000001Z' as string | null,
    value_seconds: value as number | null,
    eligible: true,
    reason: 'eligible',
    raw: 'synthetic-private-payload',
  }
}
function report() {
  const resource = `resource-${'b'.repeat(16)}`
  return {
    ...selected,
    hour_end: end,
    source_checked_at: '2026-10-19T10:00:00Z',
    checked_at: checked,
    native_report_complete: true,
    visibility_changed: false,
    coverage: 'not_established',
    ranking_scope: 'returned_currently_visible_resources',
    continuity: 'unknown',
    rows: [
      {
        resource_ref: resource,
        average_visible: true,
        average: average(),
        statistics: {
          ...selected,
          resource_ref: resource,
          hour_end: end,
          source_checked_at: '2026-10-19T10:00:00Z',
          checked_at: checked,
          continuity: 'unknown',
          items: hourStatisticDefinitions.map((definition) => ({
            ...definition,
            state: 'not_currently_visible',
            value: null,
            covered_seconds: null,
            native_slices: null,
            missing_slices: null,
            excluded_slices: null,
            limitations: [],
            observed_at: null,
          })),
        },
      },
    ],
  }
}

test('average-only resources preserve retained weighted values and genuine zero without private fields', () => {
  for (const value of [0, 3.8]) {
    const body = report()
    body.rows[0].average = average(value)
    const projected = projectResourceHour(body, selected, now)
    assert.equal(projected.rows[0].average?.value_seconds, value)
    assert.equal(
      resourceMetricEvidence(projected.rows[0], 'RequestAvgResponseTime').state,
      'complete',
    )
    assert.ok(
      projected.rows[0].statistics.items.every((item) => item.state === 'not_currently_visible'),
    )
    assert.doesNotMatch(JSON.stringify(projected), /synthetic-private|raw/)
  }
})

test('average projection refuses inconsistent claims, invalid times and fabricated observations', () => {
  for (const patch of [
    { metric: 'RequestCount' },
    { unit: 'milliseconds' },
    { aggregation: 'mean' },
    { eligible: 1 },
    { reason: 'denied' },
    { reason: 'incomplete_hour' },
    { value_seconds: null },
    { value_seconds: '3.8' },
    { value_seconds: -1 },
    { value_seconds: Number.NaN },
    { value_seconds: Infinity },
    { value_seconds: 10 ** 15 + 1 },
    { observed_at: null },
    { observed_at: '2026-10-19T10:00:00.000003Z' },
    { observed_at: '2026-10-18T09:59:59.999999Z' },
    { start_at: '2026-10-18T09:00:00.000001Z' },
    { end_at: '2026-10-18T10:00:00.000001Z' },
    { end_at: '2026-02-30T10:00:00Z' },
    { start_at: '2026-10-18T12:00:00+03:00' },
    { eligible: false, reason: 'invalid_value', value_seconds: null },
    { eligible: false, reason: 'not_retained', value_seconds: null },
    { eligible: false, reason: 'eligible', value_seconds: null, observed_at: null },
  ])
    assert.throws(() => projectResourceAverage({ ...average(), ...patch }, hour, checked))
  assert.throws(() => projectResourceAverage(average(), hour, '2026-10-18T09:59:59Z'))
})

test('unknown averages remain unknown; only incomplete evidence may retain its bounded observation', () => {
  assert.equal(projectResourceAverage(null, hour, checked), null)
  assert.equal(projectResourceAverage(undefined, hour, checked), null)
  for (const reason of [
    'not_retained',
    'invalid_retained_evidence',
    'invalid_interval',
    'invalid_capture_time',
    'invalid_value',
    'unverified_unit',
  ]) {
    const projected = projectResourceAverage(
      { ...average(), eligible: false, reason, value_seconds: null, observed_at: null },
      hour,
      checked,
    )
    assert.equal(projected?.value_seconds, null)
    assert.equal(projected?.observed_at, null)
  }
  const partial = projectResourceAverage(
    { ...average(), eligible: false, reason: 'incomplete_hour', value_seconds: null },
    hour,
    checked,
  )
  assert.equal(partial?.observed_at, average().observed_at)
  const legacy = report()
  Reflect.deleteProperty(legacy.rows[0], 'average')
  const row = projectResourceHour(legacy, selected, now).rows[0]
  assert.equal(row.average, null)
  assert.equal(resourceMetricEvidence(row, 'RequestAvgResponseTime').value, null)
  assert.equal(resourceMetricEvidence(row, 'RequestAvgResponseTime').state, 'not_retained')
})

test('hidden average metadata is refused and average pairs share the forty-pair cap', () => {
  const body = report()
  body.rows[0].average_visible = false
  assert.throws(() => projectResourceHour(body, selected, now))
  const base = report()
  const rows = Array.from({ length: 40 }, (_, index) => {
    const row = structuredClone(base.rows[0])
    row.resource_ref = `resource-${index.toString(16).padStart(16, '0')}`
    row.statistics.resource_ref = row.resource_ref
    return row
  })
  assert.equal(projectResourceHour({ ...base, rows }, selected, now).rows.length, 40)
  const extra = structuredClone(rows[0])
  extra.resource_ref = `resource-${'c'.repeat(16)}`
  extra.statistics.resource_ref = extra.resource_ref
  assert.throws(() => projectResourceHour({ ...base, rows: [...rows, extra] }, selected, now))
  Object.assign(rows[0].statistics.items[0], {
    state: 'complete',
    value: 0,
    covered_seconds: 3600,
    native_slices: 2,
    missing_slices: 0,
    excluded_slices: 0,
    observed_at: average().observed_at,
  })
  assert.throws(() => projectResourceHour({ ...base, rows }, selected, now))
})

test('slowest ranking uses complete weighted values with stable ties, retains zero and excludes incomplete values', () => {
  const base = report()
  const rows = Array.from({ length: 14 }, (_, index) => {
    const row = structuredClone(base.rows[0])
    row.resource_ref = `resource-${index.toString(16).padStart(16, '0')}`
    row.statistics.resource_ref = row.resource_ref
    row.average = average(index === 0 ? 0 : index === 2 ? 1 : index)
    if (index >= 12)
      Object.assign(row.average, {
        value_seconds: null,
        eligible: false,
        reason: index === 12 ? 'incomplete_hour' : 'invalid_value',
        observed_at: index === 12 ? average().observed_at : null,
      })
    return row
  })
  const projected = projectResourceHour({ ...base, rows }, selected, now)
  const before = JSON.stringify(projected)
  const ranked = rankResourceRows([...projected.rows].reverse(), 'RequestAvgResponseTime')
  assert.deepEqual(
    ranked.slice(0, 3).map((item) => item.statistic.value),
    [11, 10, 9],
  )
  assert.deepEqual(
    ranked.slice(9, 12).map((item) => [item.row.resource_ref.slice(-1), item.statistic.value]),
    [
      ['1', 1],
      ['2', 1],
      ['0', 0],
    ],
  )
  assert.deepEqual(
    ranked.slice(12).map((item) => [item.rank, item.statistic.value]),
    [
      [null, null],
      [null, null],
    ],
  )
  assert.equal(ranked.filter((item) => item.rank !== null).slice(0, 10).length, 10)
  assert.equal(JSON.stringify(projected), before)
})
