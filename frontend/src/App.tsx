import { Suspense } from 'react'
import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { JeanLayout } from './features/jean/JeanLayout'
import { ConnectionsPage } from './features/jean/ConnectionsPage'
import { ProblemsHistoryPage, ProblemsNowPage } from './features/jean/problems'
import { PeoplePage } from './features/jean/PeoplePage'
import { SharePage } from './features/jean/pages'
import {
  LogsPage,
  MonitoringTabsPage,
  ServersPage,
  SettingsLayoutPage,
} from './features/jean/pages'
import { JeanHomePage } from './features/jean/HomePage'
import { SetupWizardPage } from './features/jean/setup'
import { JeanItemsPage } from './features/jean/ItemsPage'
import { ItemShell } from './features/jean/ItemShell'
import { EasyInvestigatePage } from './features/easy/EasyInvestigatePage'
import { Needs } from './features/jean/Needs'
import { SignInPage } from './features/auth/SignInPage'
import { ReadSessionBoundary } from './features/auth/ReadSessionBoundary'

export default function App() {
  return (
    <Routes>
      {/* Easy Console only — the old Console UI was removed 2026-11-16
          (workstream 1 of the UI v2 cleanup). Every route below is a real
          Easy page; there are no dead routes and no "More tools" fallback. */}
      <Route element={<JeanLayout />}>
        <Route element={<ReadSessionBoundary />}>
          <Route index element={<Navigate to="/home" replace />} />
          <Route path="home" element={<JeanHomePage />} />
          <Route path="items" element={<JeanItemsPage />} />
          <Route
            path="items/:itemId"
            element={
              <Suspense fallback={null}>
                <ItemShell />
              </Suspense>
            }
          />
          <Route path="items/:itemId/:tab" element={<ItemShell />} />
          <Route path="problems" element={<ProblemsNowPage />} />
          <Route path="problems/history" element={<ProblemsHistoryPage />} />
          <Route element={<Needs capability="people" />}>
            <Route path="people" element={<Navigate to="/people/users" replace />} />
            <Route path="people/:section" element={<PeoplePage />} />
          </Route>
          <Route element={<Needs capability="admin" />}>
            <Route path="servers" element={<Navigate to="/servers/overview" replace />} />
            <Route path="servers/:section" element={<ServersPage />} />
            <Route path="logs" element={<Navigate to="/logs/portal" replace />} />
            <Route path="logs/:section" element={<LogsPage />} />
          </Route>
          <Route path="sharing" element={<Navigate to="/sharing/connections" replace />} />
          <Route path="sharing/connections" element={<ConnectionsPage />} />
          <Route path="sharing/share" element={<SharePage />} />
          <Route path="investigate" element={<EasyInvestigatePage />} />
          <Route element={<Needs capability="admin" />}>
            <Route path="monitoring" element={<Navigate to="/monitoring/live" replace />} />
            <Route path="monitoring/:section" element={<MonitoringTabsPage />} />
          </Route>
        </Route>
        <Route path="settings" element={<Navigate to="/settings/you" replace />} />
        <Route path="settings/:section" element={<SettingsLayoutPage />} />
        <Route path="setup" element={<SetupWizardPage />} />
        <Route path="signin" element={<SignInPage />} />
      </Route>
      {/* The Easy UI used /content for the items list and /content/:itemId for
          the item page; those paths now redirect to the canonical /items
          routes so old bookmarks keep working (query strings preserved). */}
      <Route path="content" element={<ContentRedirect />} />
      <Route path="content/:itemId" element={<ContentRedirect />} />
      <Route path="*" element={<Navigate to="/home" replace />} />
    </Routes>
  )
}

function ContentRedirect() {
  const { itemId } = useParams()
  const { search } = useLocation()
  return <Navigate to={{ pathname: itemId ? `/items/${itemId}` : '/items', search }} replace />
}
