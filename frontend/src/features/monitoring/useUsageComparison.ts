import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { usageComparisonApi } from '../../api/usage-comparison'
import { baselineBoundaryField } from '../../api/baseline-boundary'
import { useConsoleSession } from '../auth/session-context'
import { comparisonHour, latestCompletedHour } from './comparison-hour'

export function useUsageComparison(source: string, reportRef: string, resourceRef: string) {
  const session = useConsoleSession()
  const [hourField, setHourField] = useState(latestCompletedHour)
  const [baselineField, setBaselineField] = useState('')
  const hour = comparisonHour(hourField)
  const boundary = baselineBoundaryField(baselineField, hour ?? '')
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: [
      'usage-comparison',
      context,
      source,
      reportRef,
      resourceRef,
      hour,
      boundary === undefined ? 'invalid-boundary' : boundary,
    ],
    queryFn: ({ signal }) =>
      usageComparisonApi.read(source, reportRef, resourceRef, hour!, signal, boundary!),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    hourField,
    setHourField,
    baselineField,
    setBaselineField,
    boundaryValid: boundary !== undefined,
    valid: hour !== null && boundary !== undefined,
    busy: verified && query.isFetching,
    canRead: verified && hour !== null && boundary !== undefined && !query.isFetching,
    data:
      verified && hour !== null && boundary !== undefined && !query.isFetching && !query.isError
        ? query.data
        : undefined,
    error: verified && boundary !== undefined ? query.error : null,
    read: () => {
      if (
        verified &&
        comparisonHour(hourField) !== null &&
        boundary !== undefined &&
        !query.isFetching
      )
        void query.refetch({ cancelRefetch: false })
    },
  }
}
