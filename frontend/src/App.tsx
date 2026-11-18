import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { SettingsPage } from './features/settings/SettingsPage'
import { EasyLayout } from './features/easy/EasyLayout'
import { EasyHomePage } from './features/easy/EasyHomePage'
import { EasyItemsPage } from './features/easy/EasyItemsPage'
import { EasyProblemsPage } from './features/easy/EasyProblemsPage'
import { EasyInvestigatePage } from './features/easy/EasyInvestigatePage'
import { SignInPage } from './features/auth/SignInPage'
import { ReadSessionBoundary } from './features/auth/ReadSessionBoundary'

// The item details page is its own chunk: users who never open an item
// never download it. The fallback reserves the page's space so the layout
// does not shift while the chunk loads.
const EasyItemPage = lazy(() =>
  import('./features/easy/EasyItemPage').then((module) => ({ default: module.EasyItemPage })),
)

const EasySharingPage = lazy(() =>
  import('./features/easy/EasySharingPage').then((module) => ({ default: module.EasySharingPage })),
)

const EasyMonitoringPage = lazy(() =>
  import('./features/easy/EasyMonitoringPage').then((module) => ({
    default: module.EasyMonitoringPage,
  })),
)

export default function App() {
  return (
    <Routes>
      {/* Easy Console only — the old Console UI was removed 2026-11-16
          (workstream 1 of the UI v2 cleanup). Every route below is a real
          Easy page; there are no dead routes and no "More tools" fallback. */}
      <Route element={<EasyLayout />}>
        <Route element={<ReadSessionBoundary />}>
          <Route index element={<Navigate to="/home" replace />} />
          <Route path="home" element={<EasyHomePage />} />
          <Route path="items" element={<EasyItemsPage />} />
          <Route
            path="items/:itemId"
            element={
              <Suspense
                fallback={
                  <div className="easy-page">
                    <div className="easy-skeleton easy-skeleton-page" aria-label="Loading item" />
                  </div>
                }
              >
                <EasyItemPage />
              </Suspense>
            }
          />
          <Route path="problems" element={<EasyProblemsPage />} />
          <Route path="sharing" element={<EasySharingPage />} />
          <Route path="investigate" element={<EasyInvestigatePage />} />
          <Route path="monitoring" element={<EasyMonitoringPage />} />
        </Route>
        <Route path="settings" element={<SettingsPage />} />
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
