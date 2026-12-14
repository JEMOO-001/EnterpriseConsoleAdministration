import { Link, Navigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { contentApi, validItemId } from '../../api/content'
import { useConsoleSession } from '../auth/session-context'
import { ItemDetailsPage } from '../easy/item-details/ItemDetailsPage'
import { ItemOverview } from './ItemOverview'
import { ItemSharingPanel } from '../easy/ItemSharingPanel'
import { ConnectionsPage } from './ConnectionsPage'
import { Card, PageTitle, SubTabs } from './kit'

/** One item, three tabs: Overview, Connections (List/Graph), Who can open it. */
export function ItemShell() {
  const { itemId = '', tab = 'overview' } = useParams()
  const session = useConsoleSession()
  const detail = useQuery({
    queryKey: ['content-detail', session.status?.context_id, itemId],
    queryFn: ({ signal }) => contentApi.detail(itemId, signal),
    enabled: session.canRead && validItemId(itemId),
    retry: false,
    staleTime: 30_000,
  })
  if (!validItemId(itemId) || !['overview', 'connections', 'access', 'technical'].includes(tab))
    return <Navigate to="/items" replace />
  const title = detail.data?.item.title ?? 'Item'
  const base = `/items/${itemId}`
  return (
    <>
      <p>
        <Link to="/items">All items</Link>
      </p>
      <PageTitle>{title}</PageTitle>
      <SubTabs
        tabs={[
          { to: base, label: 'Overview' },
          { to: `${base}/connections`, label: 'Connections' },
          { to: `${base}/access`, label: 'Who can open it' },
        ]}
      />
      {tab === 'overview' ? <ItemOverview itemId={itemId} /> : null}
      {tab === 'technical' ? <ItemDetailsPage /> : null}
      {tab === 'connections' ? <ConnectionsPage fixedItem={{ id: itemId, title }} /> : null}
      {tab === 'access' ? (
        <Card>
          <ItemSharingPanel itemId={itemId} />
          <p>
            <Link className="j-btn" to="/sharing/share">
              Change sharing
            </Link>
          </p>
        </Card>
      ) : null}
    </>
  )
}
