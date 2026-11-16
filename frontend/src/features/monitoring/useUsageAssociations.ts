import { useQuery } from '@tanstack/react-query'
import { usageAssociationsApi, validUsageAssociationSelection } from '../../api/usage-associations'
import { useConsoleSession } from '../auth/session-context'

export function useUsageAssociations(source: string, reportRef: string, resourceRef: string) {
  const session = useConsoleSession()
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const valid = validUsageAssociationSelection(source, reportRef, resourceRef)
  const query = useQuery({
    queryKey: ['usage-associations', context, source, reportRef, resourceRef],
    queryFn: ({ signal }) => usageAssociationsApi.read(source, reportRef, resourceRef, signal),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const selected = verified && valid
  return {
    busy: verified && query.isFetching,
    canRead: selected && !query.isFetching,
    data: selected && !query.isFetching && !query.isError ? query.data : undefined,
    error: selected ? query.error : null,
    read: () => {
      if (selected && !query.isFetching) void query.refetch({ cancelRefetch: false })
    },
  }
}
