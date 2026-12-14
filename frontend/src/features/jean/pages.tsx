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
import { can } from './access-model'
import { ActivityPanel } from './ActivityPage'
import { SessionSettings, SetupCard, TargetsEditor } from './setup'
import { CertificatesSection, GatewaysSection, ServicesSection } from './ServersInventoryPages'
import { Card, PageTitle, SubTabs } from './kit'
import { MovePlanCard } from './MovePlan'

const SERVER_TABS = ['overview', 'services', 'data-stores', 'machines', 'gateways', 'certificates']
const SERVER_LABEL: Record<string, string> = {
  overview: 'Overview',
  services: 'Services',
  'data-stores': 'Data stores',
  machines: 'Machines',
  gateways: 'Gateways',
  certificates: 'Certificates',
}

export function ServersPage() {
  const { section = 'overview' } = useParams()
  // The slowest-steps view lives under Monitoring; keep old links working.
  if (section === 'platform') return <Navigate to="/monitoring/slowest" replace />
  if (!SERVER_TABS.includes(section)) return <Navigate to="/servers/overview" replace />
  return (
    <>
      <PageTitle>Servers</PageTitle>
      <SubTabs
        tabs={SERVER_TABS.map((id) => ({ to: `/servers/${id}`, label: SERVER_LABEL[id] }))}
      />
      {section === 'overview' ? <HealthPage mode="overview" /> : null}
      {section === 'machines' ? <HostPage /> : null}
      {section === 'data-stores' ? (
        <>
          <DatabasePage />
          <MovePlanCard kind="data-store" />
        </>
      ) : null}
      {section === 'services' ? <ServicesSection /> : null}
      {section === 'gateways' ? (
        <>
          <GatewaysSection />
          <MovePlanCard kind="gateway" />
        </>
      ) : null}
      {section === 'certificates' ? <CertificatesSection /> : null}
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

const SETTINGS_TABS = ['you', 'connections', 'session', 'activity', 'assistant']

export function SettingsLayoutPage() {
  const { section = 'you' } = useParams()
  const session = useConsoleSession()
  const identity = session.status?.identity
  const tabs = SETTINGS_TABS.filter((id) => id !== 'activity' || can(identity, 'admin'))
  if (!tabs.includes(section)) return <Navigate to="/settings/you" replace />
  return (
    <>
      <PageTitle>Settings</PageTitle>
      <SubTabs
        tabs={tabs.map((id) => ({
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
          <p>
            <Link className="j-btn2" to="/setup">
              Open the setup guide
            </Link>
          </p>
          <div className="j-grid">
            <SetupCard />
            <TargetsEditor kind="server" />
            <TargetsEditor kind="gateway" />
          </div>
          <div style={{ height: 18 }} />
          <SettingsPage />
        </>
      ) : null}
      {section === 'session' ? <SessionSettings /> : null}
      {section === 'activity' ? <ActivityPanel /> : null}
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
  if (!MON.some((tab) => tab.to.endsWith(section)))
    return <Navigate to="/monitoring/live" replace />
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
