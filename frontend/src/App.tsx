import { Navigate, Route, Routes } from 'react-router-dom'
import { sections } from './config/sections'
import { HealthPage } from './features/health/HealthPage'
import { ContentPage } from './features/content/ContentPage'
import { ItemDetailPage } from './features/content/ItemDetailPage'
import { DependenciesPage } from './features/dependencies/DependenciesPage'
import { AccessPage } from './features/access/AccessPage'
import { SectionPage } from './features/sections/SectionPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { ConsoleLayout } from './layout/ConsoleLayout'
import { SignInPage } from './features/auth/SignInPage'
import { ReadSessionBoundary } from './features/auth/ReadSessionBoundary'

export default function App() {
  return (
    <Routes>
      <Route element={<ConsoleLayout />}>
        <Route index element={<HealthPage mode="overview" />} />
        <Route path="health" element={<HealthPage mode="health" />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="signin" element={<SignInPage />} />
        <Route element={<ReadSessionBoundary />}>
          <Route path="content" element={<ContentPage />} />
          <Route path="content/:itemId" element={<ItemDetailPage />} />
          <Route path="dependencies" element={<DependenciesPage />} />
          <Route path="access" element={<AccessPage />} />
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
