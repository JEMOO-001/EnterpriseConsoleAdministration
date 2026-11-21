import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { alertsApi } from '../../api/alerts'
import { operationsApi } from '../../api/operations'
import type { CollectorJob } from '../../api/operations-types'
import { useConsoleSession } from '../auth/session-context'
import { HealthRefreshAction } from './HealthRefreshAction'
import { useHealthOverview } from './useHealthOverview'
import { useHealthRefresh } from './useHealthRefresh'
import { endpointHost, healthToEasy, relativeTime, timeOfDay } from './easy-builders'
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
  type LineChart,
  type ResponsePoint,
} from './easy-monitoring'
import { EmptyState, StatusPill } from './easy-kit'

const HEALTH_JOB_PAGES = 3
const DOT_FILL: Record<string, string> = {
  ok: '#16A34A',
  // A degraded check maps to Not checked (see healthToEasy); its dot is grey,
  // the same as any other Not checked point — there is no fourth state.
  check: '#94A3B8',
  broken: '#DC2626',
  unknown: '#94A3B8',
}

async function fetchHealthJobs(signal: AbortSignal): Promise<CollectorJob[]> {
  const jobs: CollectorJob[] = []
  let start = 1
  for (let page = 0; page < HEALTH_JOB_PAGES; page += 1) {
    const params = new URLSearchParams({ start: String(start), num: '20' })
    const result = await operationsApi.jobs(params, signal)
    jobs.push(...result.jobs)
    if (!result.next_start || result.next_start <= start) break
    start = result.next_start
  }
  return jobs
}

function ResponseChart({
  title,
  detail,
  chart,
  summary,
  accent,
}: {
  title: string
  detail: string
  chart: LineChart
  summary: ReturnType<typeof summarizeSeries>
  accent: string
}) {
  return (
    <section className="easy-card easy-chart-card" aria-label={title}>
      <div className="easy-card-head">
        <h2>{title}</h2>
        <StatusPill
          status={summary.latestMs === null ? 'unknown' : 'ok'}
          label={
            summary.latestMs === null ? '○  No checks yet' : `●  Latest ${summary.latestMs} ms`
          }
        />
      </div>
      <p className="easy-muted">{detail}</p>
      {chart.pointCount < 2 ? (
        <p className="easy-muted" role="status">
          {chart.pointCount === 0
            ? 'No response-time checks recorded yet. The line starts with the next check — nothing is shown until a real check exists.'
            : `Only 1 check so far (${summary.latestMs} ms at ${summary.latestAt ? timeOfDay(summary.latestAt) : ''}). A line needs at least 2 checks; it grows as checks run.`}
        </p>
      ) : (
        <svg
          className="easy-chart"
          viewBox={`0 0 ${chart.width} ${chart.height}`}
          width="100%"
          role="img"
          aria-label={`${title}: ${chart.pointCount} checks, latest ${summary.latestMs} ms, slowest ${summary.maxMs} ms`}
        >
          {chart.yTicks.map((tick) => (
            <g key={tick.label}>
              <line
                x1="44"
                x2={chart.width - 12}
                y1={tick.y}
                y2={tick.y}
                stroke="#E2E8F0"
                strokeWidth="1"
              />
              <text x="38" y={tick.y + 4} textAnchor="end" fontSize="10" fill="#64748B">
                {tick.label}
              </text>
            </g>
          ))}
          {chart.path ? <path d={chart.path} fill="none" stroke={accent} strokeWidth="2" /> : null}
          {chart.dots.map((dot) => (
            <circle
              key={`${dot.at}-${dot.label}`}
              cx={dot.x}
              cy={dot.y}
              r="4"
              fill={DOT_FILL[dot.status]}
            >
              <title>{dot.label}</title>
            </circle>
          ))}
          {chart.xTicks.map((tick) => (
            <text
              key={`${tick.x}-${tick.label}`}
              x={tick.x}
              y={chart.height - 8}
              textAnchor="middle"
              fontSize="10"
              fill="#64748B"
            >
              {tick.label}
            </text>
          ))}
        </svg>
      )}
      {summary.count > 0 ? (
        <p className="easy-muted">
          {summary.count} {summary.count === 1 ? 'check' : 'checks'} · slowest {summary.maxMs} ms ·
          fastest {summary.minMs} ms
          {summary.latestAt ? ` · latest ${relativeTime(summary.latestAt)}` : ''}
        </p>
      ) : null}
    </section>
  )
}

export function EasyMonitoringPage() {
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated'
  const health = useHealthOverview()
  const refresh = useHealthRefresh(health.data?.refresh_available_at)

  const jobs = useQuery({
    queryKey: ['easy-monitoring-health-jobs', session.status?.context_id],
    queryFn: ({ signal }) => fetchHealthJobs(signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const alertHistory = useQuery({
    queryKey: ['easy-monitoring-alert-history', session.status?.context_id],
    queryFn: ({ signal }) => alertsApi.history(0, signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const healthTraces = useQuery({
    queryKey: ['easy-monitoring-health-traces', session.status?.context_id],
    queryFn: ({ signal }) =>
      operationsApi.traces(new URLSearchParams({ operation: 'jobs.portal_health' }), signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })

  const overview = health.data
  // Each fresh overview is one more real measurement on the line. This is the
  // documented render-time adjustment: when a new check arrives, fold it into
  // the series before rendering instead of in an effect.
  const [storedPoints] = useState(loadStoredPoints)
  const [storageWriteIssue, setStorageWriteIssue] = useState<string | null>(null)
  const [liveSeries, setLiveSeries] = useState<ResponsePoint[]>(storedPoints.points)
  const [lastAppended, setLastAppended] = useState<string | null>(null)
  if (overview && overview.checked_at !== lastAppended) {
    setLastAppended(overview.checked_at)
    const point = pointFromOverview(overview)
    if (point) setLiveSeries((previous) => mergePoints(previous, [point]))
  }
  // Persisting the series is a genuine external-system sync, so it stays an effect.
  useEffect(() => {
    const timer = window.setTimeout(() => setStorageWriteIssue(saveStoredPoints(liveSeries)), 150)
    return () => window.clearTimeout(timer)
  }, [liveSeries])

  const points = mergePoints(pointsFromHealthJobs(jobs.data ?? []), liveSeries)
  const portalChart = buildLineChart(points, 'portalMs')
  const sharingChart = buildLineChart(points, 'sharingMs')
  const portalSummary = summarizeSeries(points, 'portalMs')
  const sharingSummary = summarizeSeries(points, 'sharingMs')
  const history = buildCheckHistory(alertHistory.data?.events ?? [])
  const failures = buildRecentFailures(
    overview,
    alertHistory.data?.events ?? [],
    healthTraces.data?.traces ?? [],
  )
  const lastCheck = overview ? relativeTime(overview.checked_at) : ''
  const storedCount = pointsFromHealthJobs(jobs.data ?? []).length

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Monitoring — Live health over time</h1>
          <p className="easy-muted">
            Last full check {lastCheck || '…'} · Checks again automatically every 30 seconds while
            this page is open.
          </p>
          {overview ? (
            <p className="easy-detail-summary">
              {overview.checks
                .map(
                  (check) =>
                    `${check.name} is ${check.status === 'healthy' ? 'Responding' : check.status === 'down' ? 'Blocked' : check.status === 'degraded' ? 'Degraded' : 'Not checked'}`,
                )
                .join('; ')}
              .
            </p>
          ) : null}
        </div>
        <HealthRefreshAction signedIn={signedIn} refresh={refresh} />
      </header>

      {health.isPending ? (
        <p role="status">Reading Portal evidence…</p>
      ) : health.isError ? (
        <p className="easy-error" role="alert">
          The Console backend could not complete the health check. Confirm it is running, then try
          again.
        </p>
      ) : overview ? (
        <div className="easy-health-row">
          {overview.checks.map((check) => (
            <section key={check.id} className="easy-card easy-health-card" aria-label={check.name}>
              <div className="easy-health-head">
                <span>{check.name}</span>
                <StatusPill status={healthToEasy(check.status)} />
              </div>
              <strong className="easy-health-value">
                {check.status === 'healthy'
                  ? `${check.duration_ms} ms`
                  : check.status === 'down'
                    ? 'Blocked'
                    : check.status === 'degraded'
                      ? // Degraded genuinely means something else than
                        // the other states: the check ran and the service
                        // answered, but degraded. Calling it "Not checked"
                        // would be false — it was checked. So it keeps
                        // its own word here, and the note below it says why.
                        'Degraded'
                      : 'Not checked'}
              </strong>
              <p className="easy-muted" title={check.endpoint}>
                Last checked {relativeTime(check.checked_at)} · {endpointHost(check.endpoint)}
                {check.http_status ? ` · HTTP ${check.http_status}` : ''}
              </p>
              {check.status !== 'healthy' ? <p className="easy-note">{check.message}</p> : null}
            </section>
          ))}
        </div>
      ) : null}

      {storedPoints.issue ? (
        <p className="easy-error" role="status">
          {storedPoints.issue}
        </p>
      ) : null}
      {storageWriteIssue ? (
        <p className="easy-error" role="status">
          {storageWriteIssue}
        </p>
      ) : null}
      {jobs.error ? (
        <p className="easy-error" role="alert">
          Saved health jobs could not be read. {jobs.error.message}
        </p>
      ) : null}
      {healthTraces.error ? (
        <p className="easy-error" role="alert">
          Health-check operation history could not be read. {healthTraces.error.message}
        </p>
      ) : null}
      <div className="easy-monitor-grid">
        <ResponseChart
          title="Portal response time"
          detail="Measured Portal health checks, oldest to newest. Legend: green — Responding · red — Blocked · grey — Not checked."
          chart={portalChart}
          summary={portalSummary}
          accent="#2563EB"
        />
        <ResponseChart
          title="Sharing API response time"
          detail="Measured Sharing API checks, oldest to newest. Legend: green — Responding · red — Blocked · grey — Not checked."
          chart={sharingChart}
          summary={sharingSummary}
          accent="#16A34A"
        />
      </div>
      <p className="easy-note">
        {signedIn
          ? `The line combines ${storedCount} stored health-job ${storedCount === 1 ? 'check' : 'checks'} with this page's live checks. No Portal check history older than the stored jobs exists — the backend keeps only the latest overview in memory.`
          : 'Sign in to add stored health-job checks to the line. Until then it shows only this page’s live checks.'}
      </p>

      <section className="easy-card" aria-label="Check history">
        <div className="easy-card-head">
          <h2>Check history</h2>
          <p className="easy-muted">
            Stored alert evaluations of the Portal and Sharing API checks.
          </p>
        </div>
        {!signedIn ? (
          <p className="easy-muted">
            Sign in to see stored check history. The live graphs above work without signing in.
          </p>
        ) : alertHistory.isPending ? (
          <p role="status">Reading check history…</p>
        ) : alertHistory.isError ? (
          <p className="easy-error" role="alert">
            Check history could not be read. {alertHistory.error.message}
          </p>
        ) : history.length === 0 ? (
          <p className="easy-muted">
            No alert evaluations recorded yet. Evaluations appear here once the alert rules have run
            against the Portal and Sharing API checks.
          </p>
        ) : (
          <ul className="easy-history">
            {history.map((entry) => (
              <li key={entry.id} className="easy-history-row">
                <span className="easy-change-time">{timeOfDay(entry.at)}</span>
                <StatusPill
                  status={
                    entry.outcome === 'opened'
                      ? 'broken'
                      : entry.outcome === 'recovered'
                        ? 'ok'
                        : entry.outcome === 'unknown'
                          ? 'unknown'
                          : 'check'
                  }
                  label={
                    entry.outcome === 'opened'
                      ? '✕  Alert opened'
                      : entry.outcome === 'recovered'
                        ? '●  Recovered'
                        : entry.outcome === 'unknown'
                          ? '○  Not checked'
                          : '▲  Unchanged'
                  }
                />
                <span className="easy-change-sentence">
                  <strong>{entry.probe}:</strong> {entry.detail}
                </span>
                <span className="easy-muted">{relativeTime(entry.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="easy-card" aria-label="Recent failures">
        <div className="easy-card-head">
          <h2>Recent failures</h2>
          <p className="easy-muted">
            Checks that are down right now, alerts that opened, and health-check runs that did not
            finish cleanly.
          </p>
        </div>
        {failures.length === 0 ? (
          <EmptyState
            heading="No recent failures."
            detail={`Last full check ${lastCheck || 'just now'}. No recent failures are recorded.`}
          />
        ) : (
          <ul className="easy-history">
            {failures.map((failure) => (
              <li key={failure.id} className="easy-history-row easy-history-broken">
                <span className="easy-change-time">{timeOfDay(failure.at)}</span>
                <StatusPill status="broken" />
                <span className="easy-change-sentence">
                  <strong>{failure.title}.</strong> {failure.detail}
                </span>
                <span className="easy-muted">{relativeTime(failure.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
