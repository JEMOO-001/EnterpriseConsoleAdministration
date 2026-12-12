import { useQuery } from '@tanstack/react-query'
import { cohortProbesApi } from '../../api/cohort-probes'
import { validCohortAlias } from '../../api/cohort-projection'
import { useConsoleSession } from '../auth/session-context'

export function useCohortProbe(probe: string, source: string, blocked: boolean) {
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
  const selected = verified && validCohortAlias(probe) && validCohortAlias(source) && !blocked
  const query = useQuery({
    queryKey: ['performance', context, 'observed-service-query', probe, source],
    queryFn: ({ signal }) => cohortProbesApi.run(probe, source, signal),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    busy: verified && query.isFetching,
    canRun: selected && !query.isFetching,
    data: selected && !query.isFetching && !query.isError ? query.data : undefined,
    error: selected ? query.error : null,
    run: () => {
      if (selected && !query.isFetching) void query.refetch({ cancelRefetch: false })
    },
  }
}
