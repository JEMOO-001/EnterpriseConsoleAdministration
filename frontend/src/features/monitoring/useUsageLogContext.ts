import { useQuery } from '@tanstack/react-query'
import { usageLogContextApi } from '../../api/usage-log-context'
import { useConsoleSession } from '../auth/session-context'
import { logContextHour } from './log-context-hour'
import { baselineBoundaryField } from '../../api/baseline-boundary'

export function useUsageLogContext(
  source: string,
  reportRef: string,
  resourceRef: string,
  hourField: string,
  baselineField = '',
) {
  const session = useConsoleSession()
  const hour = logContextHour(hourField)
  const boundary = baselineBoundaryField(baselineField, hour ?? '')
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: [
      'usage-log-context',
      context,
      source,
      reportRef,
      resourceRef,
      hour,
      boundary === undefined ? 'invalid-boundary' : boundary,
    ],
    queryFn: ({ signal }) =>
      usageLogContextApi.read(source, reportRef, resourceRef, hour!, signal, boundary!),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    valid: hour !== null && boundary !== undefined,
    busy: verified && query.isFetching,
    canRead: verified && hour !== null && boundary !== undefined && !query.isFetching,
    data:
      verified && hour !== null && boundary !== undefined && !query.isFetching && !query.isError
        ? query.data
        : undefined,
    error: verified && hour !== null && boundary !== undefined ? query.error : null,
    read: () => {
      if (
        verified &&
        logContextHour(hourField) !== null &&
        boundary !== undefined &&
        !query.isFetching
      )
        void query.refetch({ cancelRefetch: false })
    },
  }
}
