import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import {
  buildCheckHistory,
  buildLineChart,
  buildRecentFailures,
  loadStoredPoints,
  mergePoints,
  pointFromOverview,
  pointsFromHealthJobs,
  saveStoredPoints,
  summarizeSeries,
  type ResponsePoint,
} from '../src/features/easy/easy-monitoring.ts'
import type { Evaluation } from '../src/api/alerts.ts'
import type { CollectorJob } from '../src/api/operations-types.ts'
import type { HealthOverview } from '../src/api/types.ts'

function overview(checkedAt: string, portalMs: number, sharingMs: number): HealthOverview {
  return {
    trace_id: 't',
    checked_at: checkedAt,
    refresh_available_at: checkedAt,
    status: 'healthy',
    portal_url: 'https://portal.example.com/portal',
    expected_arcgis_version: '11.4',
    target_os: 'Windows',
    cache_seconds: 30,
    checks: [
      {
        id: 'portal',
        name: 'Portal health endpoint',
        layer: 'Platform',
        endpoint: '/portal/sharing/rest/info',
        status: 'healthy',
        checked_at: checkedAt,
        duration_ms: portalMs,
        http_status: 200,
        error_class: null,
        message: 'OK',
        next_step: null,
      },
      {
        id: 'sharing',
        name: 'Sharing API',
        layer: 'Platform',
        endpoint: '/portal/sharing/rest/content/items',
        status: 'healthy',
        checked_at: checkedAt,
        duration_ms: sharingMs,
        http_status: 200,
        error_class: null,
        message: 'OK',
        next_step: null,
      },
    ],
    scope: 'test',
    read_only: true,
  }
}

function point(at: string, portalMs: number, sharingMs: number): ResponsePoint {
  return { at, portalMs, sharingMs, portal: 'healthy', sharing: 'healthy' }
}

function healthJob(result: HealthOverview | null): CollectorJob {
  return {
    id: 'a'.repeat(32),
    actor: 'portal.admin',
    status: 'succeeded',
    created_at: result?.checked_at ?? '2026-11-16T10:00:00.000Z',
    started_at: result?.checked_at ?? null,
    finished_at: result?.checked_at ?? null,
    trace_id: null,
    schedule_id: null,
    attempt: 1,
    cancel_requested: false,
    message: 'ok',
    kind: 'portal_health',
    result,
  }
}

function evaluation(overrides: Partial<Evaluation>): Evaluation {
  return {
    id: 'b'.repeat(32),
    probe: 'portal',
    revision: 1,
    evaluated_at: '2026-11-16T10:00:00.000Z',
    evidence: { anchor_id: 'c'.repeat(32), observations: [], decision: 'healthy' },
    outcome: 'unchanged',
    inbox: false,
    alert_id: null,
    active_alert: null,
    active_since: null,
    ...overrides,
  }
}

describe('pointFromOverview', () => {
  it('reads both probe durations from one overview', () => {
    const result = pointFromOverview(overview('2026-11-16T10:00:00.000Z', 120, 76))
    assert.equal(result?.portalMs, 120)
    assert.equal(result?.sharingMs, 76)
    assert.equal(result?.at, '2026-11-16T10:00:00.000Z')
  })

  it('returns null without an overview or a usable time', () => {
    assert.equal(pointFromOverview(undefined), null)
    assert.equal(pointFromOverview(overview('not-a-time', 1, 2)), null)
  })
})

describe('pointsFromHealthJobs', () => {
  it('keeps only portal_health jobs with a stored result, oldest first', () => {
    const inventory = {
      ...healthJob(null),
      kind: 'enterprise_inventory' as const,
      result: null,
    }
    const points = pointsFromHealthJobs([
      healthJob(overview('2026-11-16T10:30:00.000Z', 130, 80)),
      inventory,
      healthJob(null),
      healthJob(overview('2026-11-16T10:00:00.000Z', 120, 76)),
    ])
    assert.equal(points.length, 2)
    assert.equal(points[0].at, '2026-11-16T10:00:00.000Z')
    assert.equal(points[1].portalMs, 130)
  })
})

describe('mergePoints', () => {
  it('de-duplicates by check time and sorts oldest first', () => {
    const merged = mergePoints(
      [point('2026-11-16T10:00:00.000Z', 120, 76)],
      [point('2026-11-16T10:00:00.000Z', 125, 76), point('2026-11-16T10:30:00.000Z', 130, 80)],
    )
    assert.equal(merged.length, 2)
    assert.equal(merged[0].portalMs, 125)
    assert.equal(merged[1].at, '2026-11-16T10:30:00.000Z')
  })

  it('caps the series at the limit, keeping the newest checks', () => {
    const points = Array.from({ length: 5 }, (_, index) =>
      point(`2026-11-16T10:0${index}:00.000Z`, 100 + index, 70),
    )
    assert.equal(mergePoints([], points, 3).length, 3)
    assert.equal(mergePoints([], points, 3)[0].portalMs, 102)
  })
})

describe('session storage round-trip', () => {
  it('keeps live points across a reload and ignores bad stored data', () => {
    const store = new Map<string, string>()
    Object.defineProperty(globalThis, 'sessionStorage', {
      configurable: true,
      value: {
        getItem: (key: string) => store.get(key) ?? null,
        setItem: (key: string, value: string) => {
          store.set(key, value)
        },
      },
    })
    try {
      saveStoredPoints([point('2026-11-16T10:00:00.000Z', 120, 76)])
      assert.equal(loadStoredPoints().points.length, 1)
      assert.equal(loadStoredPoints().points[0].portalMs, 120)
      store.set('easy-monitoring-series-v1', 'not json')
      assert.deepEqual(loadStoredPoints().points, [])
      assert.match(loadStoredPoints().issue ?? '', /could not be parsed/)
    } finally {
      // @ts-expect-error test cleanup: remove the fake storage again
      delete globalThis.sessionStorage
    }
  })
})

describe('summarizeSeries', () => {
  it('reports latest, slowest and fastest from real points', () => {
    const summary = summarizeSeries(
      [
        point('2026-11-16T10:00:00.000Z', 120, 76),
        point('2026-11-16T10:30:00.000Z', 200, 90),
        point('2026-11-16T11:00:00.000Z', 90, 60),
      ],
      'portalMs',
    )
    assert.equal(summary.count, 3)
    assert.equal(summary.latestMs, 90)
    assert.equal(summary.maxMs, 200)
    assert.equal(summary.minMs, 90)
  })

  it('reports nulls for an empty series instead of inventing values', () => {
    const summary = summarizeSeries([], 'portalMs')
    assert.equal(summary.count, 0)
    assert.equal(summary.latestMs, null)
    assert.equal(summary.maxMs, null)
  })
})

describe('buildLineChart', () => {
  it('draws a line with time labels from two or more real checks', () => {
    const chart = buildLineChart(
      [
        point('2026-11-16T10:00:00.000Z', 120, 76),
        point('2026-11-16T10:30:00.000Z', 200, 90),
        point('2026-11-16T11:00:00.000Z', 90, 60),
      ],
      'portalMs',
    )
    assert.equal(chart.pointCount, 3)
    assert.match(chart.path, /^M[\d.,L ]+$/)
    assert.equal(chart.dots.length, 3)
    assert.equal(chart.xTicks.length, 3)
    assert.equal(chart.yTicks.length, 5)
    assert.equal(chart.yTicks[0].label, '0 ms')
  })

  it('draws one dot and no line for a single check', () => {
    const chart = buildLineChart([point('2026-11-16T10:00:00.000Z', 120, 76)], 'portalMs')
    assert.equal(chart.pointCount, 1)
    assert.equal(chart.path, '')
    assert.equal(chart.dots.length, 1)
  })

  it('draws nothing for an empty series', () => {
    const chart = buildLineChart([], 'sharingMs')
    assert.equal(chart.pointCount, 0)
    assert.equal(chart.path, '')
    assert.deepEqual(chart.dots, [])
  })
})

describe('buildCheckHistory', () => {
  it('lists evaluations newest first with the observed states', () => {
    const history = buildCheckHistory([
      evaluation({
        evaluated_at: '2026-11-16T10:00:00.000Z',
        outcome: 'opened',
        evidence: {
          anchor_id: 'c'.repeat(32),
          observations: [
            {
              job_id: 'd'.repeat(32),
              trace_id: null,
              finished_at: '2026-11-16T10:00:00.000Z',
              observed_at: null,
              state: 'down',
            },
            {
              job_id: 'd'.repeat(32),
              trace_id: null,
              finished_at: '2026-11-16T10:00:00.000Z',
              observed_at: null,
              state: 'down',
            },
          ],
          decision: 'down',
        },
      }),
      evaluation({ evaluated_at: '2026-11-16T11:00:00.000Z', outcome: 'recovered' }),
    ])
    assert.equal(history.length, 2)
    assert.equal(history[0].outcome, 'recovered')
    assert.match(history[1].detail, /2 of 2 observations down/)
  })
})

describe('buildRecentFailures', () => {
  it('collects down checks, opened alerts and failed runs, newest first', () => {
    const down = overview('2026-11-16T10:00:00.000Z', 120, 76)
    down.checks[0].status = 'down'
    down.checks[0].message = 'Portal did not respond.'
    const failures = buildRecentFailures(
      down,
      [evaluation({ evaluated_at: '2026-11-16T09:00:00.000Z', outcome: 'opened' })],
      [
        {
          id: 'e'.repeat(32),
          operation: 'jobs.portal_health',
          actor: 'portal.admin',
          status: 'failed',
          started_at: '2026-11-16T08:00:00.000Z',
          finished_at: '2026-11-16T08:01:00.000Z',
          duration_ms: 1000,
          step_count: 2,
          summary: 'Health run failed.',
          job_id: null,
        },
      ],
    )
    assert.equal(failures.length, 3)
    assert.equal(failures[0].title, 'Portal health endpoint is down')
    assert.equal(failures[1].title, 'Alert opened for the Portal check')
    assert.match(failures[2].title, /failed/)
  })

  it('is empty when everything is healthy', () => {
    assert.deepEqual(buildRecentFailures(overview('2026-11-16T10:00:00.000Z', 120, 76), [], []), [])
  })
})
