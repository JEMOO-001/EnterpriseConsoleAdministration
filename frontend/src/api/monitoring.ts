import type { InventoryObservation } from './inventory'
import { readPortal } from './session-read.ts'

export interface MonitoringSource {
  key: string
  label: string
  kind: 'portal' | 'server' | 'console' | 'iis'
  logs: boolean
  live_tail: boolean
  usage_reports: boolean
  trust: 'configured' | 'registration_unverified'
}
export type LogLevel = 'SEVERE' | 'WARNING' | 'INFO' | 'FINE' | 'VERBOSE' | 'DEBUG'
export interface DiagnosticLog {
  key: string
  target: string
  time: string
  level: LogLevel
  code: number | null
  source: string
  machine_ref: string | null
  request_ref: string | null
  service_ref: string | null
  pattern: string
  message: string
  pattern_inferred: boolean
  elapsed_value: number | null
  elapsed_unit: 'ms' | 'unverified'
}
export interface LogPattern {
  target: string
  source: string
  level: LogLevel
  code: number | null
  pattern: string
  message: string
  count: number
  first_at: string
  last_at: string
}
export interface LogInspection {
  applied_codes?: string
  checked_at: string
  from_time: string
  to_time: string
  scope: string
  result: {
    target: string
    complete: boolean
    scanned: number
    logs: DiagnosticLog[]
    observations: InventoryObservation[]
    limitations: string[]
  }
  patterns: LogPattern[]
  interpretation: string[]
}
export type UsageMetric =
  | 'RequestCount'
  | 'RequestsFailed'
  | 'RequestsTimedOut'
  | 'RequestMaxResponseTime'
  | 'RequestAvgResponseTime'
  | 'ServiceRunningInstancesMax'
export interface ReportDescriptor {
  report_ref: string
  period: 'LAST_DAY' | 'LAST_WEEK' | 'LAST_MONTH' | 'CUSTOM' | 'unverified'
  metrics: UsageMetric[]
  requested_interval_minutes: number | null
}
export interface ReportCatalog {
  target: string
  checked_at: string
  complete: boolean
  reports: ReportDescriptor[]
  observations: InventoryObservation[]
  limitations: string[]
}
export interface UsagePoint {
  end_at: string
  value: number | null
  missing: 'not_reported' | 'invalid_value' | null
}
export interface UsageSeries {
  resource_ref: string
  metric: UsageMetric
  unit: 'requests' | 'instances' | 'seconds' | 'unverified'
  points: UsagePoint[]
}
export interface UsageReport {
  target: string
  checked_at: string
  report: ReportDescriptor | null
  complete: boolean
  series: UsageSeries[]
  observations: InventoryObservation[]
  limitations: string[]
  interpretation: string[]
}
export type StoredCollection =
  | { id: string; kind: 'logs'; source: string; checked_at: string; report: LogInspection }
  | { id: string; kind: 'usage'; source: string; checked_at: string; report: UsageReport }
export const monitoringApi = {
  collectorStatus: (signal: AbortSignal) =>
    readPortal<{ available: boolean; message: string }>('/api/monitoring/collector-status', signal),
  metricCollectorStatus: (signal: AbortSignal) =>
    readPortal<{ available: boolean; message: string }>(
      '/api/monitoring/metric-collector-status',
      signal,
    ),
  latest: (kind: 'logs' | 'usage', source: string, signal: AbortSignal) =>
    readPortal<StoredCollection | null>(
      `/api/monitoring/latest?${new URLSearchParams({ kind, source })}`,
      signal,
    ),
  sources: (signal: AbortSignal) =>
    readPortal<MonitoringSource[]>('/api/monitoring/sources', signal),
  logs: (params: string, signal: AbortSignal) =>
    readPortal<LogInspection>(`/api/logs?${params}`, signal),
  reports: (source: string, signal: AbortSignal) =>
    readPortal<ReportCatalog>(`/api/monitoring/reports?${new URLSearchParams({ source })}`, signal),
  report: (source: string, report_ref: string, signal: AbortSignal) =>
    readPortal<UsageReport>(
      `/api/monitoring/report?${new URLSearchParams({ source, report_ref })}`,
      signal,
    ),
}
