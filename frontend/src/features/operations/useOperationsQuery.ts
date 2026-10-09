import { useQuery } from '@tanstack/react-query'
import { useConsoleSession } from '../auth/session-context'

type OperationFeature =
  | 'traces'
  | 'trace'
  | 'performance'
  | 'jobs'
  | 'schedules'
  | 'self-health'
  | 'inventory'
  | 'inventory-run'
  | 'inventory-collector'
  | 'monitoring-collector'
  | 'metric-collector'

export function useOperationsQuery<T>(
  feature: OperationFeature,
  resource: readonly unknown[],
  read: (signal: AbortSignal) => Promise<T>,
  options: { valid?: boolean; pollWhile?: (data: T | undefined) => boolean } = {},
) {
  const session = useConsoleSession()
  return useQuery({
    queryKey: [feature, session.status?.context_id, ...resource],
    queryFn: ({ signal }) => read(signal),
    enabled:
      session.canRead && session.status?.state === 'authenticated' && options.valid !== false,
    retry: false,
    staleTime: 5_000,
    refetchInterval: (query) => (options.pollWhile?.(query.state.data) ? 5_000 : false),
  })
}
