import { useQuery } from '@tanstack/react-query'
import { loggingChangeHour, loggingChangesApi } from '../../api/logging-changes'
import { useConsoleSession } from '../auth/session-context'
import { comparisonHour } from './comparison-hour'

export function useLoggingChanges(hourField: string) {
  const session = useConsoleSession()
  const hour = loggingChangeHour(comparisonHour(hourField) ?? '')
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: ['logging-changes', context, hour],
    queryFn: ({ signal }) => loggingChangesApi.read(hour!, signal),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const selected = verified && hour !== null
  return {
    valid: hour !== null,
    busy: verified && query.isFetching,
    canRead: selected && !query.isFetching,
    data: selected && !query.isFetching && !query.isError ? query.data : undefined,
    error: selected ? query.error : null,
    read: () => {
      if (
        selected &&
        loggingChangeHour(comparisonHour(hourField) ?? '') !== null &&
        !query.isFetching
      )
        void query.refetch({ cancelRefetch: false })
    },
  }
}
