import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { PortalItem } from '../../api/content-types'
import { BrowseCard } from '../../components/BrowseCard'
import { reportedDate } from '../directory/format'
import { SharingBadge } from './SharingBadge'

export function ContentCards({
  items,
  action,
}: {
  items: PortalItem[]
  action?: (item: PortalItem) => ReactNode
}) {
  if (!items.length)
    return (
      <div className="empty-state">
        <h2>No visible items match</h2>
        <p>Clear the filters or check this account’s Portal visibility.</p>
      </div>
    )
  return (
    <ul className="browse-grid" aria-label="Visible content">
      {items.map((item) => (
        <BrowseCard
          key={item.id}
          title={<Link to={`/content/${item.id}`}>{item.title}</Link>}
          subtitle={item.item_type}
          actions={
            action ? (
              action(item)
            ) : (
              <>
                <Link to={`/content/${item.id}`}>Details</Link>
                <Link to={`/dependencies?${new URLSearchParams({ item: item.id })}`}>
                  Dependencies
                </Link>
                <Link to={`/access?${new URLSearchParams({ item: item.id })}`}>
                  Investigate access
                </Link>
              </>
            )
          }
        >
          <dl className="browse-card-facts">
            <div>
              <dt>Owner</dt>
              <dd>{item.owner}</dd>
            </div>
            <div>
              <dt>Sharing</dt>
              <dd>
                <SharingBadge sharing={item.sharing} />
              </dd>
            </div>
            <div>
              <dt>Modified</dt>
              <dd>{reportedDate(item.modified_ms)}</dd>
            </div>
          </dl>
          {item.tags.length ? (
            <p className="browse-card-description">{item.tags.join(' · ')}</p>
          ) : null}
        </BrowseCard>
      ))}
    </ul>
  )
}
