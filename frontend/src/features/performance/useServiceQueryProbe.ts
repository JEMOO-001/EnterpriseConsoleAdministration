import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { performanceApi } from '../../api/performance'
import { useConsoleSession } from '../auth/session-context'

export function useServiceQueryProbe() {
  const session = useConsoleSession()
  const client = useQueryClient()
  const [probeKey, setProbeKey] = useState('')
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const catalog = useQuery({
    queryKey: ['performance', context, 'service-probes'],
    queryFn: ({ signal }) => performanceApi.serviceProbes(signal),
    enabled: verified,
    retry: false,
    gcTime: 300_000,
    staleTime: 30_000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const probes = verified ? (catalog.data ?? []) : []
  const selectedProbe = probes.find((probe) => probe.key === probeKey) ?? probes[0]
  const query = useQuery({
    queryKey: [
      'performance',
      context,
      'service-empty-count',
      selectedProbe?.key,
      selectedProbe?.source_key,
    ],
    queryFn: async ({ signal }) => {
      if (!selectedProbe) throw new Error('Choose a configured service probe.')
      const result = await performanceApi.serviceEmptyCount(selectedProbe, signal)
      await client.invalidateQueries({ queryKey: ['traces', context] })
      return result
    },
    // Only an explicit action runs a query; catalog reads and selection changes do not.
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const canRun =
    verified && Boolean(selectedProbe) && !catalog.error && !catalog.isFetching && !query.isFetching
  return {
    probes,
    selectedProbe,
    setProbeKey,
    catalogLoading: verified && catalog.isPending,
    catalogError: verified ? catalog.error : null,
    catalogBusy: verified && catalog.isFetching,
    reloadCatalog: () => {
      if (verified && !catalog.isFetching && !query.isFetching) void catalog.refetch()
    },
    canReloadCatalog: verified && !catalog.isFetching && !query.isFetching,
    canRun,
    busy: verified && query.isFetching,
    data: verified ? query.data : undefined,
    error: verified ? query.error : null,
    run: () => {
      if (canRun) void query.refetch({ cancelRefetch: false })
    },
  }
}
