import type { QueryClient } from '@tanstack/react-query'
import type { AuthStatus } from '../../api/auth-types'

const signedInFeatures = new Set([
  'users',
  'user',
  'groups',
  'group',
  'group-members',
  'roles',
  'traces',
  'trace',
  'performance',
  'jobs',
  'schedules',
  'self-health',
  'inventory',
  'inventory-run',
  'inventory-collector',
  'logs',
  'log-settings',
  'monitoring-sources',
  'monitoring-reports',
  'monitoring-report',
  'monitoring-latest',
  'monitoring-collector',
  'metric-collector',
  'metric-latest',
  'usage-history-series',
  'usage-history',
  'usage-comparison',
  'usage-log-context',
  'database-sources',
  'database-metrics',
  'host-sources',
  'host-metrics',
])
const sessionFeatures = new Set(['content', 'item', 'dependencies', 'access', ...signedInFeatures])

export async function purgeSessionQueries(client: QueryClient, session?: AuthStatus) {
  const keepContext = session && session.state !== 'expired' ? session.context_id : undefined
  const filter = {
    predicate: (entry: { queryKey: readonly unknown[] }) =>
      sessionFeatures.has(String(entry.queryKey[0])) &&
      (keepContext === undefined ||
        entry.queryKey[1] !== keepContext ||
        (session?.state !== 'authenticated' && signedInFeatures.has(String(entry.queryKey[0])))),
  }
  await client.cancelQueries(filter)
  client.removeQueries(filter)
}
