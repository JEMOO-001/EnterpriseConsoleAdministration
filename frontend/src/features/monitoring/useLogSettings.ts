import { useQuery } from '@tanstack/react-query'
import { logSettingsApi } from '../../api/log-settings'
import { useConsoleSession } from '../auth/session-context'
import { currentLogSettings } from './log-settings-selection'

export function useLogSettings(source: string) {
  const session = useConsoleSession()
  const context = session.status?.context_id
  const verified = Boolean(context && session.canRead && session.status?.state === 'authenticated')
  const query = useQuery({
    queryKey: ['log-settings', context, source],
    queryFn: ({ signal }) => logSettingsApi.read(source, signal),
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    busy: verified && query.isFetching,
    canRead: verified && Boolean(source) && !query.isFetching,
    data: currentLogSettings(query, verified, source),
    error: verified && source ? query.error : null,
    read: () => {
      if (verified && source && !query.isFetching) void query.refetch({ cancelRefetch: false })
    },
  }
}
