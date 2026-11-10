import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  buildHourTimeline,
  emptyHourTimelineMessage,
  hourAverageLabel,
  hourTimelineLanes,
  selectHourTimelinePoints,
  timelineSlotLabel,
} from '../src/features/monitoring/hour-timeline.ts'
import type {
  HourEvidencePoint,
  HourEvidenceRows,
} from '../src/features/monitoring/hour-evidence-rows.ts'

const start = '2026-10-17T09:00:00.000Z'
const end = '2026-10-17T10:00:00.000Z'
const allLanes = hourTimelineLanes.map((lane) => lane.key)

function log(at: string, id: string): HourEvidencePoint {
  return {
    id,
    lane: 'server_log',
    at,
    axis: 'native_event_time',
    source: 'server-one',
    level: 'WARNING',
    code: 0,
    elapsed_ms: 0,
  }
}

function capture(at: string, id: string): HourEvidencePoint {
  return {
    id,
    lane: 'metric_capture',
    at,
    axis: 'console_capture_time',
    source: 'database-one',
    kind: 'database',
    sampled_at: '2026-10-17T08:59:59.999999Z',
    sample_outside_hour: true,
    availability: 'partial',
    source_complete: false,
    cpu_percent: null,
    database_values: [
      { name: 'sessions', exact_value: '0', unit: 'count', kind: 'gauge' },
      {
        name: 'transactions',
        exact_value: '9223372036854775807',
        unit: 'count',
        kind: 'counter',
      },
    ],
  }
}

function action(at: string, id: string): HourEvidencePoint {
  return {
    id,
    lane: 'console_audit',
    at,
    axis: 'console_recorded_time',
    source: 'different-server',
    stage: 'unknown',
    action_path: `/monitoring/logs?source=different-server&action=${'a'.repeat(32)}`,
  }
}

function rows(points: HourEvidencePoint[] = []): HourEvidenceRows {
  return {
    hour_start: start,
    hour_end: end,
    checked_at: '2026-10-18T09:00:00Z',
    baseline_since: null,
    boundary_basis: 'not_supplied',
    interval: {
      start_at: start,
      end_at: end,
      value_seconds: 0,
      eligible: true,
      retained_at: '2026-10-17T10:10:00Z',
    },
    points,
    gaps: [{ section: 'native', description: 'Partial Server read; coverage unknown.' }],
    native_trace_id: 'b'.repeat(32),
    native_logs_scanned: points.filter((point) => point.lane === 'server_log').length,
    native_logs_partial: true,
    audit_truncated: false,
    read_times: { native: null, metric: null, audit: null },
  }
}

test('five-minute ranges are half-open at microsecond edges and preserve original UTC text', () => {
  const evidence = rows([
    log('2026-10-17T09:00:00.000000Z', 'first'),
    log('2026-10-17T09:04:59.999999+00:00', 'before'),
    log('2026-10-17T09:05:00.000000-00:00', 'edge'),
    log('2026-10-17T09:59:59.999999Z', 'last'),
  ])
  const timeline = buildHourTimeline(evidence)
  assert.equal(timeline.slots.length, 12)
  assert.equal(timeline.slots[0].start, start)
  assert.equal(timeline.slots[11].end, end)
  assert.equal(timeline.slots[0].counts.server_log, 2)
  assert.equal(timeline.slots[1].counts.server_log, 1)
  assert.equal(timeline.slots[11].counts.server_log, 1)
  assert.deepEqual(selectHourTimelinePoints(evidence, allLanes, 0), evidence.points.slice(0, 2))
  assert.equal(selectHourTimelinePoints(evidence, allLanes, 1)[0], evidence.points[2])
  assert.equal(selectHourTimelinePoints(evidence, allLanes, 11)[0].at, evidence.points[3].at)
  assert.equal(timelineSlotLabel(timeline.slots[0]), '09:00–09:05 UTC')
})

test('capture and audit lanes keep their own axes even with an outside-hour native sample', () => {
  const evidence = rows([
    log('2026-10-17T09:24:59.999999Z', 'log'),
    capture('2026-10-17T09:25:00.000001Z', 'capture'),
    action('2026-10-17T09:25:00.000002Z', 'action'),
  ])
  const timeline = buildHourTimeline(evidence)
  assert.deepEqual(timeline.slots[5].counts, {
    server_log: 0,
    metric_capture: 1,
    console_audit: 1,
  })
  assert.deepEqual(selectHourTimelinePoints(evidence, allLanes, 5), evidence.points.slice(1))
  const selected = selectHourTimelinePoints(evidence, ['metric_capture'], 5)[0]
  assert.ok(selected.lane === 'metric_capture')
  assert.equal(selected.sampled_at, '2026-10-17T08:59:59.999999Z')
  assert.equal(selected.sample_outside_hour, true)
  assert.equal(selected.database_values[0].exact_value, '0')
  assert.equal(selected.database_values[1].exact_value, '9223372036854775807')
  const recorded = selectHourTimelinePoints(evidence, ['console_audit'], 5)[0]
  assert.ok(recorded.lane === 'console_audit')
  assert.equal(recorded.stage, 'unknown')
  assert.equal(recorded.source, 'different-server')
})

test('lane filters and whole-hour selection preserve supplied ordering and exact values without mutation', () => {
  const evidence = rows([
    capture('2026-10-17T09:05:00.000001Z', 'capture'),
    log('2026-10-17T09:05:00.000002Z', 'log'),
    action('2026-10-17T09:05:00.000002+00:00', 'action'),
    log('2026-10-17T09:10:00Z', 'later'),
  ])
  const original = structuredClone(evidence)
  assert.deepEqual(selectHourTimelinePoints(evidence, [], null), [])
  assert.deepEqual(selectHourTimelinePoints(evidence, ['server_log'], 1), [evidence.points[1]])
  assert.deepEqual(selectHourTimelinePoints(evidence, allLanes, 1), evidence.points.slice(0, 3))
  assert.deepEqual(selectHourTimelinePoints(evidence, allLanes, null), evidence.points)
  buildHourTimeline(evidence)
  assert.deepEqual(evidence, original)
  assert.equal(evidence.interval?.value_seconds, 0)
  assert.equal(evidence.gaps.length, 1)
})

test('UTC midnight rollover and the final microsecond stay inside the correct day-spanning hour', () => {
  const evidence = rows([log('2026-10-31T23:59:59.999999Z', 'last')])
  evidence.hour_start = '2026-10-31T23:00:00Z'
  evidence.hour_end = '2026-11-01T00:00:00Z'
  evidence.interval = null
  const timeline = buildHourTimeline(evidence)
  assert.equal(timeline.slots[11].end, '2026-11-01T00:00:00.000Z')
  assert.equal(timelineSlotLabel(timeline.slots[11]), '23:55–00:00 UTC')
  assert.equal(timeline.slots[11].counts.server_log, 1)
})

test('missing interval and empty lanes do not create points, measurements or coverage claims', () => {
  const evidence = rows()
  evidence.interval = null
  evidence.gaps.push({ section: 'metric', description: 'No metric source selected.' })
  const original = structuredClone(evidence)
  assert.deepEqual(buildHourTimeline(evidence).counts, {
    server_log: 0,
    metric_capture: 0,
    console_audit: 0,
  })
  assert.deepEqual(selectHourTimelinePoints(evidence, allLanes, null), [])
  assert.deepEqual(evidence, original)
})

test('an unverified average differs from an ineligible interval while an observed zero remains zero', () => {
  const interval = rows().interval!
  assert.equal(hourAverageLabel(null), 'Average not verified')
  assert.equal(
    hourAverageLabel({ ...interval, eligible: false, value_seconds: null }),
    'No eligible retained average',
  )
  assert.equal(hourAverageLabel(interval), '0 s')
  assert.equal(hourAverageLabel({ ...interval, value_seconds: 0.25 }), '0.25 s')
})

test('empty-state guidance distinguishes no evidence, hidden types, empty types and an empty window', () => {
  const empty = rows()
  const recorded = rows([log(start, 'one')])
  assert.equal(
    emptyHourTimelineMessage(empty, [], null),
    'No verified reported-time records were returned. Evidence coverage remains unknown.',
  )
  assert.equal(
    emptyHourTimelineMessage(empty, allLanes, 0),
    emptyHourTimelineMessage(empty, [], null),
  )
  assert.equal(
    emptyHourTimelineMessage(recorded, [], null),
    'All evidence types are hidden. Enable a type above to browse its returned records.',
  )
  assert.equal(
    emptyHourTimelineMessage(recorded, ['metric_capture'], null),
    'The enabled evidence types returned no records for this hour. Enable another type. Missing records do not establish normal operation.',
  )
  assert.equal(
    emptyHourTimelineMessage(recorded, allLanes, 1),
    'No returned records match this window. Try another marked window or show the whole hour. Missing records do not establish normal operation.',
  )
})

test('maximum returned lane counts remain exact without expanding the twelve-slot chart', () => {
  const evidence = rows([
    ...Array.from({ length: 600 }, (_, index) => log(start, `log:${index}`)),
    ...Array.from({ length: 80 }, (_, index) => capture(start, `capture:${index}`)),
    ...Array.from({ length: 200 }, (_, index) => action(start, `action:${index}`)),
  ])
  const timeline = buildHourTimeline(evidence)
  assert.equal(timeline.slots.length, 12)
  assert.deepEqual(timeline.slots[0].counts, {
    server_log: 600,
    metric_capture: 80,
    console_audit: 200,
  })
  assert.equal(selectHourTimelinePoints(evidence, allLanes, 0).length, 880)
  assert.equal(selectHourTimelinePoints(evidence, allLanes, 1).length, 0)
})
