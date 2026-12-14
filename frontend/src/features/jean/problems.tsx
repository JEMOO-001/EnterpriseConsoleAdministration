import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { incidentsApi } from '../../api/incidents'
import { useConsoleSession } from '../auth/session-context'
import { EasyProblemsPage } from '../easy/EasyProblemsPage'
import { Bar, Card, PageTitle, SidePanel, SubTabs, Tag } from './kit'

const TABS = [
  { to: '/problems', label: 'Now' },
  { to: '/problems/history', label: 'History' },
]

function useIncidents() {
  const session = useConsoleSession()
  return useQuery({
    queryKey: ['jean-incidents', session.status?.context_id],
    queryFn: ({ signal }) => incidentsApi.list(0, signal),
    enabled: session.status?.state === 'authenticated',
    retry: false,
    staleTime: 30_000,
  })
}

/** Incidents opened per day for the last 14 days, from the Console's own incident records. */
function TrendBars() {
  const incidents = useIncidents()
  const [now] = useState(() => Date.now())
  if (incidents.isPending) return <p role="status">Reading…</p>
  if (incidents.isError || !incidents.data)
    return <p role="alert">Could not read incident history.</p>
  const days: { label: string; count: number }[] = []
  for (let back = 13; back >= 0; back--) {
    const day = new Date(now - back * 86_400_000).toISOString().slice(0, 10)
    days.push({
      label: day,
      count: incidents.data.incidents.filter((i) => i.created_at.slice(0, 10) === day).length,
    })
  }
  const most = Math.max(1, ...days.map((d) => d.count))
  return (
    <div>
      {days.map((d) => (
        <div className="j-row" key={d.label}>
          <span style={{ width: 90 }}>{d.label.slice(5)}</span>
          <div className="grow">
            <Bar percent={(d.count / most) * 100} />
          </div>
          <b>{d.count}</b>
        </div>
      ))}
      <p className="j-muted">
        Counts incidents recorded in this Console, per day opened. It is not a Portal metric.
      </p>
    </div>
  )
}

export function ProblemsNowPage() {
  const [trend, setTrend] = useState(false)
  return (
    <>
      <SubTabs tabs={TABS} />
      <button
        type="button"
        className="j-btn2"
        onClick={() => setTrend(true)}
        style={{ marginBottom: 12 }}
      >
        See trend
      </button>
      <EasyProblemsPage />
      {trend ? (
        <SidePanel title="Trend, last 14 days" onClose={() => setTrend(false)}>
          <TrendBars />
        </SidePanel>
      ) : null}
    </>
  )
}

export function ProblemsHistoryPage() {
  const incidents = useIncidents()
  return (
    <>
      <PageTitle>Problem history</PageTitle>
      <SubTabs tabs={TABS} />
      <Card>
        {incidents.isPending ? <p role="status">Reading…</p> : null}
        {incidents.isError ? (
          <p role="alert">Sign in to see history, or the Console could not read it.</p>
        ) : null}
        {incidents.data?.incidents.length === 0 ? <p>No incidents recorded yet.</p> : null}
        {incidents.data?.incidents.map((incident) => (
          <div className="j-row" key={incident.id}>
            <div className="grow">
              <b>{incident.title}</b>
              <div className="j-muted">
                opened {new Date(incident.created_at).toLocaleString()} · {incident.member_count}{' '}
                linked
              </div>
            </div>
            <Tag tone={incident.status === 'open' ? 'bad' : 'ok'}>
              {incident.status === 'open' ? 'Open' : 'Resolved'}
            </Tag>
          </div>
        ))}
      </Card>
    </>
  )
}
