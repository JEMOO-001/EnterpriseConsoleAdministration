import { memo, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { PortalItem } from '../../api/content-types'
import { BrowseCard } from '../../components/BrowseCard'
import { reportedDate } from '../directory/format'
import { SharingBadge } from './SharingBadge'

// Memoised: see ContentTable — the cards need not re-render on every poll
// when the items array is unchanged.
export const ContentCards = memo(
  ({ items, action }: { items: PortalItem[]; action?: (item: PortalItem) => ReactNode }) => {
    if (!items.length)
      return (
        <div className="empty-state">
          <h2>No visible items match</h2>
          <p>Try another search. Your account determines which items are visible.</p>
        </div>
      )
    return (
      <ul className="browse-grid" aria-label="Visible content">
        {items.map((item) => (
          <BrowseCard
            key={item.id}
            title={
              <Link to={`/content/${item.id}`}>
                <bdi>{item.title}</bdi>
              </Link>
            }
            subtitle={item.item_type}
            actions={
              action ? (
                action(item)
              ) : (
                <>
                  <Link to={`/access?${new URLSearchParams({ item: item.id })}`}>Check access</Link>
                  <details className="card-more">
                    <summary>More</summary>
                    <Link to={`/content/${item.id}`}>Item details</Link>
                    <Link to={`/dependencies?${new URLSearchParams({ item: item.id })}`}>
                      Dependencies
                    </Link>
                    <a href={item.portal_item_url} target="_blank" rel="noreferrer">
                      Open in Portal
                    </a>
                    <span>Updated {reportedDate(item.modified_ms)}</span>
                    {item.tags.length ? <span>{item.tags.join(' · ')}</span> : null}
                  </details>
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
            </dl>
          </BrowseCard>
        ))}
      </ul>
    )
  },
)
