import { useQuery } from '@tanstack/react-query'
import { usageLogContextApi } from '../../api/usage-log-context'
import { useConsoleSession } from '../auth/session-context'
import { logContextHour } from './log-context-hour'

export function useUsageLogContext(
  source: string,
  reportRef: string,
  resourceRef: string,
  hourField: string,
) {
  const session = useConsoleSession()
  const hour = logContextHour(hourField)
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: ['usage-log-context', context, source, reportRef, resourceRef, hour],
    queryFn: ({ signal }) => usageLogContextApi.read(source, reportRef, resourceRef, hour!, signal),
    enabled: false,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    valid: hour !== null,
    busy: verified && query.isFetching,
    canRead: verified && hour !== null && !query.isFetching,
    data: verified && hour !== null ? query.data : undefined,
    error: verified && hour !== null ? query.error : null,
    read: () => {
      if (verified && logContextHour(hourField) !== null && !query.isFetching)
        void query.refetch({ cancelRefetch: false })
    },
  }
}
