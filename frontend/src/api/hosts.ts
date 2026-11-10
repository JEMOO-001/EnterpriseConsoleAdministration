import { readPortal } from './session-read.ts'
import { type NetworkInterface, verifyHostNetwork } from './host-network.ts'
import { type DiskLatencyVolume, verifyHostDiskLatency } from './host-disk-latency.ts'
import { type SystemHandles, verifyHostHandles } from './host-handles.ts'
import { type RestartIndicators, verifyHostRestartIndicators } from './host-restart-indicators.ts'
import { type HostClockObservation, verifyHostClock } from './host-clock.ts'
import { type IisPools, verifyHostIisPools } from './host-iis-pools.ts'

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
  network: NetworkInterface[]
  disk_latency: DiskLatencyVolume[]
  handles: SystemHandles | null
  restart_indicators: RestartIndicators | null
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
    // Absent on the wire when unreported; verified results always carry it (null = unreported).
    iis_pools?: IisPools | null
  } | null
  // Null when not recorded (earlier results and snapshots); never filled in later.
  clock: HostClockObservation | null
}
export const hostApi = {
  sources: (signal: AbortSignal) => readPortal<HostCatalog>('/api/monitoring/host-sources', signal),
  metrics: async (source: string, signal: AbortSignal) =>
    verifyHostClock(
      verifyHostRestartIndicators(
        verifyHostHandles(
          verifyHostDiskLatency(
            verifyHostNetwork(
              // First: its alias check shape-guards the carriers when pools are present.
              verifyHostIisPools(
                await readPortal<HostMetrics>(
                  `/api/monitoring/host-metrics?${new URLSearchParams({ source })}`,
                  signal,
                ),
              ),
            ),
          ),
        ),
      ),
    ),
}
