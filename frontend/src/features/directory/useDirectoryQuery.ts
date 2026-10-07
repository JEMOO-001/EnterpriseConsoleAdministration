import { useQuery } from '@tanstack/react-query'
import { useConsoleSession } from '../auth/session-context'

type DirectoryFeature = 'users' | 'user' | 'groups' | 'group' | 'group-members' | 'roles'

export function useDirectoryQuery<T>(
  feature: DirectoryFeature,
  resource: readonly unknown[],
  read: (signal: AbortSignal) => Promise<T>,
  valid = true,
) {
  const session = useConsoleSession()
  return useQuery({
    queryKey: [feature, session.status?.context_id, ...resource],
    queryFn: ({ signal }) => read(signal),
    enabled: session.canRead && session.status?.state === 'authenticated' && valid,
    retry: false,
    staleTime: 30_000,
  })
}
