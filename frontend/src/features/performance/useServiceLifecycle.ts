import { useQuery } from '@tanstack/react-query'
import { serviceLifecycleApi, validServiceLifecycleSelection } from '../../api/service-lifecycle'
import { useConsoleSession } from '../auth/session-context'

export function useServiceLifecycle(probe: string, source: string, blocked: boolean) {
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
  const valid = validServiceLifecycleSelection(probe, source)
  const query = useQuery({
    queryKey: ['performance', context, 'service-lifecycle', probe, source],
    queryFn: ({ signal }) => serviceLifecycleApi.read(probe, source, signal),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const selected = verified && valid && !blocked
  return {
    valid,
    busy: verified && query.isFetching,
    canRead: selected && !query.isFetching,
    data: selected && !query.isFetching && !query.isError ? query.data : undefined,
    error: selected ? query.error : null,
    read: () => {
      if (selected && !query.isFetching) void query.refetch({ cancelRefetch: false })
    },
  }
}
