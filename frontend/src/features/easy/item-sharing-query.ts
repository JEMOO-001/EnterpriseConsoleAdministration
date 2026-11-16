import { queryOptions, type QueryObserverResult } from '@tanstack/react-query'
import { itemSharingApi, type ItemSharingReport } from '../../api/item-sharing.ts'

/** One read when the panel opens and one per explicit refresh; nothing is replayed later. */
export function itemSharingQuery(context: string | undefined, itemId: string, enabled: boolean) {
  return queryOptions({
    queryKey: ['item-sharing', context, itemId],
    queryFn: ({ signal }) => itemSharingApi.read(itemId, signal),
    enabled,
    // 'online' would pause while the browser reports offline and resume the read on reconnect.
    networkMode: 'always',
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
}

type Result = Pick<QueryObserverResult<ItemSharingReport>, 'data' | 'error' | 'fetchStatus'>

/** Previous group evidence is never shown while a read is in flight or after a failed one. */
export function settledItemSharing(result: Result, signedIn: boolean) {
  return signedIn && result.fetchStatus === 'idle' && !result.error ? result.data : undefined
}
