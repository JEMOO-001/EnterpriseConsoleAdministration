import { Link, Navigate, useParams } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'
import { SettingsPage } from '../settings/SettingsPage'
import { HealthPage } from '../health/HealthPage'
import { LogsPage as PortalLogsPage } from '../monitoring/LogsPage'
import { HostPage } from '../monitoring/HostPage'
import { DatabasePage } from '../monitoring/DatabasePage'
import { PerformancePage } from '../performance/PerformancePage'
import { TracesPage } from '../operations/TracesPage'
import { UsageHistoryPage } from '../monitoring/UsageHistoryPage'
import { AlertsPage } from '../alerts/AlertsPage'
import { EasyMonitoringPage } from '../easy/EasyMonitoringPage'
import { EasySharingPage } from '../easy/EasySharingPage'
import { SHARING_TABS } from './sharing-tabs'
import { AssistantCard } from './assistant'
import { SetupCard } from './setup'
import { Card, PageTitle, SubTabs, Tag } from './kit'

function Planned({ phase, what }: { phase: number; what: string }) {
  return (
    <Card tone="lav">
      <Tag tone="info">planned · phase {phase}</Tag>
      <h2 style={{ fontSize: 24, margin: '12px 0 6px' }}>{what}</h2>
      <p className="j-muted">
        This page is designed (see docs/design) and not built yet. Build order is in docs/BUILD-PLAN.md.
      </p>
    </Card>
  )
}

const SERVER_TABS = ['overview', 'services', 'data-stores', 'machines', 'gateways', 'certificates', 'platform']
const SERVER_LABEL: Record<string, string> = {
  overview: 'Overview',
  services: 'Services',
  'data-stores': 'Data stores',
  machines: 'Machines',
  gateways: 'Gateways',
  certificates: 'Certificates',
  platform: 'Platform',
}

export function ServersPage() {
  const { section = 'overview' } = useParams()
  if (!SERVER_TABS.includes(section)) return <Navigate to="/servers/overview" replace />
  return (
    <>
      <PageTitle>Servers</PageTitle>
      <SubTabs tabs={SERVER_TABS.map((id) => ({ to: `/servers/${id}`, label: SERVER_LABEL[id] }))} />
      {section === 'overview' ? <HealthPage mode="overview" /> : null}
      {section === 'machines' ? <HostPage /> : null}
      {section === 'data-stores' ? <DatabasePage /> : null}
      {section === 'platform' ? <PerformancePage /> : null}
      {['services', 'gateways', 'certificates'].includes(section) ? (
        <Planned phase={6} what={`Servers > ${SERVER_LABEL[section]}`} />
      ) : null}
    </>
  )
}

export function LogsPage() {
  const { section = 'portal' } = useParams()
  if (!['portal', 'console'].includes(section)) return <Navigate to="/logs/portal" replace />
  return (
    <>
      <PageTitle>Logs</PageTitle>
      <SubTabs
        tabs={[
          { to: '/logs/portal', label: 'Portal & Server logs' },
          { to: '/logs/console', label: 'Console activity' },
        ]}
      />
      {section === 'portal' ? <PortalLogsPage /> : <TracesPage />}
    </>
  )
}

const SETTINGS_TABS = ['you', 'connections', 'session', 'assistant']

export function SettingsLayoutPage() {
  const { section = 'you' } = useParams()
  const session = useConsoleSession()
  if (!SETTINGS_TABS.includes(section)) return <Navigate to="/settings/you" replace />
  const identity = session.status?.identity
  return (
    <>
      <PageTitle>Settings</PageTitle>
      <SubTabs
        tabs={SETTINGS_TABS.map((id) => ({
          to: `/settings/${id}`,
          label: id[0].toUpperCase() + id.slice(1),
        }))}
      />
      {section === 'you' ? (
        <Card tone="peach">
          <h2 style={{ marginTop: 0 }}>{identity?.username ?? 'Not signed in'}</h2>
          <p className="j-muted">{identity ? 'Signed in to Portal' : 'Sign in to Portal'}</p>
          {identity ? (
            <button type="button" className="j-btn" onClick={() => void session.signOut()}>
              Sign out
            </button>
          ) : (
            <Link className="j-btn" to="/signin">
              Sign in
            </Link>
          )}
        </Card>
      ) : null}
      {section === 'connections' ? (
        <>
          <SetupCard />
          <SettingsPage />
        </>
      ) : null}
      {section === 'session' ? <Planned phase={8} what="Stay signed in while the browser is open" /> : null}
      {section === 'assistant' ? <AssistantCard /> : null}
    </>
  )
}

export function SharePage() {
  return (
    <>
      <PageTitle>Sharing</PageTitle>
      <SubTabs tabs={SHARING_TABS} />
      <EasySharingPage />
    </>
  )
}

const MON = [
  { to: '/monitoring/live', label: 'Live' },
  { to: '/monitoring/slowest', label: 'Slowest steps' },
  { to: '/monitoring/usage', label: 'Usage history' },
  { to: '/monitoring/checks', label: 'Check history' },
]

export function MonitoringTabsPage() {
  const { section = 'live' } = useParams()
  if (!MON.some((tab) => tab.to.endsWith(section))) return <Navigate to="/monitoring/live" replace />
  return (
    <>
      <PageTitle>Monitoring</PageTitle>
      <SubTabs tabs={MON} />
      {section === 'live' ? <EasyMonitoringPage /> : null}
      {section === 'slowest' ? <PerformancePage /> : null}
      {section === 'usage' ? <UsageHistoryPage /> : null}
      {section === 'checks' ? <AlertsPage /> : null}
    </>
  )
}
