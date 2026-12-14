import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { JeanLayout } from './features/jean/JeanLayout'
import { ProblemsHistoryPage, ProblemsNowPage } from './features/jean/problems'
import { SetupWizardPage } from './features/jean/setup'
import { JeanHomePage } from './features/jean/HomePage'
import { JeanItemsPage } from './features/jean/ItemsPage'
import { Needs } from './features/jean/Needs'
import { SignInPage } from './features/auth/SignInPage'
import { ReadSessionBoundary } from './features/auth/ReadSessionBoundary'

// Each big area loads when someone first opens it, so the first page stays small.
const ConnectionsPage = lazy(() =>
  import('./features/jean/ConnectionsPage').then((m) => ({ default: m.ConnectionsPage })),
)
const PeoplePage = lazy(() =>
  import('./features/jean/PeoplePage').then((m) => ({ default: m.PeoplePage })),
)
const SharePage = lazy(() =>
  import('./features/jean/pages').then((m) => ({ default: m.SharePage })),
)
const LogsPage = lazy(() => import('./features/jean/pages').then((m) => ({ default: m.LogsPage })))
const MonitoringTabsPage = lazy(() =>
  import('./features/jean/pages').then((m) => ({ default: m.MonitoringTabsPage })),
)
const ServersPage = lazy(() =>
  import('./features/jean/pages').then((m) => ({ default: m.ServersPage })),
)
const SettingsLayoutPage = lazy(() =>
  import('./features/jean/pages').then((m) => ({ default: m.SettingsLayoutPage })),
)
const ItemShell = lazy(() =>
  import('./features/jean/ItemShell').then((m) => ({ default: m.ItemShell })),
)
const EasyInvestigatePage = lazy(() =>
  import('./features/easy/EasyInvestigatePage').then((m) => ({ default: m.EasyInvestigatePage })),
)

function Later({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={null}>{children}</Suspense>
}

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
              <Later>
                <ItemShell />
              </Later>
            }
          />
          <Route
            path="items/:itemId/:tab"
            element={
              <Later>
                <ItemShell />
              </Later>
            }
          />
          <Route path="problems" element={<ProblemsNowPage />} />
          <Route path="problems/history" element={<ProblemsHistoryPage />} />
          <Route element={<Needs capability="people" />}>
            <Route path="people" element={<Navigate to="/people/users" replace />} />
            <Route
              path="people/:section"
              element={
                <Later>
                  <PeoplePage />
                </Later>
              }
            />
          </Route>
          <Route element={<Needs capability="admin" />}>
            <Route path="servers" element={<Navigate to="/servers/overview" replace />} />
            <Route
              path="servers/:section"
              element={
                <Later>
                  <ServersPage />
                </Later>
              }
            />
            <Route path="logs" element={<Navigate to="/logs/portal" replace />} />
            <Route
              path="logs/:section"
              element={
                <Later>
                  <LogsPage />
                </Later>
              }
            />
          </Route>
          <Route path="sharing" element={<Navigate to="/sharing/connections" replace />} />
          <Route
            path="sharing/connections"
            element={
              <Later>
                <ConnectionsPage />
              </Later>
            }
          />
          <Route
            path="sharing/share"
            element={
              <Later>
                <SharePage />
              </Later>
            }
          />
          <Route
            path="investigate"
            element={
              <Later>
                <EasyInvestigatePage />
              </Later>
            }
          />
          <Route element={<Needs capability="admin" />}>
            <Route path="monitoring" element={<Navigate to="/monitoring/live" replace />} />
            <Route
              path="monitoring/:section"
              element={
                <Later>
                  <MonitoringTabsPage />
                </Later>
              }
            />
          </Route>
        </Route>
        <Route path="settings" element={<Navigate to="/settings/you" replace />} />
        <Route
          path="settings/:section"
          element={
            <Later>
              <SettingsLayoutPage />
            </Later>
          }
        />
        <Route
          path="setup"
          element={
            <Later>
              <SetupWizardPage />
            </Later>
          }
        />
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
