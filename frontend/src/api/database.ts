import { readPortal } from './session-read.ts'

export interface DatabaseSource {
  key: string
  engine: 'postgresql' | 'sqlserver' | 'oracle'
  availability: 'configured' | 'setup_required'
  failure: 'NOT_CONFIGURED' | 'DRIVER_NOT_CONFIGURED' | null
}
export interface DatabaseCatalog {
  sources: DatabaseSource[]
  message: string
}
export interface DatabaseMetric {
  name: string
  exact_value: string | null
  value: number | null
  unit: 'sessions' | 'requests' | 'transactions' | 'events' | 'blocks' | 'bytes'
  kind: 'gauge' | 'counter'
  missing: 'not_reported' | 'invalid_value' | null
}
export interface DatabaseMetrics {
  source_ref: string
  engine: DatabaseSource['engine'] | null
  checked_at: string
  sampled_at: string | null
  stats_reset_at: string | null
  scope: 'connected_database' | 'instance_current_container'
  availability: 'available' | 'partial' | 'setup_required' | 'unavailable'
  complete: boolean
  failure: string | null
  message: string
  metrics: DatabaseMetric[]
  interpretation: string[]
}
export const databaseApi = {
  sources: (signal: AbortSignal) =>
    readPortal<DatabaseCatalog>('/api/monitoring/database-sources', signal),
  metrics: (source: string, signal: AbortSignal) =>
    readPortal<DatabaseMetrics>(
      `/api/monitoring/database-metrics?${new URLSearchParams({ source })}`,
      signal,
    ),
}
