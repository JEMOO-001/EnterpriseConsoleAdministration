import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { sections } from './config/sections'
import { HealthPage } from './features/health/HealthPage'
import { AccessPage } from './features/access/AccessPage'
import { SectionPage } from './features/sections/SectionPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { ConsoleLayout } from './layout/ConsoleLayout'
import { EasyLayout } from './features/easy/EasyLayout'
import { EasyHomePage } from './features/easy/EasyHomePage'
import { EasyItemsPage } from './features/easy/EasyItemsPage'
import { EasyItemPage } from './features/easy/EasyItemPage'
import { EasyProblemsPage } from './features/easy/EasyProblemsPage'
import { EasySharingPage } from './features/easy/EasySharingPage'
import { EasyInvestigatePage } from './features/easy/EasyInvestigatePage'
import { SignInPage } from './features/auth/SignInPage'
import { ReadSessionBoundary } from './features/auth/ReadSessionBoundary'
import { DirectoryLayout } from './features/directory/DirectoryLayout'
import { DirectorySessionBoundary } from './features/directory/DirectorySessionBoundary'
import { UsersPage } from './features/directory/UsersPage'
import { UserDetailPage } from './features/directory/UserDetailPage'
import { GroupsPage } from './features/directory/GroupsPage'
import { GroupDetailPage } from './features/directory/GroupDetailPage'
import { RolesPage } from './features/directory/RolesPage'
import { OperationsLayout } from './features/operations/OperationsLayout'
import { OperationsSessionBoundary } from './features/operations/OperationsSessionBoundary'
import { TracesPage } from './features/operations/TracesPage'
import { TraceDetailPage } from './features/operations/TraceDetailPage'
import { CollectorJobsPage } from './features/operations/CollectorJobsPage'
import { InventoryLayout } from './features/inventory/InventoryLayout'
import { InventoryPage } from './features/inventory/InventoryPage'
import './styles/inventory.css'
import { MonitoringLayout } from './features/monitoring/MonitoringLayout'
import { MonitoringSessionBoundary } from './features/monitoring/MonitoringSessionBoundary'
import { MonitoringPage } from './features/monitoring/MonitoringPage'
import { DatabasePage } from './features/monitoring/DatabasePage'
import { HostPage } from './features/monitoring/HostPage'
import { PerformancePage } from './features/performance/PerformancePage'
import './styles/monitoring.css'

const AlertsPage = lazy(() =>
  import('./features/alerts/AlertsPage').then((module) => ({ default: module.AlertsPage })),
)
const LogsPage = lazy(() =>
  import('./features/monitoring/LogsPage').then((module) => ({ default: module.LogsPage })),
)
const UsageHistoryPage = lazy(() =>
  import('./features/monitoring/UsageHistoryPage').then((module) => ({
    default: module.UsageHistoryPage,
  })),
)
const DependenciesPage = lazy(() =>
  import('./features/dependencies/DependenciesPage').then((module) => ({
    default: module.DependenciesPage,
  })),
)
const DataValidationPanel = lazy(() =>
  import('./features/inventory/DataValidationPanel').then((module) => ({
    default: module.DataValidationPanel,
  })),
)

export default function App() {
  return (
    <Routes>
      {/* Easy Console — FigCraft design (the maintainer, 2026-11-16). The six easy screens
          live under EasyLayout; every other route keeps the existing ConsoleLayout. */}
      <Route element={<EasyLayout />}>
        <Route element={<ReadSessionBoundary />}>
          <Route index element={<EasyHomePage />} />
          <Route path="content" element={<EasyItemsPage />} />
          <Route path="content/:itemId" element={<EasyItemPage />} />
          <Route path="problems" element={<EasyProblemsPage />} />
          <Route path="sharing" element={<EasySharingPage />} />
          <Route path="investigate" element={<EasyInvestigatePage />} />
        </Route>
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route element={<ConsoleLayout />}>
        <Route path="health" element={<HealthPage mode="health" />} />
        <Route path="signin" element={<SignInPage />} />
        <Route element={<ReadSessionBoundary />}>
          <Route element={<OperationsSessionBoundary />}>
            <Route path="performance" element={<PerformancePage />} />
          </Route>
          <Route element={<MonitoringLayout />}>
            <Route element={<MonitoringSessionBoundary />}>
              <Route path="monitoring" element={<MonitoringPage />} />
              <Route
                path="logs"
                element={
                  <Suspense fallback={<p role="status">Loading Logs Center…</p>}>
                    <LogsPage />
                  </Suspense>
                }
              />
              <Route path="monitoring/databases" element={<DatabasePage />} />
              <Route path="monitoring/hosts" element={<HostPage />} />
              <Route
                path="monitoring/history"
                element={
                  <Suspense fallback={<p role="status">Loading usage history…</p>}>
                    <UsageHistoryPage />
                  </Suspense>
                }
              />
            </Route>
          </Route>
          {/* Distinct keys give each inventory section its own fresh local filter state. */}
          <Route element={<InventoryLayout />}>
            <Route
              path="services"
              element={
                <InventoryPage
                  key="services"
                  title="Servers & services"
                  categories={['servers', 'services', 'federation_validation']}
                  expectedCatalogs={['federation_validation']}
                />
              }
            />
            <Route
              path="machines"
              element={<InventoryPage key="machines" title="Machines" categories={['machines']} />}
            />
            <Route
              path="datastores"
              element={
                <InventoryPage key="datastores" title="Data stores" categories={['data_stores']}>
                  <Suspense fallback={<p role="status">Loading validation controls…</p>}>
                    <DataValidationPanel />
                  </Suspense>
                </InventoryPage>
              }
            />
            <Route
              path="gateways"
              element={<InventoryPage key="gateways" title="Gateways" categories={['gateways']} />}
            />
            <Route
              path="certificates"
              element={
                <InventoryPage
                  key="certificates"
                  title="Certificates"
                  categories={['certificates']}
                />
              }
            />
            <Route
              path="platform"
              element={
                <InventoryPage
                  key="platform"
                  title="Portal platform"
                  categories={['indexes', 'licenses']}
                  explainAbsentCatalogs
                />
              }
            />
          </Route>
          <Route element={<OperationsLayout />}>
            <Route element={<OperationsSessionBoundary />}>
              <Route path="traces" element={<TracesPage />} />
              <Route path="traces/:traceId" element={<TraceDetailPage />} />
              <Route path="jobs" element={<CollectorJobsPage />} />
            </Route>
          </Route>
          {/* Content & apps and the item page now live in the Easy Console above
              (EasyItemsPage / EasyItemPage); the old components stay in the tree
              for reference but have no route. */}
          <Route
            path="dependencies"
            element={
              <Suspense fallback={<p role="status">Loading dependencies…</p>}>
                <DependenciesPage />
              </Suspense>
            }
          />
          <Route
            path="alerts"
            element={
              <Suspense fallback={<p role="status">Loading private alerts…</p>}>
                <AlertsPage />
              </Suspense>
            }
          />
          <Route path="access" element={<AccessPage />} />
          <Route element={<DirectoryLayout />}>
            <Route element={<DirectorySessionBoundary />}>
              <Route path="users" element={<UsersPage />} />
              <Route path="users/detail" element={<UserDetailPage />} />
              <Route path="groups" element={<GroupsPage />} />
              <Route path="groups/:groupId" element={<GroupDetailPage />} />
              <Route path="roles" element={<RolesPage />} />
            </Route>
          </Route>
        </Route>
        {sections
          .filter((section) => section.status === 'planned')
          .map((section) => (
            <Route
              key={section.id}
              path={section.path}
              element={<SectionPage section={section} />}
            />
          ))}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
