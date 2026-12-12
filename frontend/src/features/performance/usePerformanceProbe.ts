import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { performanceApi } from '../../api/performance'
import type { PerformanceProbeKind } from '../../api/performance-probe-types'
import { useConsoleSession } from '../auth/session-context'

export function usePerformanceProbe() {
  const session = useConsoleSession()
  const client = useQueryClient()
  const [kind, setKind] = useState<PerformanceProbeKind>('portal-information')
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: ['performance', context, 'fixed-probe', kind],
    queryFn: async ({ signal }) => {
      const result = await performanceApi.probe(kind, signal)
      await client.invalidateQueries({ queryKey: ['traces', context] })
      return result
    },
    // A probe runs only from the button. Focus, reconnect and a new identity
    // must not silently start another Portal read.
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    kind,
    setKind,
    canRun: verified && !query.isFetching,
    busy: verified && query.isFetching,
    data: verified ? query.data : undefined,
    error: verified ? query.error : null,
    run: () => {
      if (verified && !query.isFetching) void query.refetch({ cancelRefetch: false })
    },
  }
}
