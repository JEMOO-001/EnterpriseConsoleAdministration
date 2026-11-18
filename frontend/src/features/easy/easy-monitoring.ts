import type { Evaluation } from '../../api/alerts.ts'
import type { CollectorJob, TraceSummary } from '../../api/operations-types.ts'
import type { HealthOverview, HealthStatus } from '../../api/types.ts'
import { healthToEasy, relativeTime, timeOfDay, type EasyStatus } from './easy-builders.ts'

/**
 * Live monitoring series. There is no stored health-check time series on the
 * backend — the health service keeps only the latest overview in memory — so
 * the response-time graphs are built from two real sources and nothing else:
 *
 * 1. Stored health jobs: `GET /api/jobs` returns portal_health jobs whose
 *    `result` is the full HealthOverview they measured, with per-probe
 *    `duration_ms` and `checked_at`. Those are genuine past measurements.
 * 2. Live checks: this page polls `GET /api/health/overview` every 30 s
 *    (the existing `useHealthOverview` poll) and appends each fresh overview.
 *    Points are kept in this tab's session storage so the line survives a
 *    reload while the tab is open.
 *
 * No point is ever invented: before two distinct checks exist there is no
 * line to draw, and the page says so instead of showing a made-up series.
 */

export interface ResponsePoint {
  /** ISO timestamp of the check (`checked_at`). */
  at: string
  portalMs: number | null
  sharingMs: number | null
  portal: HealthStatus
  sharing: HealthStatus
}

export const MONITORING_SERIES_LIMIT = 240
const STORAGE_KEY = 'easy-monitoring-series-v1'

function pickCheck(
  overview: HealthOverview,
  id: string,
  nameNeedle: string,
): HealthOverview['checks'][number] | undefined {
  return (
    overview.checks.find((check) => check.id === id) ??
    overview.checks.find((check) => check.name.toLowerCase().includes(nameNeedle)) ??
    overview.checks.find((check) => check.layer.toLowerCase().includes(nameNeedle))
  )
}

/** One measured point from a live or stored overview, or null when unusable. */
export function pointFromOverview(overview: HealthOverview | undefined): ResponsePoint | null {
  if (!overview) return null
  const portal = pickCheck(overview, 'portal', 'portal')
  const sharing = pickCheck(overview, 'sharing', 'sharing')
  if (!portal && !sharing) return null
  const at = Date.parse(overview.checked_at)
  if (!Number.isFinite(at)) return null
  return {
    at: overview.checked_at,
    portalMs: portal ? portal.duration_ms : null,
    sharingMs: sharing ? sharing.duration_ms : null,
    portal: portal ? portal.status : 'unknown',
    sharing: sharing ? sharing.status : 'unknown',
  }
}

/** Measured points from stored portal_health jobs, oldest first. */
export function pointsFromHealthJobs(jobs: CollectorJob[]): ResponsePoint[] {
  const points: ResponsePoint[] = []
  for (const job of jobs) {
    if (job.kind !== 'portal_health' || !job.result) continue
    const point = pointFromOverview(job.result)
    if (point) points.push(point)
  }
  return points.sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
}

/** Merge two point sets: de-duplicated by check time, oldest first, capped. */
export function mergePoints(
  existing: ResponsePoint[],
  incoming: ResponsePoint[],
  limit = MONITORING_SERIES_LIMIT,
): ResponsePoint[] {
  const byTime = new Map<string, ResponsePoint>()
  for (const point of [...existing, ...incoming]) {
    if (point && Number.isFinite(Date.parse(point.at))) byTime.set(point.at, point)
  }
  return [...byTime.values()].sort((a, b) => Date.parse(a.at) - Date.parse(b.at)).slice(-limit)
}

function isStoredPoint(value: unknown): value is ResponsePoint {
  if (typeof value !== 'object' || value === null) return false
  const point = value as Record<string, unknown>
  if (typeof point.at !== 'string' || !Number.isFinite(Date.parse(point.at))) return false
  if (point.portalMs !== null && typeof point.portalMs !== 'number') return false
  if (point.sharingMs !== null && typeof point.sharingMs !== 'number') return false
  return (
    ['healthy', 'degraded', 'down', 'unknown'].includes(point.portal as string) &&
    ['healthy', 'degraded', 'down', 'unknown'].includes(point.sharing as string)
  )
}

interface StoredPoints {
  points: ResponsePoint[]
  issue: string | null
}

/** Live points this tab already collected, with a visible reason if storage cannot be read. */
export function loadStoredPoints(): StoredPoints {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    if (!raw) return { points: [], issue: null }
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) {
      return { points: [], issue: 'The saved chart history had an unexpected format.' }
    }
    const valid = parsed.filter(isStoredPoint)
    return {
      points: mergePoints([], valid),
      issue: valid.length === parsed.length ? null : 'Some saved chart readings were invalid.',
    }
  } catch (failure) {
    return {
      points: [],
      issue:
        failure instanceof SyntaxError
          ? 'The saved chart history could not be parsed.'
          : 'The browser would not let the Console read its saved chart history.',
    }
  }
}

export function saveStoredPoints(points: ResponsePoint[]): string | null {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(points.slice(-MONITORING_SERIES_LIMIT)))
    return null
  } catch {
    return 'The browser could not save chart history. These live readings will be lost when the page reloads.'
  }
}

export interface SeriesSummary {
  count: number
  latestMs: number | null
  latestAt: string | null
  minMs: number | null
  maxMs: number | null
}

export function summarizeSeries(
  points: ResponsePoint[],
  key: 'portalMs' | 'sharingMs',
): SeriesSummary {
  const values = points
    .map((point) => point[key])
    .filter((value): value is number => typeof value === 'number' && Number.isFinite(value))
  const latest = [...points].reverse().find((point) => typeof point[key] === 'number')
  return {
    count: values.length,
    latestMs: latest ? (latest[key] as number) : null,
    latestAt: latest ? latest.at : null,
    minMs: values.length > 0 ? Math.min(...values) : null,
    maxMs: values.length > 0 ? Math.max(...values) : null,
  }
}

// --- Hand-rolled SVG line chart (no chart library in package.json) -------------

export interface ChartDot {
  x: number
  y: number
  at: string
  label: string
  status: EasyStatus
}

export interface ChartTick {
  x: number
  label: string
}

export interface ChartGridLine {
  y: number
  label: string
}

export interface LineChart {
  width: number
  height: number
  /** SVG path for the line; empty until two distinct check times exist. */
  path: string
  dots: ChartDot[]
  xTicks: ChartTick[]
  yTicks: ChartGridLine[]
  yMax: number
  pointCount: number
}

const CHART_WIDTH = 640
const CHART_HEIGHT = 180
const PAD_LEFT = 44
const PAD_RIGHT = 12
const PAD_TOP = 12
const PAD_BOTTOM = 26

function niceCeiling(max: number): number {
  if (max <= 0) return 100
  const steps = [50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000]
  for (const step of steps) if (max <= step) return step
  return Math.ceil(max / 100000) * 100000
}

/**
 * Pure SVG geometry for one response-time series. `key` picks the probe.
 * Times are real check times; the x-axis is labelled with the time of day.
 * A single point renders as one dot with no line — a line needs two checks.
 */
export function buildLineChart(
  points: ResponsePoint[],
  key: 'portalMs' | 'sharingMs',
  width = CHART_WIDTH,
  height = CHART_HEIGHT,
): LineChart {
  const usable = points.filter(
    (point) => typeof point[key] === 'number' && Number.isFinite(Date.parse(point.at)),
  )
  const yMax = niceCeiling(Math.max(0, ...usable.map((point) => point[key] as number)))
  const innerWidth = width - PAD_LEFT - PAD_RIGHT
  const innerHeight = height - PAD_TOP - PAD_BOTTOM
  const yTicks: ChartGridLine[] = [0, 0.25, 0.5, 0.75, 1].map((fraction) => ({
    y: PAD_TOP + innerHeight * (1 - fraction),
    label: `${Math.round(yMax * fraction)} ms`,
  }))
  if (usable.length === 0) {
    return { width, height, path: '', dots: [], xTicks: [], yTicks, yMax, pointCount: 0 }
  }
  const times = usable.map((point) => Date.parse(point.at))
  const start = Math.min(...times)
  const end = Math.max(...times)
  const span = Math.max(end - start, 1)
  const xFor = (at: string) => PAD_LEFT + ((Date.parse(at) - start) / span) * innerWidth
  const yFor = (ms: number) => PAD_TOP + innerHeight * (1 - ms / yMax)
  const probeName = key === 'portalMs' ? 'Portal' : 'Sharing API'
  const dots: ChartDot[] = usable.map((point) => {
    const ms = point[key] as number
    const status = healthToEasy(key === 'portalMs' ? point.portal : point.sharing)
    return {
      x: xFor(point.at),
      y: yFor(ms),
      at: point.at,
      label: `${probeName} ${timeOfDay(point.at)} · ${ms} ms · ${status}`,
      status,
    }
  })
  const path =
    usable.length < 2 || start === end
      ? ''
      : dots
          .map((dot, index) => `${index === 0 ? 'M' : 'L'}${dot.x.toFixed(1)},${dot.y.toFixed(1)}`)
          .join(' ')
  const tickCount = Math.min(5, usable.length)
  const xTicks: ChartTick[] = Array.from({ length: tickCount }, (_, index) => {
    const point = usable[Math.round((index * (usable.length - 1)) / Math.max(tickCount - 1, 1))]
    return { x: xFor(point.at), label: timeOfDay(point.at) }
  })
  return { width, height, path, dots, xTicks, yTicks, yMax, pointCount: usable.length }
}

// --- Check history + recent failures (stored evaluations, traces, overview) ---

export interface CheckHistoryEntry {
  id: string
  at: string
  probe: string
  outcome: Evaluation['outcome']
  detail: string
}

export function buildCheckHistory(evaluations: Evaluation[], limit = 10): CheckHistoryEntry[] {
  return [...evaluations]
    .sort((a, b) => Date.parse(b.evaluated_at) - Date.parse(a.evaluated_at))
    .slice(0, limit)
    .map((evaluation) => {
      const states = evaluation.evidence.observations.map((observation) => observation.state)
      const down = states.filter((state) => state === 'down').length
      return {
        id: evaluation.id,
        at: evaluation.evaluated_at,
        probe: evaluation.probe === 'portal' ? 'Portal' : 'Sharing API',
        outcome: evaluation.outcome,
        detail:
          evaluation.evidence.observations.length === 0
            ? 'No probe observations were kept for this evaluation.'
            : down > 0
              ? `${down} of ${states.length} observations down (${states.join(', ')})`
              : `${states.length} observations: ${states.join(', ')}`,
      }
    })
}

export interface FailureEntry {
  id: string
  at: string
  title: string
  detail: string
}

export function buildRecentFailures(
  overview: HealthOverview | undefined,
  evaluations: Evaluation[],
  traces: TraceSummary[],
  limit = 8,
): FailureEntry[] {
  const failures: FailureEntry[] = []
  if (overview) {
    for (const check of overview.checks) {
      if (check.status === 'healthy') continue
      failures.push({
        id: `check-${check.id}`,
        at: check.checked_at,
        title: `${check.name} is ${check.status}`,
        detail: check.message || 'No message was recorded for this check.',
      })
    }
  }
  for (const evaluation of evaluations) {
    if (evaluation.outcome !== 'opened') continue
    failures.push({
      id: `alert-${evaluation.id}`,
      at: evaluation.evaluated_at,
      title: `Alert opened for the ${evaluation.probe === 'portal' ? 'Portal' : 'Sharing API'} check`,
      detail: `The check was down repeatedly, so an alert opened${evaluation.active_since ? ` (active since ${relativeTime(evaluation.active_since)})` : ''}.`,
    })
  }
  for (const trace of traces) {
    if (trace.status === 'succeeded' || trace.status === 'running') continue
    failures.push({
      id: `trace-${trace.id}`,
      at: trace.started_at,
      title: `Health check run ${trace.status}`,
      detail: trace.summary || 'A Portal health collector run did not finish cleanly.',
    })
  }
  return failures.sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, limit)
}
