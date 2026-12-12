import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { monitoringApi } from '../../api/monitoring'
import { performanceApi } from '../../api/performance'
import { useConsoleSession } from '../auth/session-context'
import { useMonitoringQuery } from '../monitoring/useMonitoringQuery'

export function useServerInformationProbe() {
  const session = useConsoleSession()
  const client = useQueryClient()
  const [source, setSource] = useState('')
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const sources = useMonitoringQuery('monitoring-sources', [], monitoringApi.sources)
  const servers = verified ? (sources.data?.filter((item) => item.kind === 'server') ?? []) : []
  const selectedSource = servers.some((item) => item.key === source)
    ? source
    : (servers[0]?.key ?? '')
  const query = useQuery({
    queryKey: ['performance', context, 'server-information', selectedSource],
    queryFn: async ({ signal }) => {
      const result = await performanceApi.serverInformation(selectedSource, signal)
      await client.invalidateQueries({ queryKey: ['traces', context] })
      return result
    },
    // Loading configured aliases and changing a selection do not start a probe.
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const canRun =
    verified &&
    Boolean(selectedSource) &&
    !sources.error &&
    !sources.isFetching &&
    !query.isFetching
  return {
    servers,
    source: selectedSource,
    setSource,
    sourcesLoading: verified && sources.isPending,
    sourcesError: verified ? sources.error : null,
    reloadSources: () => {
      if (verified && !sources.isFetching && !query.isFetching) void sources.refetch()
    },
    canReloadSources: verified && !sources.isFetching && !query.isFetching,
    sourcesBusy: verified && sources.isFetching,
    canRun,
    busy: verified && query.isFetching,
    data: verified ? query.data : undefined,
    error: verified ? query.error : null,
    run: () => {
      if (canRun) void query.refetch({ cancelRefetch: false })
    },
  }
}
