import { Navigate, Route, Routes } from 'react-router-dom'
import { sections } from './config/sections'
import { HealthPage } from './features/health/HealthPage'
import { SectionPage } from './features/sections/SectionPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { ConsoleLayout } from './layout/ConsoleLayout'

export default function App() {
  return (
    <Routes>
      <Route element={<ConsoleLayout />}>
        <Route index element={<HealthPage mode="overview" />} />
        <Route path="health" element={<HealthPage mode="health" />} />
        <Route path="settings" element={<SettingsPage />} />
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
