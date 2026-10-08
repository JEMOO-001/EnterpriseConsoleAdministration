import type { DatabaseMetrics } from './database'
import type { HostMetrics } from './hosts'
import { readPortal } from './session-read.ts'

interface SavedMetricBase {
  id: string
  source: string
  checked_at: string
  collected_at: string
  limitations: string[]
}
export type SavedMetric = SavedMetricBase &
  ({ kind: 'database'; report: DatabaseMetrics } | { kind: 'host'; report: HostMetrics })
export function readSavedMetrics(kind: SavedMetric['kind'], source: string, signal: AbortSignal) {
  return readPortal<SavedMetric | null>(
    `/api/monitoring/metric-latest?${new URLSearchParams({ kind, source })}`,
    signal,
  )
}
