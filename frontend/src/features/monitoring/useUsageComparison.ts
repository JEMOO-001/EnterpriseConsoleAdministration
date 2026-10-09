import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { usageComparisonApi } from '../../api/usage-comparison'
import { useConsoleSession } from '../auth/session-context'
import { comparisonHour, latestCompletedHour } from './comparison-hour'

export function useUsageComparison(source: string, reportRef: string, resourceRef: string) {
  const session = useConsoleSession()
  const [hourField, setHourField] = useState(latestCompletedHour)
  const hour = comparisonHour(hourField)
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: ['usage-comparison', context, source, reportRef, resourceRef, hour],
    queryFn: ({ signal }) => usageComparisonApi.read(source, reportRef, resourceRef, hour!, signal),
    enabled: false,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    hourField,
    setHourField,
    valid: hour !== null,
    busy: verified && query.isFetching,
    canRead: verified && hour !== null && !query.isFetching,
    data: verified ? query.data : undefined,
    error: verified ? query.error : null,
    read: () => {
      if (verified && comparisonHour(hourField) !== null && !query.isFetching)
        void query.refetch({ cancelRefetch: false })
    },
  }
}
