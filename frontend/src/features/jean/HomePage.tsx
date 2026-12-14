import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { alertsApi } from '../../api/alerts'
import { contentApi } from '../../api/content'
import { incidentsApi } from '../../api/incidents'
import { operationsApi } from '../../api/operations'
import { useConsoleSession } from '../auth/session-context'
import { useHealthOverview } from '../easy/useHealthOverview'
import { buildChanges, buildProblems, relativeTime } from '../easy/easy-builders'
import { Card, Tag } from './kit'
import { SetupBanner } from './setup'

function greeting(): string {
  const hour = new Date().getHours()
  return hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
}

export function JeanHomePage() {
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated'
  const name =
    session.status?.state === 'authenticated' ? (session.status.identity?.username ?? '') : ''
  const health = useHealthOverview()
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
  const content = useQuery({
    queryKey: ['content-total', session.status?.context_id],
    queryFn: ({ signal }) => contentApi.search(new URLSearchParams(), signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  const overview = health.data
  const problems = buildProblems(overview, alerts.data, incidents.data)
  const changes = buildChanges(traces.data?.traces ?? []).slice(0, 4)
  const portal =
    overview?.checks.find((c) => c.layer.toLowerCase().includes('portal')) ?? overview?.checks[0]
  const up = portal?.status === 'healthy'
  return (
    <>
      <SetupBanner />
      <h1 className="j-title" style={{ fontSize: 40 }}>
        {greeting()}
        {name ? `, ${name}` : ''}.{' '}
        {health.isPending ? null : problems.length ? (
          <span style={{ color: '#b26a00' }}>
            {problems.length} {problems.length === 1 ? 'thing needs' : 'things need'} you.
          </span>
        ) : (
          <span style={{ color: '#1b6b3a' }}>Nothing needs you.</span>
        )}
      </h1>
      {health.isError ? (
        <Card tone="rose">
          <p role="alert">The Console backend could not check Portal. Confirm it is running.</p>
        </Card>
      ) : null}
      <div className="j-grid" style={{ gridTemplateColumns: '1.4fr 1fr 1fr' }}>
        <Card tone={problems.length ? 'rose' : 'mint'}>
          <div className="j-muted" style={{ fontWeight: 700 }}>
            ACTION NEEDED · {problems.length}
          </div>
          {problems.length === 0 ? (
            <p style={{ fontSize: 20 }}>
              All clear. Portal health, alerts and incidents need nothing.
            </p>
          ) : null}
          {problems.slice(0, 3).map((p) => (
            <div className="j-row" key={p.id}>
              <Tag tone={p.severity === 'broken' ? 'bad' : 'warn'}>
                {p.severity === 'broken' ? 'Blocked' : 'Check'}
              </Tag>
              <div className="grow">
                <b>{p.sentence}</b>
              </div>
              <Link className="j-btn" to={p.investigateTo}>
                Investigate
              </Link>
            </div>
          ))}
          {problems.length > 3 ? (
            <p>
              <Link to="/problems">See all {problems.length}</Link>
            </p>
          ) : null}
        </Card>
        <Card tone={up ? 'mint' : 'sand'}>
          <div className="j-muted" style={{ fontWeight: 700 }}>
            PORTAL
          </div>
          <div style={{ fontSize: 34, fontWeight: 800, color: up ? '#1b6b3a' : '#7a5b00' }}>
            {!portal ? '…' : up ? 'Responding' : 'Check needed'}
          </div>
          <p className="j-muted">
            {portal
              ? `checked ${relativeTime(portal.checked_at)} · ${portal.duration_ms} ms`
              : 'reading…'}
          </p>
        </Card>
        <Card>
          <div className="j-muted" style={{ fontWeight: 700 }}>
            CONTENT
          </div>
          <div style={{ fontSize: 44, fontWeight: 800 }}>
            {content.data ? content.data.total.toLocaleString() : '…'}
          </div>
          <p className="j-muted">items you can see</p>
          <Link className="j-btn2" to="/items">
            Browse
          </Link>
        </Card>
      </div>
      <div style={{ height: 18 }} />
      <Card>
        <div className="j-muted" style={{ fontWeight: 700, marginBottom: 6 }}>
          RECENT ACTIVITY
        </div>
        {!signedIn ? <p className="j-muted">Sign in to see recent activity.</p> : null}
        {signedIn && changes.length === 0 ? <p className="j-muted">Nothing recorded yet.</p> : null}
        {changes.map((c) => (
          <div className="j-row" key={c.id}>
            <span className="j-muted" style={{ width: 80 }}>
              {c.time}
            </span>
            <div className="grow">{c.sentence}</div>
          </div>
        ))}
        <Link to="/logs/console">Open Console activity</Link>
      </Card>
    </>
  )
}
