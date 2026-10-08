import { useQuery } from '@tanstack/react-query'
import { useConsoleSession } from '../auth/session-context'

type Feature =
  | 'logs'
  | 'monitoring-sources'
  | 'monitoring-reports'
  | 'monitoring-report'
  | 'monitoring-latest'
  | 'database-sources'
  | 'database-metrics'
  | 'host-sources'
  | 'host-metrics'
  | 'usage-history-series'
  | 'usage-history'
  | 'metric-latest'

export function useMonitoringQuery<T>(
  feature: Feature,
  resource: readonly unknown[],
  read: (signal: AbortSignal) => Promise<T>,
  valid = true,
) {
  const session = useConsoleSession()
  return useQuery({
    queryKey: [feature, session.status?.context_id, ...resource],
    queryFn: ({ signal }) => read(signal),
    enabled: session.canRead && session.status?.state === 'authenticated' && valid,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: false,
    staleTime: 30_000,
  })
}
