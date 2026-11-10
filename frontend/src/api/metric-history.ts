import type { DatabaseMetric, DatabaseMetrics, DatabaseSource } from './database'
import type { HostMetrics, WindowsMetrics } from './hosts'
import type { HostClockObservation } from './host-clock'
import type { IisPools } from './host-iis-pools'
import { readPortal } from './session-read.ts'
import { metricCaptureHistory } from './metric-history-validation.ts'

export type MetricKind = 'host' | 'database'

export interface MetricCaptureSnapshot {
  id: string
  collected_at: string
  checked_at: string
  sampled_at: string | null
  availability: HostMetrics['availability']
  source_complete: boolean
  database_engine: DatabaseSource['engine'] | null
  database_scope: DatabaseMetrics['scope'] | null
  stats_reset_at: string | null
  database_metrics: DatabaseMetric[]
  windows: Pick<
    WindowsMetrics,
    'checked_at' | 'cpu' | 'memory' | 'network' | 'disk_latency' | 'handles' | 'restart_indicators'
  > | null
  // Host captures only; null for database captures and earlier snapshots.
  clock: HostClockObservation | null
  // Host captures only, with labels captured at read time; null when unreported or earlier.
  iis_pools: IisPools | null
}

export interface MetricCaptureHistory {
  kind: MetricKind
  source: string
  hour_start: string
  hour_end: string
  checked_at: string
  selection_axis: 'collected_at'
  coverage: 'not_established'
  snapshots: MetricCaptureSnapshot[]
  interpretation: string[]
}

export const metricHistoryApi = {
  async read(kind: MetricKind, source: string, hour_start: string, signal: AbortSignal) {
    const result = await readPortal<unknown>(
      `/api/monitoring/metric-history?${new URLSearchParams({ kind, source, hour_start })}`,
      signal,
    )
    return metricCaptureHistory(result, kind, source, hour_start)
  },
}
