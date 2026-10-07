import type { QueryClient } from '@tanstack/react-query'
import type { AuthStatus } from '../../api/auth-types'

const contentFeatures = new Set(['content', 'item', 'dependencies', 'access'])

export async function purgeContentQueries(client: QueryClient, session?: AuthStatus) {
  const keepContext = session && session.state !== 'expired' ? session.context_id : undefined
  const filter = {
    predicate: (entry: { queryKey: readonly unknown[] }) =>
      contentFeatures.has(String(entry.queryKey[0])) &&
      (keepContext === undefined || entry.queryKey[1] !== keepContext),
  }
  await client.cancelQueries(filter)
  client.removeQueries(filter)
}
