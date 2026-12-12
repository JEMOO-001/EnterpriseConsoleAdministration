import { useQuery } from '@tanstack/react-query'
import { resourceHourSelection, resourceTableApi } from '../../api/resource-table'
import { useConsoleSession } from '../auth/session-context'
import { comparisonHour } from './comparison-hour'

export function useResourceTable(
  source: string,
  reportRef: string,
  hourField: string,
  busy: boolean,
) {
  const session = useConsoleSession()
  const context = session.status?.context_id
  const verified = Boolean(
    context &&
    session.canRead &&
    !session.pending &&
    !session.changing &&
    !session.error &&
    session.status?.state === 'authenticated',
  )
  const hour = comparisonHour(hourField)
  const parsed =
    hour === null
      ? null
      : resourceHourSelection({ source, report_ref: reportRef, hour_start: hour })
  const selection = parsed === null ? null : Object.freeze(parsed)
  const admitted = verified && selection !== null && !busy
  const query = useQuery({
    queryKey: [
      'usage-history',
      context,
      'resource-hour',
      source,
      reportRef,
      selection?.hour_start ?? null,
    ],
    queryFn: async ({ signal }) => {
      const result = await resourceTableApi.read(selection!, signal)
      signal.throwIfAborted()
      return result
    },
    enabled: admitted,
    staleTime: Infinity,
    gcTime: 300_000,
    retry: false,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    valid: selection !== null,
    busy: admitted && query.isFetching,
    canRead: admitted && !query.isFetching,
    data: admitted && !query.isFetching && !query.isError ? query.data : undefined,
    error: admitted ? query.error : null,
    read: () => {
      if (admitted && !query.isFetching && resourceHourSelection(selection) !== null)
        void query.refetch({ cancelRefetch: false })
    },
  }
}
