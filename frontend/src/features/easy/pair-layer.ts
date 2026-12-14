import { useQuery } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import type { PortalItem } from '../../api/content-types'

/** Service URL without a layer id or trailing slash, lower case, with the service kind removed. */
function serviceBase(url: string | null, kind: 'featureserver' | 'mapserver'): string | null {
  if (!url) return null
  const clean = url
    .trim()
    .toLowerCase()
    .replace(/\?.*$/, '')
    .replace(/\/+$/, '')
    .replace(/\/\d+$/, '')
  return clean.endsWith(`/${kind}`) ? clean.slice(0, -kind.length - 1) : null
}

/** Map image layer paired with a Feature Service: the Map Service item that points at the same service
 *  (same server, folder and service name). Found by URL only, never by a similar title. */
export async function findPairedMapLayer(
  item: PortalItem,
  signal: AbortSignal,
): Promise<PortalItem | null> {
  const base = serviceBase(item.url, 'featureserver')
  if (!base) return null
  const matches = (rows: PortalItem[]) =>
    rows.find(
      (row) =>
        row.item_type === 'Map Service' &&
        row.owner === item.owner &&
        serviceBase(row.url, 'mapserver') === base,
    ) ??
    rows.find(
      (row) => row.item_type === 'Map Service' && serviceBase(row.url, 'mapserver') === base,
    ) ??
    null
  const byUrl = new URLSearchParams({ q: `url:"${base}/MapServer"`, item_type: 'Map Service' })
  const first = matches((await contentApi.search(byUrl, signal)).items)
  if (first) return first
  const byTitle = new URLSearchParams({
    q: item.title,
    item_type: 'Map Service',
    owner: item.owner,
  })
  return matches((await contentApi.search(byTitle, signal)).items)
}

export function usePairedMapLayer(
  item: PortalItem | null,
  contextId: string | undefined,
  enabled: boolean,
) {
  const isFeature = item?.item_type === 'Feature Service'
  return useQuery({
    queryKey: ['paired-map-layer', contextId, item?.id],
    queryFn: ({ signal }) => findPairedMapLayer(item!, signal),
    enabled: enabled && isFeature,
    retry: false,
    staleTime: 60_000,
  })
}
