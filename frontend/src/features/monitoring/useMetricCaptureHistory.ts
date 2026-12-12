import { useQuery } from '@tanstack/react-query'
import { metricHistoryApi, type MetricKind } from '../../api/metric-history'
import { useConsoleSession } from '../auth/session-context'
import { metricCaptureHour } from './metric-capture-hour'

export function useMetricCaptureHistory(kind: MetricKind, source: string, hourField: string) {
  const session = useConsoleSession()
  const hour = metricCaptureHour(hourField)
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: ['metric-history', context, kind, source, hour],
    queryFn: ({ signal }) => metricHistoryApi.read(kind, source, hour!, signal),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const selected = verified && hour !== null && source !== ''
  return {
    valid: hour !== null,
    busy: verified && query.isFetching,
    canRead: selected && !query.isFetching,
    data: selected && !query.isFetching && !query.isError ? query.data : undefined,
    error: selected ? query.error : null,
    read: () => {
      if (selected && metricCaptureHour(hourField) !== null && !query.isFetching)
        void query.refetch({ cancelRefetch: false })
    },
  }
}
