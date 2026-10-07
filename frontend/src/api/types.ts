export type HealthStatus = 'healthy' | 'degraded' | 'down' | 'unknown'

export interface ProbeResult {
  id: string
  name: string
  layer: string
  endpoint: string
  status: HealthStatus
  checked_at: string
  duration_ms: number
  http_status: number | null
  error_class: string | null
  message: string
  next_step: string | null
}

export interface HealthOverview {
  trace_id: string
  checked_at: string
  refresh_available_at: string
  status: HealthStatus
  portal_url: string
  expected_arcgis_version: string
  target_os: string
  cache_seconds: number
  checks: ProbeResult[]
  scope: string
  read_only: boolean
}
