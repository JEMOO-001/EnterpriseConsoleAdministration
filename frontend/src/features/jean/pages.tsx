import { Link, Navigate, useParams } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'
import { SettingsPage } from '../settings/SettingsPage'
import { EasySharingPage } from '../easy/EasySharingPage'
import { SHARING_TABS } from './sharing-tabs'
import { SetupCard } from './setup'
import { Card, NeedsConfig, PageTitle, SubTabs, Tag } from './kit'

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
      {['machines', 'gateways', 'data-stores'].includes(section) ? (
        <NeedsConfig
          title={`${SERVER_LABEL[section]} need configuration`}
          detail="This part reads from a source you have not set up yet. The Setup step (Settings > Connections) arrives in phase 2."
        />
      ) : (
        <Planned phase={6} what={`Servers > ${SERVER_LABEL[section]}`} />
      )}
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
      <Planned phase={3} what={section === 'portal' ? 'Portal & Server logs' : 'Console activity'} />
    </>
  )
}

export function ProblemsHistoryPage() {
  return (
    <>
      <PageTitle>What needs me?</PageTitle>
      <SubTabs
        tabs={[
          { to: '/problems', label: 'Now' },
          { to: '/problems/history', label: 'History' },
        ]}
      />
      <Planned phase={3} what="Problems > History" />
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
      {section === 'assistant' ? <Planned phase={9} what="Assistant (free option first)" /> : null}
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
