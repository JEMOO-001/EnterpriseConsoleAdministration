import type { DatabaseMetrics } from './database'
import type { HostMetrics } from './hosts'
import { readPortal } from './session-read.ts'
import { verifyHostNetwork } from './host-network.ts'
import { verifyHostDiskLatency } from './host-disk-latency.ts'
import { verifyHostHandles } from './host-handles.ts'
import { verifyHostRestartIndicators } from './host-restart-indicators.ts'
import { verifyHostClock } from './host-clock.ts'
import { verifyHostIisPools } from './host-iis-pools.ts'

interface SavedMetricBase {
  id: string
  source: string
  checked_at: string
  collected_at: string
  limitations: string[]
}
export type SavedMetric = SavedMetricBase &
  ({ kind: 'database'; report: DatabaseMetrics } | { kind: 'host'; report: HostMetrics })
export async function readSavedMetrics(
  kind: SavedMetric['kind'],
  source: string,
  signal: AbortSignal,
): Promise<SavedMetric | null> {
  const saved = await readPortal<SavedMetric | null>(
    `/api/monitoring/metric-latest?${new URLSearchParams({ kind, source })}`,
    signal,
  )
  return saved?.kind === 'host'
    ? {
        ...saved,
        report: verifyHostClock(
          verifyHostRestartIndicators(
            verifyHostHandles(
              verifyHostDiskLatency(verifyHostNetwork(verifyHostIisPools(saved.report))),
            ),
          ),
        ),
      }
    : saved
}
