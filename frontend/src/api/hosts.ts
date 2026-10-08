import { readPortal } from './session-read.ts'

export interface HostSource {
  key: string
  availability: 'configured' | 'setup_required'
  failure: string | null
}
export interface HostCatalog {
  sources: HostSource[]
  message: string
}
export interface EvidenceState {
  completeness: 'complete' | 'partial' | 'unavailable'
  issues: { code: string; message: string }[]
}
export interface WindowsMetrics {
  checked_at: string
  cpu: EvidenceState & { utilization_percent: number | null; window_seconds: number | null }
  memory: EvidenceState & {
    total_bytes: number | null
    available_bytes: number | null
    used_bytes: number | null
  }
  disks: (EvidenceState & {
    resource_id: string
    total_bytes: number | null
    free_bytes: number | null
    used_bytes: number | null
  })[]
}
export interface IisFile extends EvidenceState {
  resource_id: string
  bytes_read: number
  rows_seen: number
  records: {
    resource_id: string
    timestamp: string
    duration_ms: number | null
    status: number | null
    substatus: number | null
    win32_status: number | null
    symptoms: string[]
  }[]
}
export interface HostMetrics {
  source_ref: string
  checked_at: string
  sampled_at: string | null
  availability: 'available' | 'partial' | 'setup_required' | 'unavailable'
  complete: boolean
  failure: string | null
  message: string
  provenance: string
  scope: string
  interpretation: string[]
  telemetry: {
    checked_at: string
    windows: WindowsMetrics | null
    iis: { checked_at: string; files: IisFile[] } | null
  } | null
}
export const hostApi = {
  sources: (signal: AbortSignal) => readPortal<HostCatalog>('/api/monitoring/host-sources', signal),
  metrics: (source: string, signal: AbortSignal) =>
    readPortal<HostMetrics>(
      `/api/monitoring/host-metrics?${new URLSearchParams({ source })}`,
      signal,
    ),
}
