import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { alertsApi } from '../../api/alerts'
import { contentApi } from '../../api/content'
import { incidentsApi } from '../../api/incidents'
import { operationsApi } from '../../api/operations'
import type { HealthOverview } from '../../api/types'
import { useConsoleSession } from '../auth/session-context'
import { HealthRefreshAction } from './HealthRefreshAction'
import { useHealthOverview } from './useHealthOverview'
import { useHealthRefresh } from './useHealthRefresh'
import {
  buildChanges,
  buildProblems,
  endpointHost,
  healthToEasy,
  relativeTime,
} from './easy-builders'
import { EmptyState, StatusPill } from './easy-kit'

function healthCard(
  label: string,
  value: string,
  detail: string,
  status: 'ok' | 'check' | 'broken' | 'unknown',
) {
  return (
    <section className="easy-card easy-health-card" aria-label={label}>
      <div className="easy-health-head">
        <span>{label}</span>
        <StatusPill status={status} />
      </div>
      <strong className="easy-health-value">{value}</strong>
      <p className="easy-muted">{detail}</p>
    </section>
  )
}

function pickCheck(overview: HealthOverview, needle: string) {
  return (
    overview.checks.find((check) => check.name.toLowerCase().includes(needle)) ??
    overview.checks.find((check) => check.layer.toLowerCase().includes(needle)) ??
    overview.checks[0]
  )
}

export function EasyHomePage() {
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated'
  const health = useHealthOverview()
  const refresh = useHealthRefresh(health.data?.refresh_available_at)
  const alerts = useQuery({
    queryKey: ['alerts-status', session.status?.context_id],
    queryFn: ({ signal }) => alertsApi.status(signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const incidents = useQuery({
    queryKey: ['incident-openings', session.status?.context_id],
    queryFn: ({ signal }) => incidentsApi.openings(0, signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const traces = useQuery({
    queryKey: ['easy-changes', session.status?.context_id],
    queryFn: ({ signal }) => operationsApi.traces(new URLSearchParams(), signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const contentTotal = useQuery({
    queryKey: ['content-total', session.status?.context_id],
    queryFn: ({ signal }) => contentApi.search(new URLSearchParams(), signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })

  const overview = health.data
  const problems = buildProblems(overview, alerts.data, incidents.data)
  const changes = buildChanges(traces.data?.traces ?? [])
  const lastCheck = overview ? relativeTime(overview.checked_at) : ''

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Home — Is Portal OK?</h1>
          <p className="easy-muted">
            Last Portal check {lastCheck || '…'} · This page checks Portal health only — it does not
            check whether a user can reach an individual item.
          </p>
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
      ) : overview && problems.length > 0 ? (
        <section className="easy-card easy-status-card easy-status-broken" aria-label="Problems">
          <div className="easy-status-head">
            <StatusPill status="broken" label="✕  Action Needed" />
            <h2>
              {problems.length} {problems.length === 1 ? 'problem needs' : 'problems need'} you
              right now
            </h2>
          </div>
          {problems.slice(0, 5).map((problem) => (
            <article
              key={problem.id}
              className={`easy-problem-row easy-problem-${problem.severity}`}
            >
              <StatusPill status={problem.severity === 'broken' ? 'broken' : 'unknown'} />
              <div>
                <p className="easy-problem-sentence">{problem.sentence}</p>
                <p className="easy-muted">{problem.detail}</p>
                <p className="easy-problem-next">
                  <strong>Next step:</strong> {problem.nextStep}
                </p>
              </div>
              <Link
                className={`easy-button ${problem.severity === 'broken' ? 'easy-button-navy' : 'easy-button-blue'}`}
                to={problem.investigateTo}
              >
                Investigate →
              </Link>
            </article>
          ))}
          {problems.length > 5 ? (
            <p className="easy-muted">
              And {problems.length - 5} more — <Link to="/problems">see all problems →</Link>
            </p>
          ) : null}
        </section>
      ) : alerts.error || incidents.error ? (
        <p className="easy-muted">
          Some checks are unavailable, so the problem list may be incomplete.
        </p>
      ) : (
        <EmptyState
          heading="Portal health needs nothing."
          detail={`Last full check ${lastCheck || 'just now'}. Portal, Sharing API and Content are Responding. This covers Portal health only — to check whether a user can reach an item, open that item.`}
        />
      )}
      {overview && problems.length === 0 && !alerts.error && !incidents.error ? (
        <p className="easy-note">
          Item access is checked per item, not here — <Link to="/items">open an item →</Link> to see
          its dependencies and who can reach it.
        </p>
      ) : null}
      {overview ? (
        <div className="easy-health-row">
          {(() => {
            const portal = pickCheck(overview, 'portal')
            const sharing = pickCheck(overview, 'sharing')
            return (
              <>
                {healthCard(
                  'Portal',
                  portal.status === 'healthy' ? 'Responding' : portal.message,
                  `Last checked ${relativeTime(portal.checked_at)} · Portal · ${endpointHost(portal.endpoint)}`,
                  healthToEasy(portal.status),
                )}
                {healthCard(
                  'Sharing API',
                  sharing.status === 'healthy' ? 'Responding' : sharing.message,
                  `Last checked ${relativeTime(sharing.checked_at)} · Response time ${sharing.duration_ms} ms`,
                  healthToEasy(sharing.status),
                )}
                {healthCard(
                  'Content',
                  contentTotal.data ? `${contentTotal.data.total.toLocaleString()} items` : '…',
                  contentTotal.data
                    ? `Last checked ${relativeTime(contentTotal.data.checked_at)}`
                    : contentTotal.isError
                      ? 'Visible items could not be counted. Try checking again.'
                      : 'Counting visible items…',
                  contentTotal.data ? 'ok' : 'unknown',
                )}
              </>
            )
          })()}
        </div>
      ) : null}
      {alerts.error ? (
        <p className="easy-error" role="alert">
          Alerts could not be loaded. {alerts.error.message}
        </p>
      ) : null}
      {incidents.error ? (
        <p className="easy-error" role="alert">
          Active incidents could not be loaded. {incidents.error.message}
        </p>
      ) : null}
      <section className="easy-card" aria-label="Recent Console activity">
        <div className="easy-card-head">
          <h2>Recent Console activity</h2>
          <p className="easy-muted">Recent operations recorded by this Console.</p>
        </div>
        {!signedIn ? (
          <p className="easy-muted">Sign in to see your Console operations.</p>
        ) : traces.isPending ? (
          <p role="status">Loading Console operations…</p>
        ) : traces.isError ? (
          <p className="easy-error" role="alert">
            Console operations could not be loaded. {traces.error.message}
          </p>
        ) : changes.length === 0 ? (
          <p className="easy-muted">No Console operations recorded yet.</p>
        ) : (
          <ul className="easy-changes">
            {changes.map((change) => (
              <li key={change.id} className="easy-change-row">
                <span className="easy-change-time">{change.time}</span>
                <StatusPill
                  status={
                    change.kind === 'broken' ? 'broken' : change.kind === 'running' ? 'check' : 'ok'
                  }
                  label={
                    change.kind === 'sharing'
                      ? '●  Sharing action'
                      : change.kind === 'broken'
                        ? '✕  Unsuccessful'
                        : change.kind === 'running'
                          ? '▲  In progress'
                          : '●  Recorded'
                  }
                />
                <span className="easy-change-sentence">{change.sentence}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="easy-note">
          Changes made directly in Portal are not listed here — the Console has no Portal change
          feed.
        </p>
      </section>
    </div>
  )
}
